"""Runtime routes use platform references and opaque, account-scoped source IDs."""

import asyncio
import hashlib
import json
from base64 import b64encode
from datetime import timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.brains import byo, retention
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.router import ExplainResult, SearchIn, SearchResult, explain, search
from empireo_api.db import Brain, BrainHead, Project, RepositoryName, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import DraftSource, RuntimeJob, UsageEvent
from empireo_api.limits import storage_full
from empireo_api.projects.service import require_brain
from empireo_api.registry_token.access import can_write
from empireo_api.settings import settings
from empireo_api.storage import put_draft, staging_endpoint_allowed
from empireo_api.usage import record

router = APIRouter(prefix="/runtime/v1", tags=["runtime"])

PDF = "application/pdf"
WORD = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIB = 1024 * 1024
UPLOAD_LIMITS = {"text/plain": MIB, "text/markdown": MIB, PDF: 25 * MIB, WORD: 25 * MIB}


def _is(media: str, data: bytes | bytearray) -> bool:
    """Whether the bytes are of the type they were declared as. The worker reads the file, in a process of its own."""
    if media == PDF:
        return b"%PDF-" in data[:1024]
    if media == WORD:
        # an archive keeps the names of its files uncompressed
        return data.startswith(b"PK\x03\x04") and b"word/" in data
    try:
        return bool(data.decode("utf-8").strip()) and 0 not in data
    except ValueError:
        return False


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
    media_type: Literal["text/plain", "text/markdown", PDF, WORD]  # type: ignore[valid-type]


@router.post("/search", response_model=SearchResult)
async def query(body: Search, request: Request, response: Response, user: CurrentUser, session: DbSession):
    return await search(request, response, body.owner, body.project, body.brain, body, user, session, body.tag)


@router.post("/explain", response_model=ExplainResult)
async def query_plan(body: Search, request: Request, response: Response, user: CurrentUser, session: DbSession):
    return await explain(request, response, body.owner, body.project, body.brain, body, user, session, body.tag)


async def _reserve_name(session: DbSession, name: str) -> None:
    taken = insert(RepositoryName).values(name=name).on_conflict_do_nothing().returning(RepositoryName.name)
    if await session.scalar(taken) is None:
        raise HTTPException(409, {"code": "repository_taken", "message": f"{name} already names another brain"})


async def _draft_repository(session: DbSession, brain: Brain, project: Project) -> str:
    """Where drafts of this brain are published. The name is given out with the first one, and like any other is given
    out once: a brain that already spells it keeps it."""
    row = select(Brain.draft_repository).where(Brain.id == brain.id).with_for_update(key_share=True)
    held = (await session.execute(row)).one_or_none()
    if held is None:
        raise HTTPException(404, {"code": "not_found"})
    if held[0] is not None:
        return held[0]
    if brain.provider == "external":
        await session.refresh(project, ["owner"])
        await _reserve_name(session, byo.hosted_staging_repository(project, brain))
    name = byo.draft_name(project, brain)
    await _reserve_name(session, name)
    # nothing of the brain itself changed
    await session.execute(
        update(Brain).where(Brain.id == brain.id).values(draft_repository=name, updated_at=Brain.updated_at)
    )
    return name


@router.post("/sources", status_code=201)
async def stage(request: Request, user: CurrentUser, session: DbSession, target: Annotated[Target, Query()]):
    return await stage_document(request, user, session, target)


