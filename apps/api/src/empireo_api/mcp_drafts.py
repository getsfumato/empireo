"""Four narrowly delegated draft operations. No general session or registry credential."""

import hashlib
import time
from typing import Annotated, Literal
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from empireo_api import signing
from empireo_api.auth.deps import DbSession
from empireo_api.auth.mcp import PREFIX
from empireo_api.brains.reader import runtime
from empireo_api.db import User
from empireo_api.db.models import RuntimeJob, SigningRequest
from empireo_api.locks import redis_client
from empireo_api.settings import settings

router = APIRouter(prefix="/mcp/drafts", tags=["mcp"])
SCOPES = {
    "ingest_documents": "drafts:write",
    "ingestion_status": "drafts:write",
    "request_signature": "signatures:request",
    "signature_request_status": "signatures:request",
}


async def delegated(request: Request, session: DbSession):
    path = settings.mcp_draft_public_key_file
    token = request.headers.get("authorization", "")
    denied = HTTPException(401, "Invalid draft credential")
    if not path or not token.startswith("Bearer " + PREFIX):
        raise denied
    try:
        claims = jwt.decode(
            token.removeprefix("Bearer " + PREFIX),
            path.read_bytes(),
            algorithms=["EdDSA"],
            audience="empireo-api-drafts",
            issuer="empireo-mcp",
            options={
                "require": ["exp", "iat", "sub", "client_id", "scope", "target", "body", "jti"],
                "strict_aud": True,
            },
        )
        if any(not isinstance(claims[k], str) or not claims[k] for k in ("sub", "client_id", "jti")):
            raise denied
        if (
            claims["exp"] > time.time() + 30
            or claims["scope"] != SCOPES[request.scope["route"].name]
            or claims["target"] != "POST " + request.url.path
            or request.url.query
            or claims["body"] != hashlib.sha256(await request.body()).hexdigest()
        ):
            raise denied
    except (jwt.PyJWTError, ValueError, TypeError, OSError):
        raise denied from None
    user = await session.scalar(select(User).where(User.clerk_user_id == claims["sub"], User.closing_at.is_(None)))
    if user is None:
        raise HTTPException(403, "Active account required")
    if not await (await redis_client()).set("empireo:mcp:" + claims["jti"], "1", ex=60, nx=True):
        raise denied
    actor = hashlib.sha256(f"{user.id.hex}/{claims['client_id']}".encode()).hexdigest()
    return user, actor


Agent = Annotated[tuple[User, str], Depends(delegated)]


class Document(runtime.Target):
    request_id: UUID
    text: str = Field(min_length=1, max_length=262144)
    media_type: Literal["text/plain", "text/markdown"] = "text/plain"


class Job(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUID


async def owned_job(session, agent, body):
    user, actor = agent
    job = await session.scalar(
        select(RuntimeJob).where(
            RuntimeJob.id == body.job_id, RuntimeJob.user_id == user.id, RuntimeJob.mcp_actor == actor
        )
    )
    if job is None:
        raise signing.missing()
    return job


@router.post("/ingest_documents")
async def ingest_documents(body: Document, request: Request, agent: Agent, session: DbSession):
    user, actor = agent
    target = runtime.Target.model_validate(body.model_dump(exclude={"text", "media_type", "request_id"}))
    key = hashlib.sha256(f"{actor}/{body.request_id.hex}".encode()).hexdigest()
    prior = await session.scalar(
        select(RuntimeJob).where(
            RuntimeJob.mcp_request == key, RuntimeJob.mcp_actor == actor, RuntimeJob.user_id == user.id
        )
    )
    if prior is None:
        staged = await runtime.stage_document(
            request, user, session, target, inline=(body.media_type, body.text.encode())
        )
        source_id = staged["source_id"]
    else:
        source_id = prior.mcp_source
    draft = runtime.Draft(**target.model_dump(), source_id=source_id, media_type=body.media_type)
    try:
        return await runtime.submit_draft(
            draft,
            request,
            user,
            session,
            agent=actor,
            request_key=key,
            document_hash=hashlib.sha256(body.text.encode()).hexdigest(),
        )
    except HTTPException as exc:
        if exc.status_code in (502, 503, 504) and isinstance(exc.detail, dict) and exc.detail.get("job_id"):
            return {"job_id": UUID(exc.detail["job_id"]), "status": "pending", "retry_same_request": True}
        raise


@router.post("/ingestion_status")
async def ingestion_status(body: Job, agent: Agent, session: DbSession):
    await owned_job(session, agent, body)
    return await runtime.status(body.job_id, agent[0], session)


def public(review):
    return {k: review[k] for k in ("job_id", "code", "status", "expires_at", "confirmation")}


@router.post("/request_signature")
async def request_signature(body: Job, request: Request, agent: Agent, session: DbSession):
    await owned_job(session, agent, body)
    return public(await signing.create(signing.CreateRequest(job_id=body.job_id), request, agent[0], session))


@router.post("/signature_request_status")
async def signature_request_status(body: Job, agent: Agent, session: DbSession):
    await owned_job(session, agent, body)
    return public(signing.describe(await signing.one(session, agent[0], SigningRequest.job_id == body.job_id)))
