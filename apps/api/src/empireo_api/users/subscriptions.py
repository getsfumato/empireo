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
from polar.base import PolarClientError, PolarError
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

# a subscription that gives its plan, and one that is over; in between (a failed payment, a pause) it may still charge
LIVE = frozenset({"active", "trialing"})
OVER = frozenset({"canceled", "incomplete_expired", "trial_ended"})
T = TypeVar("T")


def polar_from_settings(config: Settings) -> PolarAsync | None:
    """None with billing off: then nothing here can reach Polar."""
    if not config.billing_enabled or not config.polar_access_token:
        return None
    return PolarAsync(config.polar_access_token, environment="sandbox", timeout=15.0, event_queue=None)


def renews(row: Subscription | None) -> bool:
    """Whether it goes on charging if nobody does anything."""
    return row is not None and row.status not in OVER and not row.cancel_at_period_end


def _polar(request: Request) -> PolarAsync:
    client = getattr(request.app.state, "polar", None)
    if client is None:
        raise HTTPException(409, {"code": "billing_off", "message": "billing is off in this Empireo"})
    return client


Polar = Annotated[PolarAsync, Depends(_polar)]


async def _ask(call: Awaitable[T]) -> T:
    try:
        return await call
    except PolarError as exc:
        # the class alone: a message may quote what was sent
        log.warning("polar call failed: %s", type(exc).__name__)
        raise HTTPException(502, {"code": "billing_unavailable", "message": "Polar did not do it"}) from exc


def _write(row: Subscription, now: PolarSubscription | CustomerStateSubscription) -> None:
    row.polar_id = now.id
    row.status = now.status
    row.cancel_at_period_end = now.cancel_at_period_end
    row.period_end = datetime.fromisoformat(now.ends_at or now.current_period_end)


async def _entitle(session: AsyncSession, row: Subscription) -> None:
    """The plan follows the subscription. One given by hand is left as it is."""
    given = await session.get(Entitlement, row.user_id)
    if given is not None and given.source != "polar":
        return
    if row.status not in LIVE:
        if given is not None:
            await session.delete(given)
    elif given is None:
        session.add(Entitlement(user_id=row.user_id, plan=row.plan, source="polar", capabilities={}))
    elif given.plan != row.plan:
        # the limits belong to the plan (#75), so another plan's do not stay
        given.plan, given.capabilities = row.plan, {}


async def apply(
    session: AsyncSession,
    polar: PolarAsync,
    user_id: UUID,
    active: list[CustomerStateSubscription],
    at: datetime | None = None,
) -> None:
    """Bring an account to what Polar says of it. `at` is when Polar said it, for events, which can arrive out of order.
    The caller commits."""
    if await session.scalar(select(User.id).where(User.id == user_id).with_for_update()) is None:
        return
    row = await session.get(Subscription, user_id)
    if row is not None and at is not None and row.event_at is not None and at < row.event_at:
        return
    plans = {product: plan for plan, product in settings.polar_products.items()}
    known = [s for s in active if s.product_id in plans]
    if len(known) < len(active):
        log.warning("a subscription to a product that is not in EMPIREO_POLAR_PRODUCTS was left out")
    if known:
        # the one already known, or else the newest
        now = next((s for s in known if row is not None and s.id == row.polar_id), None) or max(
            known, key=lambda s: datetime.fromisoformat(s.created_at)
        )
        if row is None:
            row = Subscription(user_id=user_id)
            session.add(row)
        _write(row, now)
        row.plan = plans[now.product_id]
    elif row is not None:
        # the state lists only the active ones: ask what became of this one, which may be a payment that failed
        _write(row, await polar.subscriptions.get(row.polar_id))
    else:
        return
    if at is not None:
        row.event_at = at
    await _entitle(session, row)


class SubscriptionOut(BaseModel):
    plan: str
    status: str
    cancel_at_period_end: bool
    period_end: datetime | None
    over: bool

    @classmethod
    def of(cls, row: Subscription | None) -> SubscriptionOut | None:
        if row is None:
            return None
        return cls(
            plan=row.plan,
            status=row.status,
            cancel_at_period_end=row.cancel_at_period_end,
            period_end=row.period_end,
            over=row.status in OVER,
        )


class GoOut(BaseModel):
    url: str


class PortalIn(BaseModel):
    locale: Literal["en", "es"] = "en"


class CheckoutIn(PortalIn):
    plan: str


def _back(locale: str) -> str:
    """The billing page, where Polar sends the reader back."""
    return f"{settings.public_api_url.rstrip('/').removesuffix('/api')}/{locale}/settings/billing"


@router.post("/checkout", response_model=GoOut)
async def checkout(body: CheckoutIn, user: CurrentUser, session: DbSession, polar: Polar) -> GoOut:
    product = settings.polar_products.get(body.plan)
    if product is None:
        raise HTTPException(422, {"code": "unknown_plan", "message": "that plan is not on offer"})
    row = await session.get(Subscription, user.id)
    if row is not None and row.status not in OVER:
        raise HTTPException(409, {"code": "already_subscribed", "message": "there is a subscription already"})
    back = _back(body.locale)
    made = await _ask(
        polar.checkouts.create(
            products=[product],
            external_customer_id=str(user.id),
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
    row = await session.get(Subscription, user.id)
    if row is None or row.status not in LIVE:
        raise HTTPException(409, {"code": "not_subscribed", "message": "there is no active subscription"})
    polar_id = row.polar_id
    # nothing is held while Polar answers
    await session.commit()
    now = await _ask(polar.subscriptions.update(polar_id, cancel_at_period_end=cancel))
    await session.scalar(select(User.id).where(User.id == user.id).with_for_update())
    row = await session.get(Subscription, user.id, populate_existing=True)
    if row is not None and row.polar_id == now.id:
        _write(row, now)
        await _entitle(session, row)
    await session.commit()
    return SubscriptionOut.of(row)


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
    await session.commit()
    try:
        state = await polar.customers.get_state_external(str(user_id))
    except PolarClientError as exc:
        # nobody by that name at Polar: it was never a customer
        if exc.status_code == 404:
            return None
        raise HTTPException(502, {"code": "billing_unavailable", "message": "Polar did not answer"}) from exc
    except PolarError as exc:
        raise HTTPException(502, {"code": "billing_unavailable", "message": "Polar did not answer"}) from exc
    await _ask(apply(session, polar, user_id, state.active_subscriptions))
    await session.commit()
    return SubscriptionOut.of(await session.get(Subscription, user_id))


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
    seen = (
        insert(BillingEvent).values(id=headers["webhook-id"][:128]).on_conflict_do_nothing().returning(BillingEvent.id)
    )
    if await session.scalar(seen) is None:
        return {"applied": False}
    # a failure to ask leaves the id unwritten, so Polar's next attempt is applied
    await _ask(apply(session, polar, user_id, event.data.active_subscriptions, datetime.fromisoformat(event.timestamp)))
    await session.commit()
    return {"applied": True}


@asynccontextmanager
async def polar_client(config: Settings) -> AsyncIterator[PolarAsync | None]:
    client = polar_from_settings(config)
    if client is None:
        yield None
        return
    async with client:
        yield client
