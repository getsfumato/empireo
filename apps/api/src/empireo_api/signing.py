"""Private, immutable review plans. Creating or rejecting a request never signs."""

import asyncio
import hashlib
import json
import secrets
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal
from uuid import UUID

from boltzmann.authenticity import sshsig
from boltzmann.authenticity.record import SignatureRecord
from boltzmann.constants import SNAPSHOT_NAMESPACE
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import defer, selectinload

from empireo_api import promotion
from empireo_api.auth.deps import CurrentUser, DbSession, current_user, get_claims
from empireo_api.brains import byo, retention
from empireo_api.brains.clients import RegistryRefused, access_for, hosted_access
from empireo_api.brains.indexer import IndexLockBusy, index_brain
from empireo_api.brains.reader import gateway
from empireo_api.brains.reader.cache import ensure_install
from empireo_api.db import Brain, BrainHead, Project, ProjectMember, SshKey, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import PublicationFence, RuntimeJob, SigningRequest
from empireo_api.limits import storage_full
from empireo_api.locks import JobLock
from empireo_api.proposals.planner import _isolated_plan
from empireo_api.registry_token.access import WRITE_ROLES, can_write
from empireo_api.tokens.service import MARKER, verify_api
from empireo_api.usage import record as measure

router = APIRouter(prefix="/signing-requests", tags=["signing"])


class CreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    job_id: UUID
    confirmation: Literal["passkey", "ssh"] = "passkey"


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


def owned(user, *, require_request=False):
    return (
        select(RuntimeJob, Brain, BrainHead.manifest_digest, SigningRequest)
        .join(Brain, RuntimeJob.brain_id == Brain.id)
        .outerjoin(BrainHead, (BrainHead.brain_id == Brain.id) & (BrainHead.tag == RuntimeJob.tag))
        .join(SigningRequest, SigningRequest.job_id == RuntimeJob.id, isouter=not require_request)
        .where(RuntimeJob.user_id == user.id, Brain.draft_repository.is_not(None))
        .options(
            selectinload(Brain.project).selectinload(Project.members),
            selectinload(Brain.project).selectinload(Project.owner),
        )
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
        "status": "stale" if item.status == "stale" else state,
        "expires_at": item.expires_at,
        "confirmation": item.confirmation,
        "approved_at": item.approved_at,
        "failure_code": item.failure_code,
    }


def cli_describe(row):
    """The released CLI binds the repository it pulled. For BYO that is the Empireo mirror, not the write target."""
    data = describe(row)
    brain = row[1]
    if brain.provider == "external":
        data["repository"] = byo.review_repository(brain.project, brain)
        data["published_repository"] = row[3].repository
    return data


async def one(session, user, condition):
    statement = owned(user).where(condition)
    row = (await session.execute(statement)).one_or_none()
    if row is None or not can_write(row[1].project, user):
        raise missing()
    return row


async def mirror_external_head(session, brain, tag, digest, key):
    """Copy the pinned external head onto Empireo's registry. Workers and the CLI pull only from that mirror."""
    await session.execute(select(Brain.id).where(Brain.id == brain.id).with_for_update())
    brain = (
        await session.execute(
            select(Brain).where(Brain.id == brain.id).options(selectinload(Brain.project).selectinload(Project.owner))
        )
    ).scalar_one()
    repository = byo.review_repository(brain.project, brain)
    await retention.schedule_mirror(session, brain, repository)
    await session.commit()
    brain = (
        await session.execute(
            select(Brain).where(Brain.id == brain.id).options(selectinload(Brain.project).selectinload(Project.owner))
        )
    ).scalar_one()
    source = await access_for(session, brain, key)
    target = hosted_access(repository, key, ("pull", "push"), timeout=20)
    with promotion.workspace() as root:
        await asyncio.to_thread(promotion.mirror_review_base, Path(root) / "base", source, target, tag, digest)


async def _mirror_review_base(session, brain, tag, digest, key):
    await mirror_external_head(session, brain, tag, digest, key)


