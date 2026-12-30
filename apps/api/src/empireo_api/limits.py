"""What an account holds, and whether its plan has room for more (ADR-0016).

Storage and private brains are not refused while billing is off. A structural read is never refused, and nothing is
ever deleted: a plan without room stops what is new. Paid BYO runtime queries are refused without a runtime or
complete entitlement even while billing is off, so enabling the query flag cannot open unmetered usage.
"""

from __future__ import annotations

import logging
from calendar import monthrange
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import BigInteger, cast, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from empireo_api.db import Brain, Project, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint, Entitlement, Subscription, UsageEvent
from empireo_api.locks import redis_client
from empireo_api.plans import CATALOGUE, PLANS, Limit, limits_of
from empireo_api.settings import settings
from empireo_api.usage import record

log = logging.getLogger("empireo.limits")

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


# runtime and complete are the plans that may run paid BYO queries
RUNTIME_PLANS = frozenset({"runtime", "complete"})
QUERY_EVENTS = ("query.search", "query.explain")
PAGE_EVENT = "runtime.pages"
EMBEDDING_EVENT = "runtime.embedding_tokens"
MTOKENS = 1_000_000
# Redis holds live reservations; two extra days cover a late write at the boundary
QUOTA_TTL_PAD = timedelta(days=2)
# an unfinished reservation is given back after this, so a crash cannot keep the allowance
HOLD_TTL_SECONDS = 120

_CLEAN = """
local expired = redis.call('ZRANGEBYSCORE', KEYS[2], '-inf', ARGV[1])
for _, id in ipairs(expired) do
  redis.call('HDEL', KEYS[1], id)
  redis.call('ZREM', KEYS[2], id)
end
"""

_LIVE = """
local live = 0
local held = redis.call('HVALS', KEYS[1])
for _, value in ipairs(held) do
  live = live + tonumber(value)
end
"""

_RESERVE = (
    _CLEAN
    + _LIVE
    + """
local amount = tonumber(ARGV[3])
local limit = tonumber(ARGV[4])
local used = tonumber(ARGV[5]) + live
if limit >= 0 and used + amount > limit then
  return {0, used}
end
redis.call('HSET', KEYS[1], ARGV[2], amount)
redis.call('ZADD', KEYS[2], ARGV[7], ARGV[2])
redis.call('EXPIRE', KEYS[1], ARGV[6])
redis.call('EXPIRE', KEYS[2], ARGV[6])
return {1, used + amount}
"""
)

_RELEASE = (
    _CLEAN
    + """
redis.call('HDEL', KEYS[1], ARGV[2])
redis.call('ZREM', KEYS[2], ARGV[2])
return 1
"""
)

_COMMIT = """
redis.call('HDEL', KEYS[1], ARGV[1])
redis.call('ZREM', KEYS[2], ARGV[1])
return 1
"""


@dataclass
class QuotaHold:
    """A reserved slice of a monthly runtime meter."""

    owner: UUID
    meter: Limit
    amount: int
    holds_key: str | None
    expiry_key: str | None
    hold_id: str | None
    external_id: str
    billable: bool
    reserved: bool = False


def runtime_entitled(entitlement: Entitlement | None) -> bool:
    """Whether this account may consume paid BYO runtime usage."""
    return entitlement is not None and entitlement.plan in RUNTIME_PLANS


def query_billable(entitlement: Entitlement | None, *, external: bool) -> bool:
    """Paid runtime usage is billable. Hosted queries stay unbilled unless the plan includes a query allowance."""
    if external:
        return runtime_entitled(entitlement)
    return "queries" in limits_from(entitlement)


