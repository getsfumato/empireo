"""Read installed snapshots and authorize optional hosted or external search."""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.background import BackgroundTask

from empireo_api.auth.deps import ApiUser as CurrentUser
from empireo_api.auth.deps import DbSession
from empireo_api.auth.deps import OptionalApiUser as OptionalUser
from empireo_api.brains.reader.cache import (
    ensure_install,
    get_install,
    hold_reader,
    matches_evidence,
    run,
    scoped_reader,
)
from empireo_api.brains.reader.media import normalize_media_type, stream_content
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, User
from empireo_api.limits import commit_runtime, prepare_query, release_runtime
from empireo_api.locks import ReaderLease
from empireo_api.projects.service import require_brain
from empireo_api.users.metering import record_query

router = APIRouter(prefix="/b/{owner}/{project}/{brain}", tags=["reader"])

MEMORY_TYPES = ("canonical", "episodic", "semantic", "procedural", "provenance")
MEDIA_TYPE_RE = re.compile(r"^[a-z]+/[a-z0-9][a-z0-9.+-]*$")


class InstallOut(BaseModel):
    state: str
    manifest_digest: str
    tag: str | None = None
    snapshot_digest: str | None = None
    fetch_bytes: int | None = None
    disk_bytes: int | None = None
    block_count: int | None = None
    integrity: bool | None = None
    roots: dict[str, str] | None = None
    verified_at: datetime | None = None
    authenticity: dict[str, Any] | None = None
    attribution: dict[str, Any] | None = None
    error: dict[str, Any] | None = None
    updated_at: datetime | None = None


def install_out(row: BrainInstall | None, head: BrainHead, brain: Brain) -> InstallOut:
    if row is None:
        return InstallOut(state="absent", manifest_digest=head.manifest_digest)
    same_origin = matches_evidence(row, brain, head)
    return InstallOut(
        state=row.state,
        manifest_digest=row.manifest_digest,
        tag=head.tag,
        snapshot_digest=row.snapshot_digest,
        fetch_bytes=row.fetch_bytes,
        disk_bytes=row.disk_bytes,
        block_count=row.block_count,
        integrity=row.integrity,
        roots=row.roots,
        verified_at=row.verified_at,
        authenticity=row.authenticity if same_origin else {"state": head.authenticity},
        attribution=row.attribution if same_origin else None,
        error=row.error if same_origin else None,
        updated_at=row.updated_at,
    )


async def locate(
    session: AsyncSession, owner: str, project: str, brain: str, user: User | None, tag: str | None
) -> tuple[Project, Brain, BrainHead, BrainInstall | None]:
    project_row, brain_row = await require_brain(session, owner, project, brain, user, single_head=True, tag=tag)
    wanted = tag or brain_row.default_tag
    head = next((h for h in brain_row.heads if h.tag == wanted), None)
    if head is None:
        raise HTTPException(404, {"code": "no_head", "message": f"nothing published under {wanted}"})
    return project_row, brain_row, head, await get_install(session, head.manifest_digest)


@asynccontextmanager
async def ready_service(
    session: AsyncSession, owner: str, project: str, brain: str, user: User | None, tag: str | None
) -> AsyncIterator[Any]:
    _, resource, head, row = await locate(session, owner, project, brain, user, tag)
    if row is None or row.state != "ready":
        raise HTTPException(
            409,
            {"code": "not_installed", "state": row.state if row else "absent", "manifest_digest": head.manifest_digest},
        )
    await session.close()
    async with hold_reader(row) as service:
        yield scoped_reader(service, row, resource, head)


