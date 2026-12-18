"""Runtime routes use platform references and opaque, account-scoped source IDs."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.router import SearchIn, search
from empireo_api.db import Brain, Project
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


@router.post("/search")
async def query(body: Search, request: Request, user: CurrentUser, session: DbSession):
    return await search(request, body.owner, body.project, body.brain, body, user, session, body.tag)


@router.post("/ingestions", status_code=202)
async def ingest(body: Draft, request: Request, user: CurrentUser, session: DbSession):
    _, resource = await require_brain(session, body.owner, body.project, body.brain, user, write=True)
    head = next((h for h in resource.heads if h.tag == (body.tag or resource.default_tag)), None)
    if head is None:
        raise HTTPException(404, {"code": "no_head"})
    if not settings.draft_source_bucket:
        raise gateway.unavailable()
    await session.close()
    source = f"s3://{settings.draft_source_bucket}/drafts/{user.id.hex}/{body.source_id.hex}"
    payload = {
        "config": {"actor": {"id": f"empireo/{user.id.hex}", "kind": "human"}},
        "assisted_by": [],
        "sign_with": [],
        "items": [{"kind": "document", "uri": source, "origin": str(body.source_id), "media_type": body.media_type}],
    }
    data = await gateway.submit(
        settings.pinned_draft_url, resource, head, getattr(request.app.state, "token_signing_key", None), payload
    )
    try:
        upstream = UUID(str(data["job_id"]))
    except (KeyError, ValueError):
        raise gateway.invalid_response() from None
    job = RuntimeJob(
        user_id=user.id, brain_id=resource.id, upstream_id=upstream, tag=head.tag, manifest_digest=head.manifest_digest
    )
    session.add(job)
    await session.commit()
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
    if not any(h.tag == job.tag and h.manifest_digest == job.manifest_digest for h in brain.heads):
        raise gateway.changed()
    await session.close()
    return await gateway.draft_status(job)
