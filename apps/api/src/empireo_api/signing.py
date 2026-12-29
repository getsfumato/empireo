"""Private, immutable review plans. Creating or rejecting a request never signs."""

import asyncio
import secrets
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import defer, selectinload

from empireo_api.auth.deps import CurrentUser, DbSession, current_user, get_claims
from empireo_api.brains.clients import hosted_access
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.cache import ensure_install
from empireo_api.db import Brain, BrainHead, Project, ProjectMember, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import RuntimeJob, SigningRequest
from empireo_api.locks import JobLock
from empireo_api.proposals.planner import _isolated_plan
from empireo_api.registry_token.access import WRITE_ROLES, can_write
from empireo_api.tokens.service import MARKER, verify_api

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
    lock = JobLock("signing-plan", str(job.id))
    async with lock.hold() as acquired:
        if not acquired:
            raise HTTPException(409, {"code": "planning"}, headers={"Retry-After": "5"})
        result = await gateway.draft_status(job, output)
        digest = result.get("draft_digest")
        if result["status"] != "completed" or not digest:
            raise HTTPException(409, {"code": "no_completed_draft"})
        install = await ensure_install(session, brain, job.tag, base, key)
        if install.state != "ready":
            raise HTTPException(503, {"code": "install_pending"}, headers={"Retry-After": "5"})
        row = await one(session, user, condition)
        if row[3]:
            return describe(row)
        if row[2] != base or row[1].repository != repository or row[1].draft_repository != output:
            raise gateway.changed()
        workspace = Path(install.path)
        await session.close()
        source = hosted_access(output, key, timeout=15)
        source = replace(source, client=PinnedDraft(source.client, digest))
        try:
            outcome = await asyncio.to_thread(_isolated_plan, workspace, source, f"ingest-{job.upstream_id.hex}")
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - registry and SDK exceptions may include private data
            raise HTTPException(502, {"code": "plan_failed"}) from None
        if lock.lost or not await lock.owned():
            raise gateway.unavailable()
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


async def device(request: Request, session: DbSession) -> User:
    header = request.headers.get("authorization", "")
    if header[:7].lower() != "bearer ":
        raise HTTPException(401, "device login required")
    pair = await verify_api(session, header[7:])
    if pair is None or pair[1].client != "cli" or "registry:write" not in pair[1].scopes:
        raise HTTPException(401, "device login required")
    return pair[0]


async def reviewer(request: Request, session: DbSession) -> User:
    if request.headers.get("authorization", "")[7:].startswith(MARKER):
        return await device(request, session)
    return await current_user(request, await get_claims(request), session)


Reviewer = Annotated[User, Depends(reviewer)]


@router.post("/{code}/review-access")
async def review_access(
    code: str, user: Annotated[User, Depends(device)], request: Request, response: Response, session: DbSession
):
    """The CLI recomputes the plan from two independently authorized OCI pulls."""
    row = await one(session, user, SigningRequest.code == code)
    job, brain, _, _ = row
    review = describe(row)
    if review["status"] != "pending" or job.upstream_id is None:
        raise HTTPException(409, {"code": "not_pending"})
    key = getattr(request.app.state, "token_signing_key", None)
    if key is None:
        raise gateway.unavailable()
    response.headers["Cache-Control"] = "private, no-store"
    return {
        **review,
        "draft_repository": brain.draft_repository,
        "draft_tag": f"ingest-{job.upstream_id.hex}",
        "base_token": gateway._registry_token(key, brain.repository, ["pull"], draft=False),
        "draft_token": gateway._registry_token(key, brain.draft_repository, ["pull"], draft=False),
    }


@router.get("")
async def inbox(user: Reviewer, session: DbSession, offset: int = Query(0, ge=0, le=2147483647)):
    rows = await session.execute(
        owned(user)
        .options(defer(SigningRequest.summary))
        .join(Project, Project.id == Brain.project_id)
        .where(
            SigningRequest.id.is_not(None),
            (Project.owner_user_id == user.id)
            | Project.members.any((ProjectMember.user_id == user.id) & ProjectMember.role.in_(WRITE_ROLES)),
        )
        .order_by(SigningRequest.created_at.desc(), SigningRequest.id.desc())
        .offset(offset)
        .limit(50)
    )
    return [describe(row) for row in rows if can_write(row[1].project, user)]


@router.get("/{code}")
async def detail(code: str, user: Reviewer, session: DbSession):
    return describe(await one(session, user, SigningRequest.code == code))


@router.get("/{code}/plan")
async def plan(code: str, user: Reviewer, session: DbSession):
    row = await one(session, user, SigningRequest.code == code)
    return {**describe(row), "summary": row[3].summary}


@router.post("/{code}/reject")
async def reject(code: str, user: Reviewer, session: DbSession):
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