async def stage_document(request, user, session, target, *, inline=None):
    project, brain = await require_brain(session, target.owner, target.project, target.brain, user, write=True)
    await byo.require_write(session, project, brain)
    if not (settings.draft_upload_endpoint and settings.draft_source_bucket and settings.draft_idempotency_enabled):
        raise gateway.unavailable()
    if not settings.draft_upload_access_key or not settings.draft_upload_secret_key:
        raise gateway.misconfigured()
    if not staging_endpoint_allowed(settings.draft_upload_endpoint):
        raise gateway.misconfigured()
    gateway.check_endpoint(settings.pinned_draft_url)
    if byo.storage_blocked(brain, await storage_full(session, project.owner_user_id)):
        raise HTTPException(402, {"code": "storage_limit"})
    owner, brain_id, actor = project.owner_user_id, brain.id, user.id
    await session.close()
    if inline is None:
        media = request.headers.get("content-type", "").partition(";")[0].strip().lower()
        if media not in UPLOAD_LIMITS:
            raise HTTPException(415, {"code": "unsupported_document"})
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > UPLOAD_LIMITS[media]:
                raise HTTPException(413, {"code": "document_too_large"})
            data.extend(chunk)
    else:
        media, data = inline
        if len(data) > UPLOAD_LIMITS[media]:
            raise HTTPException(413, {"code": "document_too_large"})
    if not _is(media, data):
        raise HTTPException(422, {"code": "invalid_document"})
    checksum = hashlib.sha256(data)
    digest = "sha256:" + checksum.hexdigest()
    if inline is None and request.headers.get("x-content-sha256") != digest:
        raise HTTPException(422, {"code": "digest_mismatch"})
    project, brain = await require_brain(session, target.owner, target.project, target.brain, user, write=True)
    if project.owner_user_id != owner or brain.id != brain_id:
        raise gateway.changed()
    await byo.require_write(session, project, brain)
    if byo.storage_blocked(brain, await storage_full(session, owner)):
        raise HTTPException(402, {"code": "storage_limit"})
    # Serialize reservations across the owner's brains, without holding locks during the PUT.
    await session.execute(select(User.id).where(User.id == owner).with_for_update(key_share=True))
    reserved = await session.scalar(
        select(func.sum(UsageEvent.quantity)).where(
            UsageEvent.user_id == owner,
            UsageEvent.name == "draft.reserved",
            UsageEvent.occurred_at >= utcnow() - timedelta(days=2),
        )
    )
    if (reserved or 0) + len(data) > settings.draft_staging_bytes:
        raise HTTPException(429, {"code": "staging_limit"})
    source_id = uuid4()
    await record(
        session, owner, "draft.reserved", len(data), f"stage:{source_id}", {"unit": "bytes", "billable": False}
    )
    await session.commit()
    await session.close()
    key = f"drafts/{actor.hex}/{source_id.hex}"
    try:
        await asyncio.to_thread(put_draft, key, bytes(data), b64encode(checksum.digest()).decode(), media)
    except OSError:
        raise gateway.unavailable() from None
    expires = utcnow() + timedelta(hours=24)
    session.add(
        DraftSource(
            id=source_id,
            user_id=actor,
            brain_id=brain_id,
            media_type=media,
            digest=digest,
            bucket=settings.draft_source_bucket,
            expires_at=expires,
        )
    )
    await record(session, owner, "draft.bytes", len(data), f"draft:{source_id}", {"unit": "bytes", "billable": False})
    await session.commit()
    return {"source_id": source_id, "digest": digest, "media_type": media, "expires_at": expires}


@router.post("/ingestions", status_code=202)
async def ingest(body: Draft, request: Request, user: CurrentUser, session: DbSession):
    return await submit_draft(body, request, user, session)


def _ocr(brain: Brain, media: str) -> dict | None:
    """The model that may read the scanned pages of this document, when the owner agreed to it."""
    if media not in {PDF, WORD} or settings.ocr_recipient is None or brain.ocr_recipient != settings.ocr_recipient:
        return None
    chosen = {
        "enabled": True,
        "provider": settings.ocr_provider,
        "model": settings.ocr_model,
        "max_pages": settings.ocr_max_pages,
    }
    return chosen | ({"base_url": settings.ocr_base_url} if settings.ocr_base_url else {})


