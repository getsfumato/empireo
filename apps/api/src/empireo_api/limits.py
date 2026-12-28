"""What an account holds, and whether its plan has room for more (ADR-0016).

Nothing is refused while billing is off. A read is never refused, and nothing is ever deleted: a plan without room
stops what is new.
"""

from __future__ import annotations

from calendar import monthrange
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, Project, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint, Entitlement, Subscription
from empireo_api.plans import CATALOGUE, PLANS, Limit, limits_of
from empireo_api.settings import settings
from empireo_api.usage import record

GB, MIB = 2**30, 2**20
# a day of storage over a paid plan, in MiB-months: a day is one part of its month
STORAGE_OVER = "registry.storage_over"
# the plan of an account that was given none, once billing is on
DEFAULT_PLAN = "free"


def plan_of(entitlement: Entitlement | None) -> str | None:
    if entitlement is not None:
        return entitlement.plan
    return DEFAULT_PLAN if settings.billing_enabled else None


def limits_from(entitlement: Entitlement | None) -> dict[str, int | None]:
    return limits_of(plan_of(entitlement), entitlement.capabilities if entitlement else {})


def pays_over(plan: str | None) -> bool:
    """Whether more storage than the plan includes is sold rather than refused: on every plan that is paid."""
    known = PLANS.get(plan or "")
    return known is not None and known.month > 0 and "storage_gb" in known.limits and "storage_gb" in CATALOGUE.over


def room(entitlement: Entitlement | None, name: Limit) -> int | None:
    """The limit that is applied; null has no ceiling. A plan that says nothing of it has what everybody has."""
    limits = limits_from(entitlement)
    return limits[name] if name in limits else PLANS[DEFAULT_PLAN].limits.get(name)


async def storage_bytes(session: AsyncSession, owner: UUID) -> int:
    """Every blob of the account's brains, once each: the registry keeps one copy whoever refers to it."""
    blob = func.jsonb_each_text(BrainFootprint.blobs).table_valued("key", "value")
    each = (
        select(blob.c.key, func.max(cast(blob.c.value, BigInteger)).label("size"))
        .select_from(BrainFootprint)
        .join(Brain, Brain.id == BrainFootprint.brain_id)
        .join(Project, Project.id == Brain.project_id)
        .join(blob, blob.c.key.is_not(None))
        .where(Project.owner_user_id == owner)
        .group_by(blob.c.key)
        .subquery()
    )
    return int(await session.scalar(select(func.coalesce(func.sum(each.c.size), 0))) or 0)


async def private_brains(session: AsyncSession, owner: UUID) -> int:
    """The private brains hosted here. One linked from another registry is not."""
    mine = (Project.owner_user_id == owner, Brain.visibility == "private", Brain.provider == "hosted")
    count = select(func.count()).select_from(Brain).join(Project, Project.id == Brain.project_id).where(*mine)
    return int(await session.scalar(count) or 0)


async def storage_full(session: AsyncSession, owner: UUID) -> bool:
    """Whether a push to this account's brains is refused."""
    if not settings.billing_enabled:
        return False
    entitlement = await session.get(Entitlement, owner)
    limit = room(entitlement, "storage_gb")
    if limit is None or pays_over(plan_of(entitlement)):
        return False
    return await storage_bytes(session, owner) >= limit * GB


async def require_private_room(session: AsyncSession, owner: UUID) -> None:
    """Before one more brain is private, and before anything else is written: the owner's row is taken first, as when
    an account is closed, and held until the commit. Two at once are counted in turn."""
    if not settings.billing_enabled:
        return
    limit = room(await session.get(Entitlement, owner), "private_brains")
    if limit is None:
        return
    await session.execute(select(User.id).where(User.id == owner).with_for_update(key_share=True))
    if await private_brains(session, owner) >= limit:
        raise HTTPException(
            402, {"code": "private_brains_limit", "message": f"the owner's plan includes {limit} private brains"}
        )


def charges_over(entitlement: Entitlement | None, subscription: Subscription | None) -> bool:
    """Whether storage over the plan is charged to this account: it pays at Polar, with a price for it."""
    if not settings.billing_enabled or not settings.polar_storage_meter:
        return False
    if entitlement is None or entitlement.source != "polar" or subscription is None or not subscription.metered:
        return False
    return pays_over(entitlement.plan)


async def _record_over(session: AsyncSession, owner: UUID, held: int, now: datetime) -> None:
    """What the day adds to the invoice. Rounded down, and nothing for a day that was not counted."""
    entitlement = await session.get(Entitlement, owner)
    limit = room(entitlement, "storage_gb")
    if limit is None or not charges_over(entitlement, await session.get(Subscription, owner)):
        return
    over = held - limit * GB
    share = over // (MIB * monthrange(now.year, now.month)[1])
    if share > 0:
        details = {"unit": "mib_months", "over_bytes": over, "limit_gb": limit}
        await record(session, owner, STORAGE_OVER, share, f"over:{owner}:{now:%Y-%m-%d}", details, at=now)


def _stale(older_than: timedelta) -> tuple[Any, ...]:
    fresh = select(BrainFootprint.brain_id).where(BrainFootprint.measured_at > utcnow() - older_than)
    return Brain.provider == "hosted", Brain.id.not_in(fresh)


async def unmeasured(session: AsyncSession, most: int, older_than: timedelta = timedelta(hours=20)) -> list[str]:
    """The hosted repositories nobody counted lately, the longest forgotten first: pushed before counting existed, or a
    count that failed."""
    stale = select(Brain.repository).outerjoin(BrainFootprint).where(*_stale(older_than))
    return list(await session.scalars(stale.order_by(BrainFootprint.measured_at.nullsfirst(), Brain.id).limit(most)))


async def record_holdings(session: AsyncSession, now: datetime | None = None) -> int:
    """Today's gauges in the ledger, once a day: bytes per account and branches per brain. An account with a brain still
    to be counted waits, until the last hour of the day."""
    now = now or utcnow()
    day = f"{now:%Y-%m-%d}"
    measured = (
        select(Project.owner_user_id, Brain.id, BrainFootprint.branches)
        .join(Brain, Brain.project_id == Project.id)
        .join(BrainFootprint, BrainFootprint.brain_id == Brain.id)
    )
    waiting = select(Project.owner_user_id).join(Brain, Brain.project_id == Project.id)
    late = set(await session.scalars(waiting.where(*_stale(timedelta(days=1)))))
    if now.hour < 23:
        measured = measured.where(Project.owner_user_id.not_in(late))
    accounts: dict[UUID, list[tuple[UUID, int]]] = {}
    for owner, brain, branches in await session.execute(measured):
        accounts.setdefault(owner, []).append((brain, branches))
    written = 0
    for owner, brains in accounts.items():
        try:
            held = await storage_bytes(session, owner)
            name = "registry.storage_snapshot"
            new = await record(session, owner, name, held, f"storage:{owner}:{day}", {"unit": "bytes"}, at=now)
            if new and owner not in late:  # an old count is good enough to show, not to charge
                await _record_over(session, owner, held, now)
            for brain, branches in brains:
                if branches:
                    details = {"unit": "tags", "brain_id": str(brain)}
                    await record(
                        session, owner, "registry.branches", branches, f"branches:{brain}:{day}", details, at=now
                    )
            await session.commit()
            written += new
        except IntegrityError:
            await session.rollback()  # the account was closed meanwhile; the others go on
    return written
