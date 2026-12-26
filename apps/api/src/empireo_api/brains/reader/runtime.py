"""Runtime routes use platform references and opaque, account-scoped source IDs."""

import hashlib
import json
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.router import ExplainResult, SearchIn, SearchResult, explain, search
from empireo_api.db import Brain, BrainHead, Project
from empireo_api.db.models import RuntimeJob
from empireo_api.projects.service import require_brain
from empireo_api.registry_token.access import can_write
from empireo_api.settings import settings

router = APIRouter(prefix="/runtime/v1", tags=["runtime"])


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid")
    owner: str = Field(min_length=1, max_length=100)
    project: str = Field(min_length=1, max_length=100)
    brain: str = Field(min_length=1, max_length=100)
    tag: str | None = Field(default=None, min_length=1, max_length=128)


class Search(Target, SearchIn):
    pass


class Draft(Target):
    source_id: UUID
    media_type: Literal["text/plain", "application/pdf", "text/markdown"]


@router.post("/search", response_model=SearchResult)
async def query(body: Search, request: Request, response: Response, user: CurrentUser, session: DbSession):
    return await search(request, response, body.owner, body.project, body.brain, body, user, session, body.tag)


@router.post("/explain", response_model=ExplainResult)
async def query_plan(body: Search, request: Request, response: Response, user: CurrentUser, session: DbSession):
    return await explain(request, response, body.owner, body.project, body.brain, body, user, session, body.tag)


@router.post("/ingestions", status_code=202)
async def ingest(body: Draft, request: Request, user: CurrentUser, session: DbSession):
    _, resource = await require_brain(session, body.owner, body.project, body.brain, user, write=True)
    head = next((h for h in resource.heads if h.tag == (body.tag or resource.default_tag)), None)
    if head is None:
        raise HTTPException(404, {"code": "no_head"})
    if not settings.draft_source_bucket or not settings.draft_idempotency_enabled:
        raise gateway.unavailable()
    gateway.check_endpoint(settings.pinned_draft_url)
    source = f"s3://{settings.draft_source_bucket}/drafts/{user.id.hex}/{body.source_id.hex}"
    payload = {
        "config": {"actor": {"id": f"empireo/{user.id.hex}", "kind": "human"}},
        "assisted_by": [],
        "sign_with": [],
        "items": [{"kind": "document", "uri": source, "origin": str(body.source_id), "media_type": body.media_type}],
    }
    # The source ID names an immutable staged input. A retry after a moved
    # default tag must find the original reservation before checking the pin.
    scope = [user.id.hex, resource.id.hex, body.source_id.hex, body.tag]
    submission_key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    intent = [settings.pinned_draft_url, resource.repository, payload]
    request_hash = hashlib.sha256(json.dumps(intent, sort_keys=True).encode()).hexdigest()
    await session.execute(
        insert(RuntimeJob)
        .values(
            user_id=user.id,
            brain_id=resource.id,
            tag=head.tag,
            manifest_digest=head.manifest_digest,
            submission_key=submission_key,
            request_hash=request_hash,
        )
        .on_conflict_do_nothing(index_elements=[RuntimeJob.submission_key])
    )
    job = await session.scalar(select(RuntimeJob).where(RuntimeJob.submission_key == submission_key))
    if job is None or job.request_hash != request_hash:
        raise HTTPException(409, {"code": "SUBMISSION_CONFLICT"})
    if job.tag != head.tag or job.manifest_digest != head.manifest_digest:
        raise gateway.changed()
    await session.commit()
    await session.close()
    if job.upstream_id is not None:
        return await gateway.draft_status(job)

    # Concurrent or interrupted attempts always use the same upstream key.
    # Never automatically repeat an ambiguous POST.
    try:
        data = await gateway.submit(
            settings.pinned_draft_url,
            resource,
            head,
            getattr(request.app.state, "token_signing_key", None),
            payload,
            submission_id=job.id,
        )
        try:
            upstream = UUID(str(data["job_id"]))
        except (KeyError, ValueError):
            raise gateway.invalid_response() from None
        linked = await session.scalar(
            update(RuntimeJob)
            .where(
                RuntimeJob.id == job.id,
                (RuntimeJob.upstream_id.is_(None)) | (RuntimeJob.upstream_id == upstream),
            )
            .values(upstream_id=upstream)
            .returning(RuntimeJob.id)
        )
        if linked is None:
            raise gateway.invalid_response()
        await session.commit()
    except HTTPException as exc:
        if exc.status_code in (502, 504):
            exc.detail = {**exc.detail, "job_id": str(job.id)}
        raise
    except SQLAlchemyError:
        await session.rollback()
        raise HTTPException(503, {"code": "SUBMISSION_PENDING", "job_id": str(job.id)}) from None
    return {"job_id": job.id, "status": "queued"}


@router.get("/ingestions/{job_id}")
async def status(job_id: UUID, user: CurrentUser, session: DbSession):
    job = await session.scalar(select(RuntimeJob).where(RuntimeJob.id == job_id, RuntimeJob.user_id == user.id))
    if job is None:
        raise HTTPException(404, {"code": "not_found"})
    brain = await session.scalar(
        select(Brain).where(Brain.id == job.brain_id).options(selectinload(Brain.project).selectinload(Project.members))
    )
    if brain is None or not can_write(brain.project, user):
        raise HTTPException(404, {"code": "not_found"})
    if not await session.scalar(
        select(BrainHead.brain_id).where(
            BrainHead.brain_id == job.brain_id,
            BrainHead.tag == job.tag,
            BrainHead.manifest_digest == job.manifest_digest,
        )
    ):
        raise gateway.changed()
    await session.close()
    if job.upstream_id is None:
        return {"job_id": job.id, "status": "pending"}
    return await gateway.draft_status(job)