async def submit_draft(body, request, user, session, *, agent=None, request_key=None, document_hash=None):
    project, resource = await require_brain(session, body.owner, body.project, body.brain, user, write=True)
    head = next((h for h in resource.heads if h.tag == (body.tag or resource.default_tag)), None)
    if head is None:
        raise HTTPException(404, {"code": "no_head"})
    await byo.require_write(session, project, resource)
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
    if agent is not None:
        payload["config"]["actor"] = {"id": f"empireo/mcp/{agent}", "kind": "agent"}
    # The source ID names an immutable staged input. A retry after a moved
    # default tag must find the original reservation before checking the pin.
    scope = [user.id.hex, resource.id.hex, body.source_id.hex, body.tag]
    submission_key = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    # The draft mode and its repository are left out, so reservations made before there were any still match.
    intent = [settings.pinned_draft_url, resource.repository, payload]
    if agent is not None:
        intent.extend([request_key, document_hash])
    request_hash = hashlib.sha256(json.dumps(intent, sort_keys=True).encode()).hexdigest()
    recover_until = None
    if settings.draft_upload_endpoint:
        # A committed reservation owns a short recovery window even after source metadata expires.
        prior = await session.scalar(select(RuntimeJob).where(RuntimeJob.submission_key == submission_key))
        if prior is None or prior.recover_until is None:
            staged = await session.get(DraftSource, body.source_id)
            if (
                staged is None
                or staged.user_id != user.id
                or staged.brain_id != resource.id
                or staged.media_type != body.media_type
                or staged.bucket != settings.draft_source_bucket
            ):
                raise HTTPException(404, {"code": "not_found"})
            if staged.expires_at <= utcnow():
                raise HTTPException(410, {"code": "source_expired"})
            if byo.storage_blocked(resource, await storage_full(session, project.owner_user_id)):
                raise HTTPException(402, {"code": "storage_limit"})
            recover_until = staged.expires_at + timedelta(hours=1)
    # Before the reservation, which holds the brain's row: two first drafts would each wait for the other.
    output = await _draft_repository(session, resource, project)
    # Read again under that lock: the owner may have changed their mind since.
    await session.refresh(resource, ["ocr_recipient"])
    await session.execute(
        insert(RuntimeJob)
        .values(
            user_id=user.id,
            brain_id=resource.id,
            tag=head.tag,
            mcp_actor=agent,
            mcp_request=request_key,
            mcp_source=body.source_id if agent else None,
            manifest_digest=head.manifest_digest,
            recover_until=recover_until,
            submission_key=submission_key,
            request_hash=request_hash,
            ocr=_ocr(resource, body.media_type),
        )
        .on_conflict_do_nothing()
    )
    job = await session.scalar(select(RuntimeJob).where(RuntimeJob.submission_key == submission_key))
    if job is None or job.request_hash != request_hash:
        raise HTTPException(409, {"code": "SUBMISSION_CONFLICT"})
    if job.tag != head.tag or job.manifest_digest != head.manifest_digest:
        raise gateway.changed()
    await retention.require_available(session, job.id)
    owner_id = project.owner_user_id
    full = byo.storage_blocked(resource, await storage_full(session, project.owner_user_id))
    key = getattr(request.app.state, "token_signing_key", None)
    if resource.provider == "external":
        if key is None:
            raise gateway.unavailable()
        from empireo_api.brains.clients import RegistryRefused
        from empireo_api.signing import mirror_external_head

        try:
            await mirror_external_head(session, resource, head.tag, head.manifest_digest, key)
        except RegistryRefused as exc:
            raise HTTPException(502, {"code": "EXTERNAL_AUTH_FAILED"}) from exc
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - never disclose registry or credential diagnostics
            raise HTTPException(502, {"code": "EXTERNAL_AUTH_FAILED"}) from None
    await session.commit()
    await session.close()
    if job.upstream_id is not None:
        state = await gateway.draft_status(job, output)
        if state.get("error", {}).get("code") != gateway.CREDENTIAL_EXPIRED:
            return state
    if job.recover_until is not None and job.recover_until <= utcnow():
        raise HTTPException(410, {"code": "submission_expired"})
    # the same rule as for a push of their own (registry_token/access.py)
    if full:
        raise HTTPException(402, {"code": "storage_limit", "message": "the owner's plan has no storage left"})

    if job.ocr:
        # As the first attempt sent it, whatever the owner or the operator changed since. The runtime refuses another
        # body under the same key.
        payload["config"]["ingest"] = {"ocr": job.ocr}
    # Concurrent or interrupted attempts always use the same upstream key.
    # Never automatically repeat an ambiguous POST.
    try:
        data = await gateway.submit(
            settings.pinned_draft_url,
            resource,
            head,
            key,
            {**payload, "publish": "draft"},
            output=output,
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
        await retention.schedule(session, job, output, upstream)
        await record(session, owner_id, "draft.jobs", 1, f"draft-job:{job.id}", {"unit": "jobs", "billable": False})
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
    await retention.require_available(session, job.id)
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
        if job.recover_until is not None and job.recover_until <= utcnow():
            raise HTTPException(410, {"code": "submission_expired"})
        return {"job_id": job.id, "status": "pending"}
    return await gateway.draft_status(job, brain.draft_repository)
