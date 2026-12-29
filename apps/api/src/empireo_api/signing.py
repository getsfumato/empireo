"""Private, immutable review plans. Creating or rejecting a request never signs."""

import asyncio
import secrets
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import selectinload

from empireo_api.auth.deps import CurrentUser, DbSession
from empireo_api.brains.clients import hosted_access
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.cache import ensure_install
from empireo_api.db import Brain, BrainHead, Project
from empireo_api.db.base import utcnow
from empireo_api.db.models import RuntimeJob, SigningRequest
from empireo_api.proposals.planner import _isolated_plan
from empireo_api.registry_token.access import can_write

router = APIRouter(prefix="/signing-requests", tags=["signing"])


class CreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUID


class PinnedDraft:
    """Check the actual manifest resolved inside the SDK fetch, avoiding a separate tag preflight."""

    def __init__(self, client, digest):
        self.client = client
        self.digest = digest

    def __getattr__(self, name):
        return getattr(self.client, name)

    async def resolve(self, reference, tag):
        manifest = await self.client.resolve(reference, tag)
        if str(manifest.digest) != self.digest:
            raise gateway.changed()
        return manifest


def missing():
    return HTTPException(404, {"code": "not_found"})


def owned(user):
    return (
        select(RuntimeJob, Brain, BrainHead.manifest_digest, SigningRequest)
        .join(Brain, RuntimeJob.brain_id == Brain.id)
        .outerjoin(BrainHead, (BrainHead.brain_id == Brain.id) & (BrainHead.tag == RuntimeJob.tag))
        .outerjoin(SigningRequest, SigningRequest.job_id == RuntimeJob.id)
        .where(RuntimeJob.user_id == user.id, Brain.provider == "hosted", Brain.draft_repository.is_not(None))
        .options(selectinload(Brain.project).selectinload(Project.members))
        .execution_options(populate_existing=True)
    )


def describe(row):
    job, brain, current, item = row
    state = item.status
    if state == "pending":
        if item.expires_at <= utcnow():
            state = "expired"
        elif current != job.manifest_digest or brain.repository != item.repository:
            state = "stale"
    return {
        "id": item.id,
        "code": item.code,
        "job_id": job.id,
        "repository": item.repository,
        "tag": job.tag,
        "base_digest": job.manifest_digest,
        "draft_digest": item.draft_digest,
        "snapshot": item.snapshot,
        "status": state,
        "expires_at": item.expires_at,
        "confirmation": "passkey",
    }


async def one(session, user, condition):
    statement = owned(user).where(condition)
    row = (await session.execute(statement)).one_or_none()
    if row is None or not can_write(row[1].project, user):
        raise missing()
    return row


@router.post("")
async def create(body: CreateRequest, request: Request, user: CurrentUser, session: DbSession):
    condition = RuntimeJob.id == body.job_id
    row = await one(session, user, condition)
    job, brain, current, existing = row
    if existing:
        return describe(row)
    if job.upstream_id is None or current != job.manifest_digest:
        raise HTTPException(409, {"code": "job_not_ready_or_stale"})
    key = getattr(request.app.state, "token_signing_key", None)
    if key is None:
        raise gateway.unavailable()
    repository, output, base = brain.repository, brain.draft_repository, job.manifest_digest
    await session.close()
    result = await gateway.draft_status(job, output)
    digest = result.get("draft_digest")
    if result["status"] != "completed" or not digest:
        raise HTTPException(409, {"code": "no_completed_draft"})
    install = await ensure_install(session, brain, job.tag, base, key)
    if install.state != "ready":
        raise HTTPException(503, {"code": "install_pending"}, headers={"Retry-After": "5"})
    # ensure_install can commit. Lock afterwards, then use a fresh statement snapshot
    # so a waiter sees the first planner's newly committed request.
    await session.execute(select(RuntimeJob.id).where(condition, RuntimeJob.user_id == user.id).with_for_update())
    row = await one(session, user, condition)
    if row[3]:
        return describe(row)
    if row[2] != base or row[1].repository != repository or row[1].draft_repository != output:
        raise gateway.changed()
    source = hosted_access(output, key, timeout=15)
    source = replace(source, client=PinnedDraft(source.client, digest))
    try:
        outcome = await asyncio.to_thread(_isolated_plan, Path(install.path), source, f"ingest-{job.upstream_id.hex}")
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - registry and SDK exceptions may include private data
        raise HTTPException(502, {"code": "plan_failed"}) from None
    if outcome["contained"]:
        raise HTTPException(409, {"code": "already_in_history"})
    row = await one(session, user, condition)
    if row[3]:
        return describe(row)
    if row[2] != base or row[1].repository != repository or row[1].draft_repository != output:
        raise gateway.changed()
    await session.execute(
        insert(SigningRequest)
        .values(
            code=secrets.token_hex(8).upper(),
            job_id=job.id,
            repository=repository,
            draft_digest=digest,
            snapshot=outcome["theirs"],
            summary=outcome["summary"],
            expires_at=utcnow() + timedelta(hours=24),
        )
        .on_conflict_do_nothing(index_elements=[SigningRequest.job_id])
    )
    await session.commit()
    return describe(await one(session, user, condition))


@router.get("")
async def inbox(user: CurrentUser, session: DbSession):
    rows = await session.execute(
        owned(user).where(SigningRequest.id.is_not(None)).order_by(SigningRequest.created_at.desc())
    )
    return [describe(row) for row in rows if can_write(row[1].project, user)]


@router.get("/{code}")
async def detail(code: str, user: CurrentUser, session: DbSession):
    return describe(await one(session, user, SigningRequest.code == code))


@router.get("/{code}/plan")
async def plan(code: str, user: CurrentUser, session: DbSession):
    row = await one(session, user, SigningRequest.code == code)
    return {**describe(row), "summary": row[3].summary}


@router.post("/{code}/reject")
async def reject(code: str, user: CurrentUser, session: DbSession):
    condition = SigningRequest.code == code
    # Serialize decisions on the request itself.
    await session.execute(
        select(SigningRequest.id).join(RuntimeJob).where(condition, RuntimeJob.user_id == user.id).with_for_update()
    )
    row = await one(session, user, condition)
    if describe(row)["status"] != "pending":
        raise HTTPException(409, {"code": "not_pending"})
    row[3].status = "rejected"
    result = describe(row)
    await session.commit()
    return result
