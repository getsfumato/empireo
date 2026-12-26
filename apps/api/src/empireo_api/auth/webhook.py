"""Clerk -> empireo: user.created / user.updated / user.deleted, signed by Svix."""

from __future__ import annotations

import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from svix.webhooks import Webhook, WebhookVerificationError

from empireo_api.auth.clerk import ClerkProfile
from empireo_api.auth.deps import apply_profile
from empireo_api.db import User, get_session
from empireo_api.settings import settings
from empireo_api.users.service import close_account, is_closed

log = logging.getLogger("empireo.clerk")
router = APIRouter(tags=["hooks"])


@router.post("/hooks/clerk", status_code=204)
async def clerk_webhook(request: Request, session: Annotated[AsyncSession, Depends(get_session)]) -> None:
    secret = settings.clerk_webhook_secret
    if not secret:
        raise HTTPException(503, {"code": "webhook_unconfigured", "message": "no Clerk webhook secret"})
    body = await request.body()
    try:
        Webhook(secret).verify(body, dict(request.headers))
    except WebhookVerificationError as exc:
        raise HTTPException(400, {"code": "bad_signature", "message": str(exc)}) from exc
    try:
        event: dict[str, Any] = json.loads(body)
    except ValueError as exc:
        raise HTTPException(400, {"code": "bad_payload", "message": "the payload is not JSON"}) from exc
    kind = event.get("type", "")
    data = event.get("data") or {}
    clerk_user_id = data.get("id")
    if not clerk_user_id:
        return None
    user = (await session.execute(select(User).where(User.clerk_user_id == clerk_user_id))).scalar_one_or_none()
    if kind == "user.deleted":
        if user is not None:
            await close_account(session, user)
        return None
    if kind in ("user.created", "user.updated"):
        profile = ClerkProfile.from_clerk_user(data)
        if user is None and await is_closed(session, clerk_user_id):
            return None  # an old event, delivered after the account was closed
        if user is None:
            user = User(clerk_user_id=clerk_user_id)
            session.add(user)
        apply_profile(user, profile)
        await session.commit()
        return None
    log.info("ignored clerk event %s", kind)
    return None
