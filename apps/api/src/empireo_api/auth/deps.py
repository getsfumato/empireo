"""Request dependencies: the verified claims, and the user row they name."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.clerk import AuthError, Claims, ClerkProfile, ClerkUsers, ClerkVerifier
from empireo_api.auth.mcp import PREFIX, verify_read
from empireo_api.db import ClosedAccount, User, get_session

SESSION_COOKIE = "__session"


def bearer_or_cookie(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip() or None
    return request.cookies.get(SESSION_COOKIE)


async def get_claims(request: Request) -> Claims:
    presented = bearer_or_cookie(request)
    if presented and presented.startswith(PREFIX):
        return verify_read(request, presented)
    verifier: ClerkVerifier | None = getattr(request.app.state, "clerk_verifier", None)
    if verifier is None:
        raise HTTPException(503, {"code": "auth_unconfigured", "message": "Clerk is not configured on this API"})
    token = bearer_or_cookie(request)
    if not token:
        raise HTTPException(401, {"code": "unauthenticated", "message": "no session"})
    try:
        return await verifier.verify(token)
    except AuthError as exc:
        raise HTTPException(401, {"code": exc.code, "message": str(exc)}) from exc


def apply_profile(user: User, profile: ClerkProfile) -> None:
    user.email = profile.email
    user.display_name = profile.display_name
    user.avatar_url = profile.avatar_url
    user.github_login = profile.github_login


async def current_user(
    request: Request,
    claims: Annotated[Claims, Depends(get_claims)],
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    user = (await session.execute(select(User).where(User.clerk_user_id == claims.sub))).scalar_one_or_none()
    if user is not None:
        return user
    if (bearer_or_cookie(request) or "").startswith(PREFIX):
        raise HTTPException(403, "Empireo account required")
    # a session token outlives a closed account by up to a minute: it must not bring the account back
    if await session.get(ClosedAccount, claims.sub) is not None:
        raise HTTPException(401, {"code": "unauthenticated", "message": "no such user"})
    # First sight of this user: the webhook may not have arrived yet. Create the row from the Backend API when
    # a secret key is configured; otherwise from the token alone (onboarding completes the rest).
    user = User(clerk_user_id=claims.sub)
    clerk_users: ClerkUsers | None = getattr(request.app.state, "clerk_users", None)
    if clerk_users is not None:
        profile = await clerk_users.get(claims.sub)
        if profile is None:
            raise HTTPException(401, {"code": "unauthenticated", "message": "no such user"})
        apply_profile(user, profile)
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        # a page asks several things at once: another request, or the webhook, made the row first
        await session.rollback()
        return (await session.execute(select(User).where(User.clerk_user_id == claims.sub))).scalar_one()
    await session.refresh(user)
    return user


CurrentUser = Annotated[User, Depends(current_user)]
DbSession = Annotated[AsyncSession, Depends(get_session)]


async def optional_user(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User | None:
    """The user when a session is present and valid; None for an anonymous visitor. A bad token is still a 401:
    a visitor who presents credentials should learn that they were refused."""
    if bearer_or_cookie(request) is None:
        return None
    claims = await get_claims(request)
    return await current_user(request, claims, session)


OptionalUser = Annotated[User | None, Depends(optional_user)]


async def api_user(request: Request, session: DbSession) -> User:
    from empireo_api.tokens.service import MARKER, verify_api

    header = request.headers.get("authorization", "")
    if header[:7].lower() == "bearer " and header[7:].startswith(MARKER):
        pair = await verify_api(session, header[7:])
        if pair is None:
            raise HTTPException(401, "invalid API token")
        return pair[0]
    return await current_user(request, await get_claims(request), session)


async def optional_api_user(request: Request, session: DbSession) -> User | None:
    return await api_user(request, session) if bearer_or_cookie(request) else None


ApiUser = Annotated[User, Depends(api_user)]
OptionalApiUser = Annotated[User | None, Depends(optional_api_user)]
