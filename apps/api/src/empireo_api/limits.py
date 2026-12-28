"""What an account holds, and whether its plan has room for more (ADR-0016).

Nothing is refused while billing is off. A read is never refused, and nothing is ever deleted: a plan without room
stops what is new.
"""

from __future__ import annotations

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, Project, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint, Entitlement
from empireo_api.plans import CATALOGUE, PLANS, limits_of
from empireo_api.settings import settings
from empireo_api.usage import record

GB = 2**30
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
    return known is not None and known.month > 0 and "storage_gb" in CATALOGUE.over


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
    limit = limits_from(entitlement).get("storage_gb")
    if limit is None or pays_over(plan_of(entitlement)):
        return False
    return await storage_bytes(session, owner) >= limit * GB


async def require_private_room(session: AsyncSession, owner: UUID) -> None:
    """Before one more brain is private. The owner's row is held until the commit: two at once are counted in turn."""
    if not settings.billing_enabled:
        return
    limit = limits_from(await session.get(Entitlement, owner)).get("private_brains")
    if limit is None:
        return
    await session.execute(select(User.id).where(User.id == owner).with_for_update(key_share=True))
    if await private_brains(session, owner) >= limit:
        raise HTTPException(
            402, {"code": "private_brains_limit", "message": f"the owner's plan includes {limit} private brains"}
        )


async def record_holdings(session: AsyncSession) -> int:
    """Today's gauges in the ledger, once a day: bytes per account and branches per brain."""
    now = utcnow()
    day = f"{now:%Y-%m-%d}"
    measured = (
        select(Project.owner_user_id, Brain.id, BrainFootprint.branches)
        .join(Brain, Brain.project_id == Project.id)
        .join(BrainFootprint, BrainFootprint.brain_id == Brain.id)
        .order_by(Project.owner_user_id)
    )
    rows = (await session.execute(measured)).all()
    written = 0
    for owner in dict.fromkeys(row.owner_user_id for row in rows):
        held = await storage_bytes(session, owner)
        name = "registry.storage_snapshot"
        written += await record(session, owner, name, held, f"storage:{owner}:{day}", {"unit": "bytes"}, at=now)
    for owner, brain, branches in rows:
        if branches:
            details = {"unit": "tags", "brain_id": str(brain)}
            await record(session, owner, "registry.branches", branches, f"branches:{brain}:{day}", details, at=now)
    await session.commit()
    return written


async def unmeasured(session: AsyncSession, older_than: timedelta = timedelta(hours=20)) -> list[str]:
    """The hosted repositories nobody counted lately: pushed before counting existed, or a count that failed."""
    fresh = select(BrainFootprint.brain_id).where(BrainFootprint.measured_at > utcnow() - older_than)
    stale = select(Brain.repository).where(Brain.provider == "hosted", Brain.id.not_in(fresh))
    return list(await session.scalars(stale.order_by(Brain.repository)))
