"""/me/billing: the plan, and what the month measured. It reads the ledger and calls no payment provider (ADR-0010)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import BigInteger, String, cast, func, select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import Brain, Project
from empireo_api.db.models import BrainFootprint, Entitlement, Subscription, UsageEvent
from empireo_api.limits import GB, charges_over, limits_from, pays_over, plan_of, private_brains, room, storage_bytes
from empireo_api.plans import CATALOGUE
from empireo_api.settings import settings
from empireo_api.users.subscriptions import SubscriptionOut

router = APIRouter(prefix="/me/billing", tags=["users"])

# what is measured today, and in what
METERS = {"registry.egress": "bytes", "query.search": "requests", "query.explain": "requests"}


class MeterOut(BaseModel):
    name: str
    unit: str
    quantity: int
    # the part a plan would charge for; the rest is absorbed
    billable: int
    limit: int | None


class BrainUsageOut(BaseModel):
    # null when the brain was deleted since: what it used stays in the month
    project: str | None
    brain: str | None
    egress: int
    queries: int


class HeldBrainOut(BaseModel):
    project: str
    brain: str
    # by itself: two brains may share a blob, which the account's total counts once
    bytes: int
    branches: int


class HeldOut(BaseModel):
    """What the account holds now, whatever month is being read."""

    storage: int
    storage_limit: int | None
    # past the limit the plan charges for more, rather than refusing a push
    pays_over: bool
    # dollars per GB-month past the limit; null while it is not charged
    over_price: float | None
    private_brains: int
    private_brains_limit: int | None
    brains: list[HeldBrainOut]


class BillingOut(BaseModel):
    enabled: bool
    # payments go through Polar's sandbox: no real money moves
    sandbox: bool
    plan: str | None
    # where the plan comes from; null for the one everybody has
    source: str | None
    # by name, as in plans.json; null has no ceiling. Empty without a plan.
    limits: dict[str, int | None]
    held: HeldOut
    subscription: SubscriptionOut | None
    # the plans one can subscribe to; none with billing off
    offers: list[str]
    # of those, the ones that can be paid by the year too
    yearly: list[str]
    month: str
    since: datetime | None
    meters: list[MeterOut]
    brains: list[BrainUsageOut]


def _month(value: str | None) -> tuple[datetime, datetime]:
    now = datetime.now(UTC)
    try:
        start = datetime.strptime(value, "%Y-%m").replace(tzinfo=UTC) if value else now.replace(day=1)
        start = start.replace(hour=0, minute=0, second=0, microsecond=0)
        return start, start.replace(year=start.year + start.month // 12, month=start.month % 12 + 1)
    except ValueError as exc:
        raise HTTPException(422, {"code": "bad_month", "message": "a month is written YYYY-MM"}) from exc


@router.get("", response_model=BillingOut)
async def billing(
    user: CurrentUser, session: DbSession, month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$")
) -> BillingOut:
    start, end = _month(month)
    entitlement = await session.get(Entitlement, user.id)
    limits = entitlement.capabilities if entitlement else {}
    mine = (UsageEvent.user_id == user.id, UsageEvent.occurred_at >= start, UsageEvent.occurred_at < end)
    mine = (*mine, UsageEvent.name.in_(METERS))
    total = func.sum(UsageEvent.quantity)
    charged = total.filter(UsageEvent.details["billable"].as_boolean())
    measured = {
        name: (int(quantity), int(billable or 0))
        for name, quantity, billable in await session.execute(
            select(UsageEvent.name, total, charged).where(*mine).group_by(UsageEvent.name)
        )
    }
    brain_id = UsageEvent.details["brain_id"].as_string()
    per_brain = await session.execute(
        select(
            Project.slug,
            Brain.slug,
            func.coalesce(total.filter(UsageEvent.name == "registry.egress"), 0).label("egress"),
            func.coalesce(total.filter(UsageEvent.name.startswith("query.")), 0).label("queries"),
        )
        .select_from(UsageEvent)
        .outerjoin(Brain, cast(Brain.id, String) == brain_id)
        .outerjoin(Project, Project.id == Brain.project_id)
        .where(*mine)
        .group_by(Project.slug, Brain.slug)
        .order_by(Project.slug.nullslast(), Brain.slug)
    )
    plan, allowed = plan_of(entitlement), limits_from(entitlement)
    enforced = settings.billing_enabled
    storage_gb = room(entitlement, "storage_gb") if enforced else allowed.get("storage_gb")
    private_limit = room(entitlement, "private_brains") if enforced else allowed.get("private_brains")
    blob = func.jsonb_each_text(BrainFootprint.blobs).table_valued("key", "value")
    size = select(func.coalesce(func.sum(cast(blob.c.value, BigInteger)), 0)).select_from(blob).scalar_subquery()
    held = await session.execute(
        select(Project.slug, Brain.slug, size, BrainFootprint.branches)
        .select_from(BrainFootprint)
        .join(Brain, Brain.id == BrainFootprint.brain_id)
        .join(Project, Project.id == Brain.project_id)
        .where(Project.owner_user_id == user.id)
        .order_by(Project.slug, Brain.slug)
    )
    subscription = await session.get(Subscription, user.id)
    given = entitlement is not None and entitlement.source != "polar"
    return BillingOut(
        enabled=settings.billing_enabled,
        sandbox=settings.polar_server == "sandbox",
        plan=plan,
        source=entitlement.source if entitlement else None,
        limits=allowed,
        held=HeldOut(
            storage=await storage_bytes(session, user.id),
            storage_limit=None if storage_gb is None else storage_gb * GB,
            pays_over=pays_over(plan),
            over_price=CATALOGUE.over["storage_gb"] if charges_over(entitlement, subscription) else None,
            private_brains=await private_brains(session, user.id),
            private_brains_limit=private_limit,
            brains=[HeldBrainOut(project=p, brain=b, bytes=int(size), branches=n) for p, b, size, n in held],
        ),
        subscription=SubscriptionOut.of(subscription),
        offers=list(settings.polar_products) if settings.billing_enabled and not given else [],
        yearly=list(settings.polar_yearly_products) if settings.billing_enabled and not given else [],
        month=f"{start:%Y-%m}",
        since=await session.scalar(select(func.min(UsageEvent.occurred_at)).where(*mine[:1], mine[-1])),
        meters=[
            MeterOut(
                name=name,
                unit=unit,
                quantity=measured.get(name, (0, 0))[0],
                billable=measured.get(name, (0, 0))[1],
                limit=limits[name] if type(limits.get(name)) is int else None,
            )
            for name, unit in METERS.items()
        ],
        brains=[
            BrainUsageOut(project=project, brain=brain, egress=int(egress), queries=int(queries))
            for project, brain, egress, queries in per_brain
        ],
    )
