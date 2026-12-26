"""/me: who the session is, and the one thing empireo asks before anything else: the handle."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from empireo_api.auth.clerk import Claims, ClerkUsers
from empireo_api.auth.deps import CurrentUser, DbSession, apply_profile, get_claims
from empireo_api.db import ClosedAccount, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import Subscription
from empireo_api.users.handles import validate_handle
from empireo_api.users.service import close_account
from empireo_api.users.subscriptions import renews, sync

router = APIRouter(prefix="/me", tags=["me"])


class MeOut(BaseModel):
    id: uuid.UUID
    clerk_user_id: str
    handle: str | None
    email: str | None
    display_name: str | None
    avatar_url: str | None
    github_login: str | None
    onboarded: bool
    created_at: datetime

    @classmethod
    def of(cls, user: User) -> MeOut:
        return cls(
            id=user.id,
            clerk_user_id=user.clerk_user_id,
            handle=user.handle,
            email=user.email,
            display_name=user.display_name,
            avatar_url=user.avatar_url,
            github_login=user.github_login,
            onboarded=user.handle is not None,
            created_at=user.created_at,
        )


class OnboardingIn(BaseModel):
    handle: str = Field(min_length=1, max_length=64)


@router.get("", response_model=MeOut)
async def me(user: CurrentUser) -> MeOut:
    return MeOut.of(user)


@router.post("/onboarding", response_model=MeOut)
async def onboarding(body: OnboardingIn, user: CurrentUser, session: DbSession) -> MeOut:
    try:
        handle = validate_handle(body.handle)
    except ValueError as exc:
        raise HTTPException(422, {"code": "invalid_handle", "message": str(exc)}) from exc
    if user.handle is not None and user.handle != handle:
        raise HTTPException(409, {"code": "handle_set", "message": "the handle is set once"})
    taken = (await session.execute(select(User.id).where(User.handle == handle, User.id != user.id))).first()
    retired = await session.scalar(select(ClosedAccount.handle).where(ClosedAccount.handle == handle))
    if taken or retired:
        raise HTTPException(409, {"code": "handle_taken", "message": "that handle is taken"})
    user.handle = handle
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, {"code": "handle_taken", "message": "that handle is taken"}) from exc
    await session.refresh(user)
    return MeOut.of(user)


@router.post("/refresh", response_model=MeOut)
async def refresh(request: Request, user: CurrentUser, session: DbSession) -> MeOut:
    """Copy the name, email and photo from Clerk now. The webhook does it on its own; the settings page asks after a
    change so that the reader sees it at once, and so that a deployment without the webhook does not stay behind."""
    clerk_users: ClerkUsers | None = getattr(request.app.state, "clerk_users", None)
    if clerk_users is not None:
        try:
            profile = await clerk_users.get(user.clerk_user_id)
        except httpx.HTTPError as exc:
            raise HTTPException(502, {"code": "identity_unavailable", "message": "Clerk did not answer"}) from exc
        if profile is not None:
            apply_profile(user, profile)
            await session.commit()
            await session.refresh(user)
    return MeOut.of(user)


# closing an account takes a sign-in no older than this
FRESH_MINUTES = 10


def _just_verified(claims: Claims) -> bool:
    """Clerk's `fva` claim: minutes since each factor was last verified, -1 for never. Whoever signed in with a second
    factor confirms both."""
    ages = claims.raw.get("fva")
    if not isinstance(ages, list) or not ages or any(type(age) is not int for age in ages):
        return False
    return 0 <= ages[0] <= FRESH_MINUTES and all(age <= FRESH_MINUTES for age in ages[1:])


class CloseIn(BaseModel):
    handle: str | None = Field(default=None, max_length=64)


@router.delete("", status_code=204)
async def close(
    body: CloseIn,
    request: Request,
    claims: Annotated[Claims, Depends(get_claims)],
    user: CurrentUser,
    session: DbSession,
) -> None:
    """Close the account: the identity at Clerk first, then everything here. The row says that it is closing before
    Clerk is asked, so a closing cut short is settled by the worker (`settle_closings`), or by Clerk's webhook."""
    if body.handle != user.handle:
        raise HTTPException(422, {"code": "handle_mismatch", "message": "the handle does not match"})
    if not _just_verified(claims):
        raise HTTPException(403, {"code": "reverification_required", "message": "sign in again to close the account"})
    # nobody would be left here to cancel a subscription. Polar is asked, because a payment may not have reached us yet
    polar = getattr(request.app.state, "polar", None)
    if polar is not None:
        renewing = any(not s.cancel_at_period_end for s in await sync(session, polar, user.id))
    else:
        renewing = False
    if renewing or renews(await session.get(Subscription, user.id, populate_existing=True)):
        code = "subscription_active" if polar is not None else "subscription_held"
        raise HTTPException(409, {"code": code, "message": "cancel the subscription first"})
    clerk_users: ClerkUsers | None = getattr(request.app.state, "clerk_users", None)
    if clerk_users is None:
        raise HTTPException(503, {"code": "closing_unavailable", "message": "this Empireo cannot close accounts"})
    # an earlier closing whose end is unknown keeps its mark: only the worker, which asks Clerk, may lift it
    first = user.closing_at is None
    user.closing_at = utcnow()
    await session.commit()
    try:
        await clerk_users.delete(user.clerk_user_id)
    except httpx.HTTPError as exc:
        # a 4xx is a refusal; a failure on Clerk's side, or no answer, may come after the identity was deleted
        if first and isinstance(exc, httpx.HTTPStatusError) and exc.response.is_client_error:
            user.closing_at = None
            await session.commit()
            raise HTTPException(502, {"code": "identity_unavailable", "message": "Clerk refused"}) from exc
        raise HTTPException(502, {"code": "closing_unsettled", "message": "Clerk did not answer"}) from exc
    await close_account(session, user)