@router.get("/install", response_model=InstallOut)
async def install_state(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> InstallOut:
    _, brain_row, head, row = await locate(session, owner, project, brain, user, tag)
    return install_out(row, head, brain_row)


@router.post("/install", response_model=InstallOut, status_code=202)
async def start_install(
    owner: str,
    project: str,
    brain: str,
    request: Request,
    user: CurrentUser,
    session: DbSession,
    response: Response,
    tag: str | None = None,
) -> InstallOut:
    _, brain_row, head, _ = await locate(session, owner, project, brain, user, tag)
    key = getattr(request.app.state, "token_signing_key", None)
    row = await ensure_install(session, brain_row, head.tag, head.manifest_digest, key)
    if row.state == "ready":
        response.status_code = 200
    return install_out(row, head, brain_row)


@router.get("/modules/{memory_type}/blocks")
async def module_blocks(
    owner: str,
    project: str,
    brain: str,
    memory_type: str,
    user: OptionalUser,
    session: DbSession,
    limit: int = Query(default=80, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    contains: str | None = Query(default=None, max_length=200),
    tag: str | None = None,
) -> dict[str, Any]:
    if memory_type not in MEMORY_TYPES:
        raise HTTPException(404, {"code": "no_module", "message": f"no module {memory_type}"})
    async with ready_service(session, owner, project, brain, user, tag) as service:
        return await run(service, "blocks", memory_type, limit=limit, offset=offset, contains=contains or None)


@router.get("/blocks/{block_id}")
async def block(
    owner: str, project: str, brain: str, block_id: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> dict[str, Any]:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", block_id):
        raise HTTPException(422, {"code": "bad_block_id", "message": "a block id is sha256:<64 hex>"})
    async with ready_service(session, owner, project, brain, user, tag) as service:
        resolved = await run(service, "resolve", block_id)
        related = await run(service, "related", block_id, limit=50)
        return {"block": resolved, "related": related}


@router.get("/content/{digest}")
async def content(
    owner: str,
    project: str,
    brain: str,
    digest: str,
    request: Request,
    user: OptionalUser,
    session: DbSession,
    media_type: str | None = Query(default=None, max_length=120),
    download: bool = False,
    name: str | None = Query(default=None, max_length=200),
    tag: str | None = None,
) -> Response:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise HTTPException(422, {"code": "bad_digest", "message": "a digest is sha256:<64 hex>"})
    _, target, head, row = await locate(session, owner, project, brain, user, tag)
    if row is None or row.state != "ready":
        raise HTTPException(
            409,
            {"code": "not_installed", "state": row.state if row else "absent", "manifest_digest": head.manifest_digest},
        )
    await session.close()
    lease = ReaderLease(row.manifest_digest)
    await lease.start()
    handed_off = False
    try:
        async with hold_reader(row) as service:
            if not await run(service, "has_content", digest):
                raise HTTPException(404, "content unavailable")
        kind = normalize_media_type(media_type)
        filename = re.sub(r"[^A-Za-z0-9._-]+", "_", name or digest.split(":")[1][:16])
        header = request.headers.get("range")
        if request.headers.get("if-range", f'"{digest}"') != f'"{digest}"':
            header = None
        try:
            result = await asyncio.to_thread(
                stream_content,
                Path(row.path),
                digest,
                target.provider == "hosted",
                header,
                kind,
                filename,
                download,
                target.visibility == "public" and request.headers.get("if-none-match") == f'"{digest}"',
            )
        except FileNotFoundError as exc:
            raise HTTPException(404, "content unavailable") from exc
        except OSError as exc:
            raise HTTPException(502, "content verification failed") from exc
        if target.visibility == "public":
            result.headers["Cache-Control"] = "private, no-cache"
        result.background = BackgroundTask(lease.stop)
        handed_off = True
        return result
    finally:
        if not handed_off:
            await lease.stop()


@router.get("/catalog")
async def catalog(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> dict[str, Any]:
    async with ready_service(session, owner, project, brain, user, tag) as service:
        return await run(service, "catalog_tree")


@router.get("/catalog/class")
async def catalog_class(
    owner: str,
    project: str,
    brain: str,
    user: OptionalUser,
    session: DbSession,
    reference: str = Query(min_length=1, max_length=300),
    tag: str | None = None,
) -> dict[str, Any]:
    async with ready_service(session, owner, project, brain, user, tag) as service:
        return await run(service, "catalog_browse", [reference])


@router.get("/catalog/sources")
async def catalog_sources(
    owner: str,
    project: str,
    brain: str,
    user: OptionalUser,
    session: DbSession,
    reference: str | None = Query(default=None, min_length=1, max_length=300),
    membership: Literal["direct", "effective", "unclassified"] = "effective",
    limit: int = Query(default=80, ge=1, le=500),
    offset: int = Query(default=0, ge=0, le=100_000),
    tag: str | None = None,
) -> dict[str, Any]:
    if membership != "unclassified" and not reference:
        raise HTTPException(422, {"code": "bad_reference", "message": "reference is required"})
    if membership == "unclassified" and reference:
        raise HTTPException(422, {"code": "bad_reference", "message": "unclassified sources take no reference"})
    async with ready_service(session, owner, project, brain, user, tag) as service:
        return await run(
            service,
            "catalog_sources",
            reference,
            membership=membership,
            limit=limit,
            offset=offset,
        )


class SearchIn(BaseModel):
    include: list[Literal["media"]] = Field(default_factory=list)
    text: str = Field(min_length=1, max_length=500)
    memory_types: list[str] | None = None
    limit: int = Field(default=10, ge=1, le=50)


class Embedding(BaseModel):
    declared: list[str]
    effective: list[str]
    semantic: bool


class SearchResult(BaseModel):
    embedding: Embedding
    manifest_digest: str
    model_config = {"extra": "allow"}
    matches: list[Any]
    warnings: list[str] = Field(default_factory=list)


class ExplainResult(BaseModel):
    warnings: list[str]
    explanation: dict[str, Any]
    manifest_digest: str


@router.post("/search", response_model=SearchResult)
async def search(
    request: Request,
    response: Response,
    owner: str,
    project: str,
    brain: str,
    body: SearchIn,
    user: OptionalUser,
    session: DbSession,
    tag: str | None = None,
):
    """Rank evidence on the authorized tag. Warnings indicate degraded ranking."""
    return await _query(request, response, owner, project, brain, body, user, session, tag, "search")


@router.post("/explain", response_model=ExplainResult)
async def explain(
    request: Request,
    response: Response,
    owner: str,
    project: str,
    brain: str,
    body: SearchIn,
    user: OptionalUser,
    session: DbSession,
    tag: str | None = None,
):
    """Explain the selected query plan without running a ranked search."""
    return await _query(request, response, owner, project, brain, body, user, session, tag, "explain")


async def _query(request, response, owner, project, brain, body, user, session, tag, operation):
    from empireo_api.auth.deps import optional_api_user
    from empireo_api.brains.reader import gateway

    delegate = gateway.ranked_search if operation == "search" else gateway.explain
    project_row, resource, head, _ = await locate(session, owner, project, brain, user, tag)
    from empireo_api.metrics import provider_for_brain, record

    provider = await provider_for_brain(session, resource)
    hold = None
    committed = False
    try:
        # Flag first: a gated deployment still answers 503, not a plan error.
        registry_auth = None
        if resource.provider != "hosted":
            _external_query_gate(operation)
        hold = await prepare_query(
            session,
            project_row.owner_user_id,
            external=resource.provider != "hosted",
        )
        if resource.provider != "hosted":
            registry_auth = await _external_query_auth(session, resource)
        await session.close()
        evidence = await delegate(
            resource,
            head,
            getattr(request.app.state, "token_signing_key", None),
            registry_auth=registry_auth,
            text=body.text,
            limit=body.limit,
            memory_types=[k for k in body.memory_types or [] if k in MEMORY_TYPES] or None,
            include=body.include,
        )
        # The request may have spent seconds outside the transaction. Resolve the
        # original route again, including the default tag if the caller omitted it.
        if user is not None:
            refreshed = await optional_api_user(request, session)
            if refreshed is None or refreshed.id != user.id:
                raise HTTPException(401, "invalid credentials")
            user = refreshed
        project_row, current, selected, _ = await locate(session, owner, project, brain, user, tag)
        # relinked while the search ran: the brain at this address changed, it did not go away
        if current.id != resource.id or current.repository != resource.repository:
            raise gateway.changed()
        if selected.tag != head.tag or selected.manifest_digest != head.manifest_digest:
            raise gateway.changed()
        await record_query(
            session,
            project_row.owner_user_id,
            operation,
            hold.external_id,
            current.id,
            billable=hold.billable,
        )
        await session.commit()
        committed = True
        record("query", "success", provider)
        # The hold stays until this commit is visible, so a later reservation cannot miss the query.
        await asyncio.shield(commit_runtime(hold))
    except BaseException:
        if not committed:
            await asyncio.shield(release_runtime(hold))
        record("query", "failure", provider)
        raise
    response.headers["Cache-Control"] = "private, no-store"
    return evidence


_EXTERNAL_QUERY_ERRORS = {
    "auth_failed": (502, "EXTERNAL_AUTH_FAILED"),
    "untrusted_realm": (502, "EXTERNAL_AUTH_FAILED"),
    "rate_limited": (502, "EXTERNAL_RATE_LIMITED"),
    "unreachable": (502, "REGISTRY_FAILED"),
    "credentials_unavailable": (503, "credentials_unavailable"),
}


def _external_query_gate(operation: str) -> None:
    """Keep a gated deployment on 503 before any plan or credential work."""
    from empireo_api.brains.reader import gateway
    from empireo_api.settings import settings

    if not settings.external_runtime_enabled:
        raise gateway.unavailable()
    url = settings.pinned_search_url if operation == "search" else settings.pinned_explain_url
    gateway.check_endpoint(url)


async def _external_query_auth(session, resource):
    """Authorize first (already done), then mint a pull-only delegated credential. Responses carry a code only."""
    from empireo_api.brains.clients import RegistryRefused, delegated_pull_auth

    try:
        _repository, auth = await delegated_pull_auth(session, resource)
    except RegistryRefused as exc:
        status, code = _EXTERNAL_QUERY_ERRORS.get(exc.code, (503, "RUNTIME_UNAVAILABLE"))
        raise HTTPException(status, {"code": code}) from None
    return auth
