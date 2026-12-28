"""Subscriptions, held by Polar (ADR-0010, sandbox only). Polar has the prices, the card and the invoices; here is only
what an account's subscription is now, and the plan it gives."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Literal, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from polar.base import PolarClientError, PolarDeserializationError, PolarError
from polar.v2026_10 import PolarAsync
from polar.v2026_10.outputs import CustomerStateSubscription
from polar.v2026_10.outputs import Subscription as PolarSubscription
from polar.v2026_10.webhooks import validate_event
from polar.webhooks import PolarWebhookError, PolarWebhookUnknownTypeError, PolarWebhookVerificationError
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import User, get_session
from empireo_api.db.models import BillingEvent, Entitlement, Subscription
from empireo_api.settings import Settings, settings

log = logging.getLogger("empireo.billing")
router = APIRouter(prefix="/me/billing", tags=["users"])
hook = APIRouter(tags=["hooks"])

# the plan is given; it charges by itself, and so can be cancelled; nothing is left of it. The rest is in between: a
# pause, a first payment not finished
LIVE = frozenset({"active", "trialing"})
CHARGING = LIVE | {"past_due"}
OVER = frozenset({"canceled", "unpaid", "incomplete_expired", "trial_ended"})
# the plan of a subscription to a product Empireo does not know
NO_PLAN = "-"
T = TypeVar("T")


def polar_from_settings(config: Settings) -> PolarAsync | None:
    """None with billing off: then nothing here can reach Polar."""
    if not config.billing_enabled or not config.polar_access_token:
        return None
    return PolarAsync(config.polar_access_token, environment="sandbox", timeout=15.0, event_queue=None)


def renews(row: Subscription | None) -> bool:
    """Whether it goes on charging if nobody does anything."""
    return row is not None and row.status in CHARGING and not row.cancel_at_period_end


def _polar(request: Request) -> PolarAsync:
    client = getattr(request.app.state, "polar", None)
    if client is None:
        raise HTTPException(409, {"code": "billing_off", "message": "billing is off in this Empireo"})
    return client


Polar = Annotated[PolarAsync, Depends(_polar)]


def _unavailable(exc: PolarError) -> HTTPException:
    # the class alone: a message may quote what was sent
    log.warning("polar call failed: %s", type(exc).__name__)
    return HTTPException(502, {"code": "billing_unavailable", "message": "Polar did not do it"})


async def _ask(call: Awaitable[T]) -> T:
    try:
        return await call
    except PolarError as exc:
        raise _unavailable(exc) from exc


async def _or_none(call: Awaitable[T]) -> T | None:
    """None when Polar does not have it."""
    try:
        return await call
    except PolarClientError as exc:
        if exc.status_code == 404:
            return None
        raise _unavailable(exc) from exc
    except PolarError as exc:
        raise _unavailable(exc) from exc


def _write(row: Subscription, now: PolarSubscription | CustomerStateSubscription) -> None:
    row.polar_id = now.id
    row.status = now.status
    row.cancel_at_period_end = now.cancel_at_period_end
    row.metered = settings.polar_storage_meter in [meter.meter_id for meter in now.meters]
    row.period_end = datetime.fromisoformat(now.ends_at or now.current_period_end)


async def _entitle(session: AsyncSession, row: Subscription) -> None:
    """The plan follows the subscription. One given by hand is left as it is."""
    given = await session.get(Entitlement, row.user_id)
    if given is not None and given.source != "polar":
        return
    if row.status not in LIVE or row.plan == NO_PLAN:
        if given is not None:
            await session.delete(given)
    elif given is None:
        session.add(Entitlement(user_id=row.user_id, plan=row.plan, source="polar", capabilities={}))
    elif given.plan != row.plan:
        # the limits belong to the plan (#75), so another plan's do not stay
        given.plan, given.capabilities = row.plan, {}


async def _known(session: AsyncSession, user_id: UUID) -> tuple[str | None, datetime | None]:
    """Which subscription is known, and as of when. Nothing is held afterwards, while Polar answers."""
    row = await session.get(Subscription, user_id, populate_existing=True)
    await session.commit()
    return (row.polar_id, row.event_at) if row is not None else (None, None)


async def sync(session: AsyncSession, polar: PolarAsync, user_id: UUID) -> list[CustomerStateSubscription]:
    """Ask Polar about an account now, and bring it to that. What is active there."""
    seen = await _known(session, user_id)
    state = await _or_none(polar.customers.get_state_external(str(user_id)))
    active = state.active_subscriptions if state is not None else []
    await apply(session, polar, user_id, active, seen)
    return active


async def apply(
    session: AsyncSession,
    polar: PolarAsync,
    user_id: UUID,
    active: list[CustomerStateSubscription],
    seen: tuple[str | None, datetime | None],
    at: datetime | None = None,
    event_id: str | None = None,
) -> bool:
    """Bring an account to what Polar says of it, and commit. `seen` is what was known before asking (_known). `at` is
    when Polar said it, for events, which can arrive out of order. False when it was left out: an event already applied,
    something newer known, or no such account."""
    sold = (settings.polar_products, settings.polar_yearly_products)
    plans = settings.polar_retired_products | {product: plan for products in sold for plan, product in products.items()}
    if any(s.product_id not in plans for s in active):
        log.error(
            "a subscription to a product that is not in EMPIREO_POLAR_(YEARLY_|RETIRED_)PRODUCTS: it gives no plan"
        )
    if len(active) > 1:
        log.error("an account has more than one active subscription at Polar: one is shown at a time")
    polar_id, ended = seen[0], None
    if not active and polar_id is not None:
        # the state lists only the active ones: ask what became of this one, which may be a payment that failed
        ended = await _or_none(polar.subscriptions.get(polar_id))
    if await session.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        await session.rollback()
        if active:
            log.error("Polar reports a subscription of an account that does not exist here")
        return False
    if event_id is not None:
        first = insert(BillingEvent).values(id=event_id).on_conflict_do_nothing().returning(BillingEvent.id)
        if await session.scalar(first) is None:
            await session.rollback()
            return False
    row = await session.get(Subscription, user_id, populate_existing=True)
    now_id, now_at = (row.polar_id, row.event_at) if row is not None else (None, None)
    if at is None:
        # asked, not told: what was applied while Polar answered is newer
        stale = (now_id, now_at) != seen
    else:
        stale = now_at is not None and at < now_at
        if not stale and not active and now_id != polar_id:
            # what became of another one was asked: Polar tries the event again
            await session.rollback()
            raise HTTPException(503, {"code": "billing_busy", "message": "the subscription changed meanwhile"})
    if stale or (row is None and not active):
        await session.commit()
        return False
    if active:
        # one that renews first, so it can be cancelled; then the one already shown; then the newest
        now = max(
            active, key=lambda s: (not s.cancel_at_period_end, s.id == now_id, datetime.fromisoformat(s.created_at))
        )
        if row is None:
            row = Subscription(user_id=user_id)
            session.add(row)
        _write(row, now)
        # an unknown product is kept all the same, so that it can be cancelled; one taken off the offer keeps its plan
        row.plan = plans.get(now.product_id) or (row.plan if now.id == now_id else NO_PLAN)
    elif ended is not None:
        _write(row, ended)
    else:
        row.status = "canceled"
    if at is not None:
        row.event_at = at
    await _entitle(session, row)
    await session.commit()
    return True


class SubscriptionOut(BaseModel):
    plan: str
    status: str
    # it can be cancelled, or resumed, here
    charging: bool
    cancel_at_period_end: bool
    period_end: datetime | None
    over: bool
    # storage over the plan is charged with it
    metered: bool

    @classmethod
    def of(cls, row: Subscription | None) -> SubscriptionOut | None:
        if row is None:
            return None
        return cls(
            plan=row.plan,
            status=row.status,
            charging=row.status in CHARGING,
            cancel_at_period_end=row.cancel_at_period_end,
            period_end=row.period_end,
            over=row.status in OVER,
            metered=row.metered,
        )


class GoOut(BaseModel):
    url: str


class PortalIn(BaseModel):
    locale: Literal["en", "es"] = "en"


class CheckoutIn(PortalIn):
    plan: str
    every: Literal["month", "year"] = "month"


def _back(locale: str) -> str:
    """The billing page, where Polar sends the reader back."""
    return f"{settings.public_api_url.rstrip('/').removesuffix('/api')}/{locale}/settings/billing"


async def _customer(polar: PolarAsync, user_id: UUID, email: str) -> None:
    """The account's customer at Polar, before any checkout. Without one, Polar looks for the address typed there and
    puts the payment on whoever has it, which may be another account."""
    if await _or_none(polar.customers.get_external(str(user_id))) is not None:
        return
    try:
        await polar.customers.create(external_id=str(user_id), email=email)
    except PolarClientError as exc:
        # two at once: the other one made it
        if await _or_none(polar.customers.get_external(str(user_id))) is not None:
            return
        if exc.status_code == 422:
            raise HTTPException(409, {"code": "email_in_use", "message": "Polar has that address already"}) from exc
        raise _unavailable(exc) from exc
    except PolarError as exc:
        raise _unavailable(exc) from exc


async def end_customer(polar: PolarAsync, user_id: UUID) -> None:
    """Delete an account's customer: Polar ends its subscriptions at once, and a checkout left open can no longer be
    paid. One that is not there is as good."""
    try:
        await polar.customers.delete_external(str(user_id), anonymize=True)
    except PolarClientError as exc:
        if exc.status_code != 404:
            raise


@router.post("/checkout", response_model=GoOut)
async def checkout(body: CheckoutIn, user: CurrentUser, session: DbSession, polar: Polar) -> GoOut:
    products = settings.polar_yearly_products if body.every == "year" else settings.polar_products
    product = products.get(body.plan)
    if product is None:
        raise HTTPException(422, {"code": "unknown_plan", "message": "that plan is not on offer"})
    user_id, email = user.id, user.email
    given = await session.get(Entitlement, user_id)
    if given is not None and given.source != "polar":
        raise HTTPException(409, {"code": "plan_given", "message": "this account's plan is not paid for"})
    if not email:
        raise HTTPException(409, {"code": "email_needed", "message": "the account has no email address"})
    # Polar first: a payment made a moment ago may not have reached the row
    active = await sync(session, polar, user_id)
    row = await session.get(Subscription, user_id, populate_existing=True)
    if active or (row is not None and row.status not in OVER):
        raise HTTPException(409, {"code": "already_subscribed", "message": "there is a subscription already"})
    await _customer(polar, user_id, email)
    back = _back(body.locale)
    made = await _ask(
        polar.checkouts.create(
            products=[product],
            external_customer_id=str(user_id),
            success_url=f"{back}?paid=1",
            return_url=back,
            locale=body.locale,
        )
    )
    return GoOut(url=made.url)


@router.post("/portal", response_model=GoOut)
async def portal(body: PortalIn, user: CurrentUser, session: DbSession, polar: Polar) -> GoOut:
    if await session.get(Subscription, user.id) is None:
        raise HTTPException(409, {"code": "not_subscribed", "message": "there is no subscription"})
    opened = await _ask(
        polar.customer_sessions.create(external_customer_id=str(user.id), return_url=_back(body.locale))
    )
    return GoOut(url=opened.customer_portal_url)


async def _set_cancel(session: AsyncSession, polar: PolarAsync, user: User, cancel: bool) -> SubscriptionOut | None:
    user_id = user.id
    row = await session.get(Subscription, user_id)
    if row is None or row.status not in CHARGING:
        raise HTTPException(409, {"code": "not_subscribed", "message": "there is no active subscription"})
    polar_id = row.polar_id
    # nothing is held while Polar answers
    await session.commit()
    try:
        now = await polar.subscriptions.update(polar_id, cancel_at_period_end=cancel)
    except (PolarClientError, PolarDeserializationError) as exc:
        # refused, in a way the SDK knows or not. It may be so already: from the portal, or a try whose answer was lost
        found = await _or_none(polar.subscriptions.get(polar_id))
        if found is None:
            raise _unavailable(exc) from exc
        now = found
    except PolarError as exc:
        raise _unavailable(exc) from exc
    await session.scalar(select(User.id).where(User.id == user_id).with_for_update())
    row = await session.get(Subscription, user_id, populate_existing=True)
    if row is not None and row.polar_id == now.id:
        changed = datetime.fromisoformat(now.modified_at or now.created_at)
        if row.event_at is None or changed >= row.event_at:
            _write(row, now)
            row.event_at = changed
            await _entitle(session, row)
    out = SubscriptionOut.of(row)
    await session.commit()
    if not cancel and now.status not in CHARGING:
        raise HTTPException(409, {"code": "not_subscribed", "message": "the subscription is over"})
    if now.status in CHARGING and now.cancel_at_period_end != cancel:
        raise HTTPException(502, {"code": "billing_unavailable", "message": "Polar refused"})
    return out


@router.post("/cancel", response_model=SubscriptionOut | None)
async def cancel(user: CurrentUser, session: DbSession, polar: Polar) -> SubscriptionOut | None:
    """Stop renewing. What is paid stays until the period ends."""
    return await _set_cancel(session, polar, user, True)


@router.post("/resume", response_model=SubscriptionOut | None)
async def resume(user: CurrentUser, session: DbSession, polar: Polar) -> SubscriptionOut | None:
    return await _set_cancel(session, polar, user, False)


@router.post("/refresh", response_model=SubscriptionOut | None)
async def refresh(user: CurrentUser, session: DbSession, polar: Polar) -> SubscriptionOut | None:
    """Ask Polar now: whoever comes back from paying does not wait for the webhook."""
    user_id = user.id
    await sync(session, polar, user_id)
    return SubscriptionOut.of(await session.get(Subscription, user_id, populate_existing=True))


@hook.post("/hooks/polar", status_code=202)
async def polar_webhook(
    request: Request, polar: Polar, session: Annotated[AsyncSession, Depends(get_session)]
) -> dict[str, bool]:
    """`customer.state_changed`, once per id. The rest is acknowledged and left out."""
    body, headers = await request.body(), dict(request.headers)
    try:
        event = validate_event(body, headers, settings.polar_webhook_secret or "")
    except PolarWebhookVerificationError as exc:
        raise HTTPException(403, {"code": "bad_signature", "message": "the signature does not match"}) from exc
    except PolarWebhookUnknownTypeError:
        return {"applied": False}
    except PolarWebhookError as exc:
        raise HTTPException(400, {"code": "bad_payload", "message": "the payload cannot be read"}) from exc
    if event.type != "customer.state_changed":
        return {"applied": False}
    try:
        user_id = UUID(event.data.external_id or "")
    except ValueError:
        return {"applied": False}
    # a failure to ask leaves the id unwritten, so Polar's next attempt is applied
    at, event_id = datetime.fromisoformat(event.timestamp), headers["webhook-id"][:128]
    seen = await _known(session, user_id)
    return {"applied": await apply(session, polar, user_id, event.data.active_subscriptions, seen, at, event_id)}


@asynccontextmanager
async def polar_client(config: Settings) -> AsyncIterator[PolarAsync | None]:
    client = polar_from_settings(config)
    if client is None:
        yield None
        return
    async with client:
        yield client
