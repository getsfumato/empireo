"""Notification-only pairing. No listener, signing keys or new bearer credentials."""

import asyncio
import secrets
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.db import Brain, BrainHead, PersonalAccessToken, Project, ProjectMember
from empireo_api.db.base import utcnow
from empireo_api.db.models import RuntimeJob, SigningRequest
from empireo_api.registry_token.access import WRITE_ROLES
from empireo_api.settings import settings
from empireo_api.tokens.service import MARKER, hash_token, is_live


def private(response: Response):
    response.headers["Cache-Control"] = "private, no-store"


router = APIRouter(prefix="/cli/signer", tags=["signer"], dependencies=[Depends(private)])


def require_cli(token):
    if (
        not token
        or token.client != "cli"
        or not is_live(token)
        or not {"api:write", "registry:write"} <= set(token.scopes)
    ):
        raise HTTPException(401, "device login required")
    return token


async def login(request, session, *, lock=False):
    scheme, _, plain = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not plain.startswith(MARKER) or not plain.isascii():
        raise HTTPException(401, "device login required")
    stmt = select(PersonalAccessToken).where(PersonalAccessToken.token_hash == hash_token(plain))
    return require_cli(await session.scalar(stmt.with_for_update() if lock else stmt))


@router.post("/pair")
async def begin(request: Request, session: DbSession):
    token = await login(request, session, lock=True)
    if token.paired_id:
        raise HTTPException(409, "already paired")
    code = secrets.token_hex(10).upper()
    token.pair_hash = hash_token(code)
    token.pair_until = utcnow() + timedelta(minutes=5)
    await session.commit()
    return {"code": code, "expires_at": token.pair_until}


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(pattern="^[0-9A-F]{20}$")


@router.post("/confirm")
async def confirm(body: Pair, request: Request, user: CurrentUser, session: DbSession):
    expected = settings.public_api_url.rstrip("/").removesuffix("/api")
    if request.headers.get("origin") != expected:
        raise HTTPException(403, "wrong origin")
    token = await session.scalar(
        select(PersonalAccessToken)
        .where(PersonalAccessToken.user_id == user.id, PersonalAccessToken.pair_hash == hash_token(body.code))
        .with_for_update()
    )
    if not token or not token.pair_until or token.pair_until <= utcnow():
        raise HTTPException(404, "pairing unavailable")
    require_cli(token)
    token.pair_hash = token.pair_until = None
    token.paired_id = uuid4()
    await session.commit()
    return {"paired": True}


@router.get("/status")
async def status(request: Request, session: DbSession):
    token = await login(request, session)
    pending = bool(token.pair_until and token.pair_until > utcnow())
    return {"pairing": token.paired_id, "pending": pending}


@router.delete("/pair")
async def unpair(request: Request, session: DbSession):
    token = await login(request, session, lock=True)
    token.pair_hash = token.pair_until = token.paired_id = None
    await session.commit()
    return {"paired": False}


@router.get("/poll")
async def poll(
    request: Request,
    session: DbSession,
    pairing: UUID,
    after: str = Query("", pattern="^(?:[A-F0-9]{16})?$"),
    wait: int = Query(8, ge=0, le=8),
):
    # Release the database connection while sleeping. Recheck the login, pairing
    # generation and live project rights on every read, including after unpair.
    for attempt in range(wait + 1):
        token = await login(request, session)
        if token.paired_id != pairing:
            raise HTTPException(403, "inactive pairing")
        uid = token.user_id
        codes = list(
            await session.scalars(
                select(SigningRequest.code)
                .join(RuntimeJob, SigningRequest.job_id == RuntimeJob.id)
                .join(Brain, RuntimeJob.brain_id == Brain.id)
                .join(BrainHead, (BrainHead.brain_id == Brain.id) & (BrainHead.tag == RuntimeJob.tag))
                .join(Project, Project.id == Brain.project_id)
                .where(
                    RuntimeJob.user_id == uid,
                    Brain.provider == "hosted",
                    Brain.draft_repository.is_not(None),
                    Brain.repository == SigningRequest.repository,
                    BrainHead.manifest_digest == RuntimeJob.manifest_digest,
                    SigningRequest.status == "pending",
                    SigningRequest.expires_at > utcnow(),
                    SigningRequest.code > after,
                    (Project.owner_user_id == uid)
                    | Project.members.any((ProjectMember.user_id == uid) & ProjectMember.role.in_(WRITE_ROLES)),
                )
                .order_by(SigningRequest.code)
                .limit(51)
            )
        )
        await session.close()
        if codes or after or attempt == wait:
            return {"codes": codes[:50], "more": len(codes) > 50}
        await asyncio.sleep(1)
