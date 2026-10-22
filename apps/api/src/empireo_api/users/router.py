"""/me: who the session is, and the one thing empireo asks before anything else: the handle."""

from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import User
from empireo_api.users.handles import validate_handle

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
    if taken:
        raise HTTPException(409, {"code": "handle_taken", "message": "that handle is taken"})
    user.handle = handle
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(409, {"code": "handle_taken", "message": "that handle is taken"}) from exc
    await session.refresh(user)
    return MeOut.of(user)