async def _promotion_accesses(session, brain, key, *, write=False):
    draft = hosted_access(brain.draft_repository, key, timeout=20)
    if brain.provider != "external":
        actions = ("pull", "push") if write else ("pull",)
        return hosted_access(brain.repository, key, actions, timeout=20), draft
    base = await access_for(session, brain, key)
    if not write:
        return base, draft
    from empireo_api.registries.service import probe_brain

    await probe_brain(session, brain)
    if not brain.external_can_push:
        raise byo.write_not_granted()
    target = await access_for(session, brain, key)
    return target, draft


@router.post("")
async def create(body: CreateRequest, request: Request, user: CurrentUser, session: DbSession):
    condition = RuntimeJob.id == body.job_id
    row = await one(session, user, condition)
    job, brain, current, existing = row
    if existing:
        return describe(row)
    await retention.require_available(session, job.id)
    await byo.require_write(session, brain.project, brain)
    if body.confirmation == "ssh":
        promotion.allowed(brain, body.confirmation)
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
        if brain.provider == "external":
            await _mirror_review_base(session, brain, job.tag, base, key)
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
            from empireo_api.locks import hold_lease

            async with hold_lease(base):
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
        await retention.require_available(session, job.id, lock=True)
        await session.execute(
            insert(SigningRequest)
            .values(
                confirmation=body.confirmation,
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
    await byo.require_write(session, brain.project, brain)
    repository = byo.review_repository(brain.project, brain)
    review = cli_describe(row)
    return {
        **review,
        "repository": repository,
        "draft_repository": brain.draft_repository,
        "draft_tag": f"ingest-{job.upstream_id.hex}",
        "base_token": gateway._registry_token(key, repository, ["pull"], draft=False),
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
    return cli_describe(await one(session, user, SigningRequest.code == code))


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


class Binding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: UUID
    code: str
    repository: str
    tag: str
    base_digest: str
    draft_digest: str
    snapshot: str
    confirmation: str
    fingerprint: str = Field(max_length=64)


class Signed(BaseModel):
    model_config = ConfigDict(extra="forbid")
    ticket: UUID | None = None
    nonce: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")
    signature: SignatureRecord
    proof: str = Field(max_length=8192)


async def verified_key(session, user, fingerprint):
    stored = await session.scalar(
        select(SshKey).where(
            SshKey.user_id == user.id, SshKey.fingerprint == fingerprint, SshKey.verified_at.is_not(None)
        )
    )
    if stored is None:
        raise promotion.refused()


async def pending(session, user, code):
    condition = SigningRequest.code == code
    await session.execute(
        select(SigningRequest.id)
        .join(RuntimeJob)
        .where(condition, RuntimeJob.user_id == user.id)
        .with_for_update(of=SigningRequest)
    )
    row = await one(session, user, condition)
    if describe(row)["status"] != "pending":
        raise HTTPException(409, {"code": "not_pending"})
    await byo.require_write(session, row[1].project, row[1])
    promotion.allowed(row[1], row[3].confirmation)
    if await session.get(PublicationFence, row[3].repository) is not None:
        raise HTTPException(409, {"code": "publication_busy"})
    if byo.storage_blocked(row[1], await storage_full(session, row[1].project.owner_user_id)):
        raise HTTPException(402, {"code": "storage_limit"})
    return row


@router.post("/{code}/challenge")
async def challenge(
    code: str, body: Binding, user: Annotated[User, Depends(device)], response: Response, session: DbSession
):
    row = await pending(session, user, code)
    review = cli_describe(row)
    if any(review[field] != value for field, value in body.model_dump(exclude={"fingerprint"}).items()):
        raise gateway.changed()
    await verified_key(session, user, body.fingerprint)
    item = row[3]
    nonce = secrets.token_urlsafe(32)
    item.nonce_hash = hashlib.sha256(nonce.encode()).hexdigest()
    item.fingerprint = body.fingerprint
    item.challenge_expires = min(item.expires_at, utcnow() + timedelta(minutes=5))
    await session.commit()
    response.headers["Cache-Control"] = "private, no-store"
    return {"binding": body, "nonce": nonce}


def check_challenge(job, item, body, repository=None):
    if (
        item.challenge_expires is None
        or item.challenge_expires <= utcnow()
        or not secrets.compare_digest(item.nonce_hash or "", hashlib.sha256(body.nonce.encode()).hexdigest())
        or body.signature.key != item.fingerprint
        or str(body.signature.snapshot) != item.snapshot
        or body.signature.namespace != SNAPSHOT_NAMESPACE
    ):
        raise promotion.refused()

    binding = Binding(
        id=item.id,
        code=item.code,
        repository=repository or item.repository,
        tag=job.tag,
        base_digest=job.manifest_digest,
        draft_digest=item.draft_digest,
        snapshot=item.snapshot,
        confirmation=item.confirmation,
        fingerprint=item.fingerprint,
    )
    message = json.dumps(
        {"binding": binding.model_dump(mode="json"), "nonce": body.nonce, "record_digest": str(body.signature.digest)},
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    try:
        key = sshsig.verify(sshsig.SshSignature.parse(body.proof), message, namespace="empireo-approval-v1")
    except Exception:  # noqa: BLE001 - malformed or mismatched SSHSIG
        raise promotion.refused() from None
    if key.fingerprint != item.fingerprint:
        raise promotion.refused()


@router.post("/{code}/signatures")
async def submit_signature(
    code: str, body: Signed, request: Request, user: Annotated[User, Depends(device)], session: DbSession
):
    key = getattr(request.app.state, "token_signing_key", None)
    if key is None:
        raise gateway.unavailable()
    job, brain, _, item = await pending(session, user, code)
    check_challenge(job, item, body, cli_describe((job, brain, None, item))["repository"])
    await verified_key(session, user, item.fingerprint)
    base_access, draft_access = await _promotion_accesses(session, brain, key)
    if brain.provider == "external":
        live = await asyncio.to_thread(asyncio.run, base_access.client.resolve(base_access.repository, job.tag))
        if str(live.digest) not in {job.manifest_digest, item.draft_digest}:
            item.status = "stale"
            await session.commit()
            from empireo_api.metrics import provider_for_brain
            from empireo_api.metrics import record as note

            note("promotion", "stale", await provider_for_brain(session, brain))
            raise gateway.changed()
    await session.close()
    with promotion.workspace() as root:
        try:
            draft, manifest = await asyncio.to_thread(
                promotion.prepare,
                Path(root),
                key,
                job,
                brain,
                item,
                body.signature,
                base=base_access,
                source=draft_access,
            )
        except HTTPException:
            raise
        except Exception:  # noqa: BLE001 - never disclose OCI or SDK diagnostics
            raise promotion.refused() from None
        user = await device(request, session)
        job, brain, _, item = await pending(session, user, code)
        check_challenge(job, item, body, cli_describe((job, brain, None, item))["repository"])
        await verified_key(session, user, item.fingerprint)
        from empireo_api.passkeys import confirm_approval

        await confirm_approval(session, user, body, item)
        item.status = "publishing"
        item.signature = body.signature.model_dump(mode="json")
        item.nonce_hash = None
        try:
            await session.commit()
        except IntegrityError:
            await session.rollback()
            raise HTTPException(409, {"code": "publication_busy"}) from None
        await session.close()
        try:
            await finish(session, user, key, code, prepared=(draft, manifest))
        except Exception:  # noqa: BLE001 - durable claim, reconcile ambiguous writes in the worker
            await session.close()
    return cli_describe(await one(session, user, SigningRequest.code == code))


async def claim(session, user, condition):
    # A worker must reconcile a completed registry write even after access is revoked.
    return (
        await session.execute(owned(user, require_request=True).where(condition).with_for_update(of=SigningRequest))
    ).one()


async def finish_external(session, user, key, code, job, brain, item, signature, lock, *, prepared=None):
    """Publish a human-signed snapshot to a BYO registry after digest copy and HEAD race checks."""
    from empireo_api.brains.clients import host_of
    from empireo_api.registries.providers import for_host
    from empireo_api.registries.providers.ecr import classify_ecr_error

    condition = SigningRequest.code == code
    from empireo_api.metrics import provider_for_brain
    from empireo_api.metrics import record as note

    provider = await provider_for_brain(session, brain)
    try:
        target, draft_access = await _promotion_accesses(session, brain, key, write=True)
    except RegistryRefused:
        note("promotion", "failure", provider)
        raise gateway.unavailable() from None
    current = await asyncio.to_thread(asyncio.run, target.client.resolve(target.repository, job.tag))
    digest = str(current.digest)
    if digest == item.draft_digest:
        pass
    elif digest != job.manifest_digest:
        item = (await claim(session, user, condition))[3]
        if item.status == "publishing" and await lock.owned():
            if item.dispatched_at is not None:
                item.status = "failed"
                item.failure_code = "EXTERNAL_PROMOTION_RACED"
                await measure(
                    session,
                    brain.project.owner_user_id,
                    "draft.promotion_raced",
                    1,
                    f"promotion-raced:{item.id}",
                    {"unit": "promotions", "billable": False, "digest": item.draft_digest},
                )
                note("promotion", "raced", provider)
            else:
                item.status = "stale"
                note("promotion", "stale", provider)
            await session.commit()
        return
    elif item.expires_at <= utcnow() or not can_write(brain.project, user):
        item = (await claim(session, user, condition))[3]
        if item.status == "publishing" and await lock.owned():
            item.status = "failed"
            await session.commit()
            note("promotion", "failure", provider)
        return
    else:
        with promotion.workspace() as root:
            if prepared is None:
                prepared = await asyncio.to_thread(
                    promotion.prepare,
                    Path(root),
                    key,
                    job,
                    brain,
                    item,
                    signature,
                    base=target,
                    source=draft_access,
                )
            row = await claim(session, user, condition)
            job, brain, _, item = row
            if item.status != "publishing" or brain.repository != item.repository or item.expires_at <= utcnow():
                raise gateway.changed()
            await verified_key(session, user, item.fingerprint)
            await byo.require_write(session, brain.project, brain)
            if not can_write(brain.project, user):
                raise missing()
            if lock.lost or not await lock.owned():
                raise gateway.unavailable()
            loop = asyncio.get_running_loop()

            async def revalidate():
                offered = await asyncio.to_thread(
                    asyncio.run, draft_access.client.resolve(draft_access.repository, f"ingest-{job.upstream_id.hex}")
                )
                live = await asyncio.to_thread(asyncio.run, target.client.resolve(target.repository, job.tag))
                if str(live.digest) == item.draft_digest:
                    return
                if str(live.digest) != job.manifest_digest or str(offered.digest) != item.draft_digest:
                    raise gateway.changed()
                _, fresh, _, request = await claim(session, user, condition)
                promotion.allowed(fresh, request.confirmation)
                await verified_key(session, user, request.fingerprint)
                await byo.require_write(session, fresh.project, fresh)
                if (
                    not can_write(fresh.project, user)
                    or fresh.repository != target.repository
                    or fresh.draft_repository != draft_access.repository
                    or request.status != "publishing"
                    or lock.lost
                    or not await lock.owned()
                    or request.expires_at <= utcnow()
                ):
                    raise gateway.changed()
                session.add(
                    PublicationFence(
                        request_id=request.id,
                        repository=request.repository,
                        tag=job.tag,
                        draft_digest=request.draft_digest,
                    )
                )
                request.dispatched_at = utcnow()
                await session.commit()

            def authorize():
                asyncio.run_coroutine_threadsafe(revalidate(), loop).result()

            adapter = for_host(host_of(brain.repository))
            try:
                await asyncio.to_thread(
                    promotion.publish_external,
                    job,
                    item,
                    signature,
                    *prepared,
                    target,
                    authorize,
                    if_match=bool(getattr(adapter, "supports_if_match_tag", False)),
                )
            except HTTPException:
                raise
            except Exception as exc:  # noqa: BLE001 - map registry write failures without leaking credentials
                status = getattr(exc, "status_code", None) or getattr(getattr(exc, "response", None), "status_code", 0)
                body = getattr(getattr(exc, "response", None), "content", b"")
                classify = getattr(adapter, "classify_write", None)
                mapped = classify_ecr_error(int(status or 0), body)
                if mapped is None and classify is not None:
                    mapped = classify(int(status or 0), body)
                if mapped == "EXTERNAL_TAG_IMMUTABLE":
                    row = await claim(session, user, condition)
                    row[3].status = "failed"
                    row[3].failure_code = "EXTERNAL_TAG_IMMUTABLE"
                    fence = await session.get(PublicationFence, row[3].repository)
                    if fence is not None and fence.request_id == row[3].id:
                        await session.delete(fence)
                    await session.commit()
                    note("promotion", "failure", provider)
                    raise HTTPException(409, {"code": "EXTERNAL_TAG_IMMUTABLE"}) from None
                note("promotion", "failure", provider)
                raise gateway.unavailable() from None
        live = await asyncio.to_thread(asyncio.run, target.client.resolve(target.repository, job.tag))
        if str(live.digest) != item.draft_digest:
            row = await claim(session, user, condition)
            row[3].status = "failed"
            row[3].failure_code = "EXTERNAL_PROMOTION_RACED"
            await measure(
                session,
                brain.project.owner_user_id,
                "draft.promotion_raced",
                1,
                f"promotion-raced:{row[3].id}",
                {"unit": "promotions", "billable": False, "digest": item.draft_digest},
            )
            fence = await session.get(PublicationFence, item.repository)
            if fence is not None and fence.request_id == item.id:
                await session.delete(fence)
            await session.commit()
            note("promotion", "raced", provider)
            return
    await session.close()
    brain = (
        await session.execute(
            select(Brain).where(Brain.id == brain.id).options(selectinload(Brain.project).selectinload(Project.owner))
        )
    ).scalar_one()
    try:
        result = await index_brain(session, brain, key, [job.tag], wait=False)
    except IndexLockBusy as exc:
        raise HTTPException(409, {"code": "index_busy", "message": str(exc)}, headers={"Retry-After": "5"}) from exc
    head = result.heads.get(job.tag)
    if head is None or head.manifest_digest != item.draft_digest or head.snapshot_digest != item.snapshot:
        note("promotion", "failure", provider)
        raise gateway.changed()
    if not any(s.record_digest == str(signature.digest) and s.outcome == "valid" for s in head.signatures):
        note("promotion", "failure", provider)
        raise gateway.unavailable()
    row = await claim(session, user, condition)
    item = row[3]
    if row[2] != item.draft_digest or item.status != "publishing":
        note("promotion", "failure", provider)
        raise gateway.changed()
    fence = await session.get(PublicationFence, item.repository)
    if fence is not None and fence.request_id == item.id:
        await session.delete(fence)
    item.status = "approved"
    item.approved_at = utcnow()
    item.failure_code = None
    await measure(
        session,
        brain.project.owner_user_id,
        "draft.promotions",
        1,
        f"promotion:{item.id}",
        {"unit": "promotions", "billable": False, "record": str(signature.digest)},
    )
    await session.commit()
    note("promotion", "success", provider)


async def finish(session, user, key, code, *, prepared=None):
    lock = JobLock("publish", code)
    async with lock.hold() as acquired:
        if not acquired:
            return
        condition = SigningRequest.code == code
        job, brain, _, item = await claim(session, user, condition)
        if item.status != "publishing":
            return
        promotion.allowed(brain, item.confirmation)
        signature = SignatureRecord.model_validate(item.signature)
        if brain.provider == "external":
            await finish_external(session, user, key, code, job, brain, item, signature, lock, prepared=prepared)
            return
        access = hosted_access(item.repository, key, timeout=20)
        current = await asyncio.to_thread(asyncio.run, access.client.resolve(access.repository, job.tag))
        # A timed-out PUT can still commit. Until the exact target is visible,
        # only an operator who has fenced the registry may release this claim.
        if item.dispatched_at is None and await session.get(PublicationFence, item.repository) is not None:
            item.status = "failed"
            await session.commit()
            return
        if item.dispatched_at is not None and str(current.digest) != item.draft_digest:
            return
        if str(current.digest) != item.draft_digest and (
            str(current.digest) != job.manifest_digest
            or item.expires_at <= utcnow()
            or not can_write(brain.project, user)
        ):
            item = (await claim(session, user, condition))[3]
            if item.status == "publishing" and await lock.owned():
                item.status = "failed"
                await session.commit()
            return
        if str(current.digest) == job.manifest_digest:
            with promotion.workspace() as root:
                if prepared is None:
                    prepared = await asyncio.to_thread(promotion.prepare, Path(root), key, job, brain, item, signature)
                row = await claim(session, user, condition)
                job, brain, _, item = row
                if item.status != "publishing" or brain.repository != item.repository or item.expires_at <= utcnow():
                    raise gateway.changed()
                await verified_key(session, user, item.fingerprint)
                if await storage_full(session, brain.project.owner_user_id):
                    raise HTTPException(402, {"code": "storage_limit"})
                if not can_write(brain.project, user):
                    raise missing()
                if lock.lost or not await lock.owned():
                    raise gateway.unavailable()
                loop = asyncio.get_running_loop()

                async def revalidate(source, target):
                    # Publishing already occupies a default executor thread.
                    with ThreadPoolExecutor(max_workers=1) as checks:
                        offered = await loop.run_in_executor(
                            checks,
                            asyncio.run,
                            source.client.resolve(source.repository, f"ingest-{job.upstream_id.hex}"),
                        )
                        current = await loop.run_in_executor(
                            checks, asyncio.run, target.client.resolve(target.repository, job.tag)
                        )
                    if str(current.digest) != job.manifest_digest or str(offered.digest) != item.draft_digest:
                        raise gateway.changed()
                    _, fresh, _, request = await claim(session, user, condition)
                    promotion.enabled(request.repository, request.confirmation)
                    await verified_key(session, user, request.fingerprint)
                    if (
                        not can_write(fresh.project, user)
                        or fresh.repository != target.repository
                        or fresh.draft_repository != source.repository
                        or request.dispatched_at is not None
                        or request.status != "publishing"
                        or await storage_full(session, fresh.project.owner_user_id)
                        or lock.lost
                        or not await lock.owned()
                        or request.expires_at <= utcnow()
                    ):
                        raise gateway.changed()

                    session.add(
                        PublicationFence(
                            request_id=request.id,
                            repository=request.repository,
                            tag=job.tag,
                            draft_digest=request.draft_digest,
                        )
                    )
                    dispatch_id = request.id
                    request.dispatched_at = utcnow()
                    await session.commit()
                    if request.expires_at <= utcnow() or lock.lost:
                        # Still inside the guard, so this dispatch definitely never reached ORAS.
                        pending_row = await session.get(
                            SigningRequest, request.id, with_for_update=True, populate_existing=True
                        )
                        held = await session.get(PublicationFence, target.repository, with_for_update=True)
                        if (
                            held is not None
                            and held.request_id == dispatch_id
                            and (pending_row is None or pending_row.status == "publishing")
                        ):
                            if pending_row is not None:
                                pending_row.status = "failed"
                                pending_row.dispatched_at = None
                            await session.delete(held)
                            await session.commit()
                        raise gateway.changed()

                def authorize(source, target):
                    asyncio.run_coroutine_threadsafe(revalidate(source, target), loop).result()

                await asyncio.to_thread(promotion.publish, key, job, brain, item, signature, *prepared, authorize)
        elif str(current.digest) != item.draft_digest:
            raise gateway.changed()
        await session.close()
        brain = (
            await session.execute(
                select(Brain)
                .where(Brain.id == brain.id)
                .options(selectinload(Brain.project).selectinload(Project.owner))
            )
        ).scalar_one()
        try:
            result = await index_brain(session, brain, key, [job.tag], wait=False)
        except IndexLockBusy as exc:
            raise HTTPException(409, {"code": "index_busy", "message": str(exc)}, headers={"Retry-After": "5"}) from exc
        head = result.heads.get(job.tag)
        if head is None or head.manifest_digest != item.draft_digest or head.snapshot_digest != item.snapshot:
            raise gateway.changed()
        if not any(s.record_digest == str(signature.digest) and s.outcome == "valid" for s in head.signatures):
            raise gateway.unavailable()
        row = await claim(session, user, condition)
        item = row[3]
        if row[2] != item.draft_digest or item.status != "publishing":
            raise gateway.changed()
        fence = await session.get(PublicationFence, item.repository)
        if (
            fence is None
            or fence.request_id != item.id
            or fence.tag != job.tag
            or fence.draft_digest != item.draft_digest
        ):
            raise gateway.changed()
        await session.delete(fence)
        item.status = "approved"
        item.approved_at = utcnow()
        await measure(
            session,
            brain.project.owner_user_id,
            "draft.promotions",
            1,
            f"promotion:{item.id}",
            {"unit": "promotions", "billable": False, "record": str(signature.digest)},
        )
        await session.commit()
