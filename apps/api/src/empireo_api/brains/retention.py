"""Expire only managed ingest tags. Never delete manifests by digest."""

import asyncio
import logging
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from empireo_api.brains.clients import hosted_access
from empireo_api.db import Brain
from empireo_api.db.base import utcnow
from empireo_api.db.models import DraftRetention, MirrorRetention, PublicationFence, RuntimeJob, SigningRequest
from empireo_api.settings import DRAFT_SUFFIX, settings

log = logging.getLogger(__name__)


async def schedule(session, job, output, upstream):
    if settings.draft_retention_enabled and job.recover_until is not None:
        due = max(utcnow() + timedelta(days=7), job.recover_until + timedelta(hours=2))
        await session.execute(
            insert(DraftRetention)
            .values(
                job_id=job.id,
                brain_id=job.brain_id,
                upstream_id=upstream,
                repository=output,
                expires_at=due,
                next_attempt=due,
            )
            .on_conflict_do_nothing(index_elements=[DraftRetention.job_id])
        )


async def require_available(session, job_id, *, lock=False):
    stmt = select(DraftRetention.expires_at).where(DraftRetention.job_id == job_id)
    expires = await session.scalar(stmt.with_for_update() if lock else stmt)
    if expires and expires <= utcnow():
        raise HTTPException(410, {"code": "draft_expired"})


def remove_tag(row, key, tag=None):
    access = hosted_access(row.repository, key, ("pull", "delete"), timeout=10)
    registry = access.client.registry
    host, _, name = row.repository.partition("/")
    tag = tag or f"ingest-{row.upstream_id.hex}"
    response = registry.do_request(f"{registry.prefix}://{host}/v2/{name}/manifests/{tag}", "DELETE", headers={})
    if response.status_code not in (202, 404):
        raise RuntimeError("draft tag removal refused")


async def schedule_mirror(session, brain, repository):
    """Record the mirror before it is written. A later write refreshes the same window."""
    if not settings.draft_retention_enabled:
        return
    due = utcnow() + timedelta(days=7)
    await session.execute(
        insert(MirrorRetention)
        .values(brain_id=brain.id, repository=repository, expires_at=due, next_attempt=due)
        .on_conflict_do_update(
            index_elements=[MirrorRetention.brain_id],
            set_={"repository": repository, "expires_at": due, "next_attempt": due},
        )
    )


def empty_mirror(repository, key):
    from empireo_api.brains.removal import untag

    untag(hosted_access(repository, key, ("pull", "delete"), timeout=10))


async def mirror_needed(session, brain_id, now):
    held = await session.scalar(
        select(SigningRequest.id)
        .join(RuntimeJob, RuntimeJob.id == SigningRequest.job_id)
        .where(
            RuntimeJob.brain_id == brain_id,
            (SigningRequest.status == "publishing")
            | ((SigningRequest.status == "pending") & (SigningRequest.expires_at > now)),
        )
    )
    live = await session.scalar(
        select(DraftRetention.job_id).where(DraftRetention.brain_id == brain_id, DraftRetention.expires_at > now)
    )
    return held is not None or live is not None


async def collect(session, key):
    if not settings.draft_retention_enabled:
        return 0
    removed = 0
    for _ in range(50):
        now = utcnow()
        due = (
            await session.execute(
                select(DraftRetention, Brain.repository)
                .join(Brain, Brain.id == DraftRetention.brain_id)
                .where(
                    DraftRetention.next_attempt <= now,
                    DraftRetention.expires_at <= now,
                    Brain.draft_repository == DraftRetention.repository,
                )
                .order_by(DraftRetention.next_attempt)
                .limit(1)
                .with_for_update(of=DraftRetention, skip_locked=True)
            )
        ).first()
        if not due:
            break
        row, source = due
        row.next_attempt = now + timedelta(hours=1)
        active = await session.scalar(
            select(SigningRequest.id).where(
                SigningRequest.job_id == row.job_id,
                (SigningRequest.status == "publishing")
                | ((SigningRequest.status == "pending") & (SigningRequest.expires_at > now)),
            )
        )
        hosted_draft = row.repository == source + DRAFT_SUFFIX and source.partition("/")[0] == settings.registry_host
        empireo_draft = row.repository.partition("/")[0] == settings.registry_host
        fence_key = source if hosted_draft else row.repository.removesuffix(DRAFT_SUFFIX)
        if (
            empireo_draft
            and (hosted_draft or source.partition("/")[0] != settings.registry_host)
            and not active
            and not await session.get(PublicationFence, source)
            and not await session.get(PublicationFence, fence_key)
        ):
            try:
                await asyncio.to_thread(remove_tag, row, key)
            except Exception as exc:  # noqa: BLE001 - retry next hour without leaking registry details
                log.warning("draft tag cleanup failed (%s)", type(exc).__name__)
            else:
                removed += 1
                row.next_attempt = None
        await session.commit()
    removed += await collect_mirrors(session, key)
    return removed


async def collect_mirrors(session, key):
    if not settings.draft_retention_enabled:
        return 0
    removed = 0
    for _ in range(50):
        now = utcnow()
        brain_id = await session.scalar(
            select(MirrorRetention.brain_id)
            .where(MirrorRetention.next_attempt <= now, MirrorRetention.expires_at <= now)
            .order_by(MirrorRetention.next_attempt)
            .limit(1)
        )
        if brain_id is None:
            break
        brain = await session.get(Brain, brain_id, with_for_update=True)
        row = await session.get(MirrorRetention, brain_id, with_for_update=True)
        if row is None or row.next_attempt is None or row.next_attempt > now or row.expires_at > now:
            await session.commit()
            continue
        row.next_attempt = now + timedelta(hours=1)
        if brain is None or row.expires_at > now or await mirror_needed(session, row.brain_id, now):
            await session.commit()
            continue
        try:
            await asyncio.to_thread(empty_mirror, row.repository, key)
        except Exception as exc:  # noqa: BLE001 - retry next hour without leaking registry details
            log.warning("mirror cleanup failed (%s)", type(exc).__name__)
        else:
            # A writer that waited on the brain lock refreshes expires_at before it writes.
            fresh = await session.get(MirrorRetention, row.brain_id, populate_existing=True)
            if (
                fresh is not None
                and fresh.expires_at <= utcnow()
                and not await mirror_needed(session, row.brain_id, utcnow())
            ):
                fresh.next_attempt = None
                removed += 1
        await session.commit()
    return removed