def month_bounds(now: datetime | None = None) -> tuple[datetime, datetime]:
    now = (now or utcnow()).astimezone(UTC)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    end = start.replace(year=start.year + start.month // 12, month=start.month % 12 + 1)
    return start, end


def holds_key(owner: UUID, meter: Limit, start: datetime) -> str:
    return f"empireo:quota:holds:{owner}:{meter}:{start:%Y-%m}"


def expiry_key(owner: UUID, meter: Limit, start: datetime) -> str:
    return f"empireo:quota:expiry:{owner}:{meter}:{start:%Y-%m}"


def _event_names(meter: Limit) -> tuple[str, ...]:
    if meter == "queries":
        return QUERY_EVENTS
    if meter == "pages":
        return (PAGE_EVENT,)
    if meter == "embedding_mtokens":
        return (EMBEDDING_EVENT,)
    raise ValueError(meter)


def _ceiling(entitlement: Entitlement | None, meter: Limit) -> int | None | bool:
    """False when the plan does not meter this; None when it is unlimited; otherwise the ceiling in ledger units."""
    limits = limits_from(entitlement)
    if meter not in limits:
        return False
    limit = limits[meter]
    if limit is None:
        return None
    return limit * MTOKENS if meter == "embedding_mtokens" else limit


async def require_runtime_plan(session: AsyncSession, owner: UUID) -> Entitlement:
    entitlement = await session.get(Entitlement, owner)
    if not runtime_entitled(entitlement):
        raise HTTPException(
            402,
            {
                "code": "runtime_plan_required",
                "message": "paid BYO runtime needs a runtime or complete plan",
            },
        )
    return entitlement


async def used_this_month(session: AsyncSession, owner: UUID, meter: Limit, now: datetime | None = None) -> int:
    start, end = month_bounds(now)
    total = await session.scalar(
        select(func.coalesce(func.sum(UsageEvent.quantity), 0)).where(
            UsageEvent.user_id == owner,
            UsageEvent.name.in_(_event_names(meter)),
            UsageEvent.occurred_at >= start,
            UsageEvent.occurred_at < end,
            UsageEvent.details["billable"].as_boolean().is_(True),
        )
    )
    return int(total or 0)


async def _fresh_used_this_month(session: AsyncSession, owner: UUID, meter: Limit) -> int:
    """Count committed usage on a new session, so the request transaction cannot hide a concurrent commit."""
    bind = session.bind
    if bind is None:
        await session.commit()
        return await used_this_month(session, owner, meter)
    factory = async_sessionmaker(bind, expire_on_commit=False)
    async with factory() as fresh:
        return await used_this_month(fresh, owner, meter)


def _unavailable() -> HTTPException:
    return HTTPException(503, {"code": "QUOTA_UNAVAILABLE", "retryable": True})


def _exceeded(meter: Limit, limit: int) -> HTTPException:
    shown = limit // MTOKENS if meter == "embedding_mtokens" else limit
    return HTTPException(
        402, {"code": f"{meter}_limit", "message": f"the owner's plan includes {shown} {meter} a month"}
    )


async def reserve_runtime(
    session: AsyncSession,
    owner: UUID,
    meter: Limit,
    amount: int,
    *,
    external_id: str,
    billable: bool,
) -> QuotaHold:
    """Take `amount` from the month before the work runs. Concurrent callers cannot pass the ceiling."""
    if amount < 0:
        raise ValueError("usage must be nonnegative")
    entitlement = await session.get(Entitlement, owner)
    ceiling = _ceiling(entitlement, meter)
    hold = QuotaHold(owner, meter, amount, None, None, None, external_id, billable)
    if ceiling is False:
        return hold
    start, end = month_bounds()
    held, expiry = holds_key(owner, meter, start), expiry_key(owner, meter, start)
    ttl = max(int((end + QUOTA_TTL_PAD - utcnow()).total_seconds()), 60)
    now = int(utcnow().timestamp())
    hold_id = str(uuid4())
    try:
        client = await redis_client()
        # Holds first, then Postgres: a query that finishes between the two reads stays visible in one of them.
        await client.eval(_CLEAN, 2, held, expiry, now)
        seed = await used_this_month(session, owner, meter)
        limit = -1 if ceiling is None else int(ceiling)
        taken = await client.eval(
            _RESERVE, 2, held, expiry, now, hold_id, amount, limit, seed, ttl, now + HOLD_TTL_SECONDS
        )
    except HTTPException:
        raise
    except Exception:
        log.error("runtime quota store is unavailable")
        raise _unavailable() from None
    ok, _current = int(taken[0]), int(taken[1])
    if not ok:
        raise _exceeded(meter, int(ceiling or 0))
    hold.holds_key, hold.expiry_key, hold.hold_id, hold.reserved = held, expiry, hold_id, True
    # The Postgres seed can still be stale. A hold is dropped only after its usage is committed,
    # so live holds are read first and the later Postgres count is taken on a fresh session.
    try:
        await client.eval(_CLEAN, 2, held, expiry, int(utcnow().timestamp()))
        live = sum(int(value) for value in await client.hvals(held))
        committed = await _fresh_used_this_month(session, owner, meter)
    except Exception:
        await release_runtime(hold)
        log.error("runtime quota store is unavailable")
        raise _unavailable() from None
    if ceiling is not None and committed + live > int(ceiling):
        await release_runtime(hold)
        raise _exceeded(meter, int(ceiling))
    return hold


async def commit_runtime(hold: QuotaHold | None) -> None:
    """Drop the live hold after Postgres has recorded the usage. Expiry must not refund that event."""
    if hold is None or not hold.reserved or hold.holds_key is None or hold.hold_id is None:
        return
    try:
        client = await redis_client()
        await client.eval(_COMMIT, 2, hold.holds_key, hold.expiry_key, hold.hold_id)
    except Exception:
        log.error("could not commit a runtime quota reservation")
    hold.reserved = False


async def release_runtime(hold: QuotaHold | None) -> None:
    """Give back a reservation after a failed or cancelled query."""
    if hold is None or not hold.reserved or hold.holds_key is None or hold.hold_id is None:
        return
    try:
        client = await redis_client()
        await client.eval(_RELEASE, 2, hold.holds_key, hold.expiry_key, int(utcnow().timestamp()), hold.hold_id)
    except Exception:
        log.error("could not release a runtime quota reservation")
    hold.reserved = False


async def prepare_query(session: AsyncSession, owner: UUID, *, external: bool) -> QuotaHold:
    """Authorize paid BYO runtime and reserve one query before the gateway runs."""
    entitlement = await session.get(Entitlement, owner)
    if external:
        entitlement = await require_runtime_plan(session, owner)
    external_id = str(uuid4())
    billable = query_billable(entitlement, external=external)
    ceiling = _ceiling(entitlement, "queries")
    if not external and ceiling is False:
        return QuotaHold(owner, "queries", 1, None, None, None, external_id, billable)
    return await reserve_runtime(session, owner, "queries", 1, external_id=external_id, billable=billable)
