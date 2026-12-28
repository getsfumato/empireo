"""/me/billing: the plan, and what the month measured. It reads the ledger and calls no payment provider (ADR-0010)."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import String, cast, func, select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import Brain, Project
from empireo_api.db.models import Entitlement, Subscription, UsageEvent
from empireo_api.plans import limits_of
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


class BillingOut(BaseModel):
    enabled: bool
    plan: str | None
    source: str | None
    # by name, as in plans.json; null has no ceiling. Empty without a plan.
    limits: dict[str, int | None]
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
    given = entitlement is not None and entitlement.source != "polar"
    return BillingOut(
        enabled=settings.billing_enabled,
        plan=entitlement.plan if entitlement else None,
        source=entitlement.source if entitlement else None,
        limits=limits_of(entitlement.plan, limits) if entitlement else {},
        subscription=SubscriptionOut.of(await session.get(Subscription, user.id)),
        offers=list(settings.polar_products) if settings.billing_enabled and not given else [],
        yearly=list(settings.polar_yearly_products) if settings.billing_enabled and not given else [],
        month=f"{start:%Y-%m}",
        since=await session.scalar(select(func.min(UsageEvent.occurred_at)).where(UsageEvent.user_id == user.id)),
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
