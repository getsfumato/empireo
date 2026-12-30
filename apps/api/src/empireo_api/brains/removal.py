"""Deleting a brain (ADR-0017): its rows at once, then what is left of it in the registry and in the install cache.

A repository no brain names gets no token, so the content is out of reach from the first moment. The worker takes its
tags away later, once the tokens given before are over, and the registry's own collection frees the disk
(infra/registry/collect.sh).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import timedelta
from time import monotonic
from typing import Any

from boltzmann.exceptions import ReferenceNotFoundError
from sqlalchemy import delete, func, null, or_, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, hosted_access
from empireo_api.brains.reader.cache import discard, forget
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, Proposal, RepositoryName
from empireo_api.db.base import utcnow
from empireo_api.locks import lock_held
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import DRAFT_SUFFIX, MAX_DRAFT_TOKEN_TTL_SECONDS

log = logging.getLogger("empireo.removal")

# a token lasts a minute at most, and a request that began with it may take some more
SETTLE_AFTER = timedelta(minutes=10)
# those of a draft job last longer, and until then it may still publish
DRAFT_SETTLE_AFTER = SETTLE_AFTER + timedelta(seconds=MAX_DRAFT_TOKEN_TTL_SECONDS)
PER_RUN = 50
RUN_SECONDS = 600  # the rest waits for the next run, well within the job's own limit
DEADLOCK = "40P01"


class RemovalError(Exception):
    """The registry did not take the tags away. The next run tries again."""


async def _let_go(session: AsyncSession, *which: Any) -> None:
    """Mark the names of these hosted brains as gone, in the transaction that deletes them."""
    hosted = (Brain.provider == "hosted", *which)
    named = [
        RepositoryName.name.in_(select(Brain.repository).where(*hosted)),
        RepositoryName.name.in_(select(Brain.draft_repository).where(Brain.draft_repository.is_not(None), *which)),
    ]
    await session.execute(update(RepositoryName).where(or_(*named)).values(gone_at=utcnow()))
    drafts = list(
        await session.scalars(
            select(Brain.draft_repository).where(
                Brain.provider == "external", Brain.draft_repository.is_not(None), *which
            )
        )
    )
    mirrors = [draft[: -len(DRAFT_SUFFIX)] for draft in drafts if draft.endswith(DRAFT_SUFFIX)]
    if mirrors:
        await session.execute(update(RepositoryName).where(RepositoryName.name.in_(mirrors)).values(gone_at=utcnow()))


async def _close_proposals(session: AsyncSession, *which: Any) -> None:
    """The proposals these brains made to others. Nobody could see or close them any more, and their plan quotes a brain
    that is gone; one that was merged is part of the other brain already."""
    gone = select(Brain.id).where(*which)
    made = (Proposal.source_brain_id.in_(gone), Proposal.state != "merged")
    now = utcnow()
    await session.execute(
        update(Proposal)
        .where(*made)
        .values(state="closed", closed_at=func.coalesce(Proposal.closed_at, now), plan=null(), plan_summary=null())
        .values(authenticity=null(), error=null())
    )


async def let_go_of_account(session: AsyncSession, owner: Any) -> None:
    """Before an account's row is deleted, which takes its projects and brains. The projects are held, so that no brain
    is added to one meanwhile."""
    mine = select(Project.id).where(Project.owner_user_id == owner)
    await session.execute(mine.order_by(Project.id).with_for_update())
    await _let_go(session, Brain.project_id.in_(mine))
    await _close_proposals(session, Brain.project_id.in_(mine))


async def _twice(session: AsyncSession, act: Callable[[], Awaitable[None]]) -> None:
    """An index that is writing the same brain may cross with this, and Postgres then ends one of the two."""
    for last in (False, False, True):
        try:
            await act()
            await session.commit()
            return
        except DBAPIError as exc:
            await session.rollback()
            if last or getattr(exc.orig, "sqlstate", None) != DEADLOCK:
                raise


async def delete_brain(session: AsyncSession, brain_id: Any) -> None:
    async def act() -> None:
        await _let_go(session, Brain.id == brain_id)
        await _close_proposals(session, Brain.id == brain_id)
        await session.execute(delete(Brain).where(Brain.id == brain_id))

    await _twice(session, act)


async def delete_project(session: AsyncSession, project_id: Any) -> None:
    async def act() -> None:
        await session.execute(select(Project.id).where(Project.id == project_id).with_for_update())
        await _let_go(session, Brain.project_id == project_id)
        await _close_proposals(session, Brain.project_id == project_id)
        await session.execute(delete(Project).where(Project.id == project_id))

    await _twice(session, act)


def untag(access: RegistryAccess) -> int:
    """Take every tag away from a repository. Blocking; run it in a thread."""
    registry = access.client.registry
    host, _, name = access.repository.partition("/")
    taken = 0
    while True:
        try:
            tags = asyncio.run(access.client.list_tags(access.repository))
        except ReferenceNotFoundError:
            return taken  # nothing was ever pushed
        if not tags:
            return taken
        gone = 0
        for tag in tags:
            answer = registry.do_request(f"{registry.prefix}://{host}/v2/{name}/manifests/{tag}", "DELETE", headers={})
            if answer.status_code not in (202, 404):
                raise RemovalError(f"tag of {name}: {answer.status_code}")
            gone += answer.status_code == 202
        if not gone:
            raise RemovalError(f"{name} goes on listing tags it does not have")
        taken += gone


async def empty_repositories(session: AsyncSession, key: SigningKey) -> int:
    """Untag the repositories whose brain is gone. One that fails is tried again on the next run."""
    due = select(RepositoryName.name).where(
        RepositoryName.gone_at < utcnow() - SETTLE_AFTER,
        # a brain may spell its own name like this: it only waits longer
        ~RepositoryName.name.endswith(DRAFT_SUFFIX) | (RepositoryName.gone_at < utcnow() - DRAFT_SETTLE_AFTER),
        RepositoryName.emptied_at.is_(None),
    )
    names = list(await session.scalars(due.order_by(RepositoryName.gone_at).limit(PER_RUN)))
    await session.commit()
    emptied, started = 0, monotonic()
    for name in names:
        if monotonic() - started > RUN_SECONDS:
            break
        # nothing that has a brain is touched, whatever its mark says
        held = or_(
            Brain.repository == name,
            Brain.draft_repository == name,
            Brain.draft_repository == name + DRAFT_SUFFIX,
        )
        if await session.scalar(select(Brain.id).where(held)):
            log.error("a repository marked as gone has a brain: left as it is")
            await session.commit()
            continue
        await session.commit()
        try:
            await asyncio.to_thread(untag, hosted_access(name, key, ("pull", "delete"), timeout=30))
        except Exception as exc:  # noqa: BLE001 - the registry may be away or paused; the others go on
            log.error("could not empty the repository of a deleted brain: %s", type(exc).__name__)
            continue
        await session.execute(update(RepositoryName).where(RepositoryName.name == name).values(emptied_at=utcnow()))
        await session.commit()
        emptied += 1
    return emptied


async def drop_installs(session: AsyncSession) -> int:
    """Delete the unpacked copies of brains that are no longer here. A copy another brain also publishes becomes that
    brain's."""
    known = select(Brain.id).where(Brain.repository == BrainInstall.repository).exists()
    dropped = 0
    for digest in list(await session.scalars(select(BrainInstall.manifest_digest).where(~known))):
        if await lock_held("install", digest):
            continue
        row = await session.get(BrainInstall, digest, populate_existing=True)
        if row is None:
            continue
        same = select(Brain.repository, BrainHead.tag).join(BrainHead, BrainHead.brain_id == Brain.id)
        other = (await session.execute(same.where(BrainHead.manifest_digest == digest).limit(1))).first()
        # one that is not ready has nothing to hand over: the other brain makes its own, at its own path
        if other is not None and row.state == "ready":
            row.repository, row.tag = other
        elif await asyncio.to_thread(discard, row.path):
            forget(digest)
            await session.delete(row)
            dropped += 1
        await session.commit()
    return dropped
