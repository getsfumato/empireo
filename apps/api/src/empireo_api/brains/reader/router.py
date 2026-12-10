"""The deep reader: what only an installed brain can answer. Everything here needs the head installed."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.deps import CurrentUser, DbSession, OptionalUser
from empireo_api.brains.reader.cache import ensure_install, get_install, run, service_for
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, User
from empireo_api.projects.service import require_brain

router = APIRouter(prefix="/b/{owner}/{project}/{brain}", tags=["reader"])

MEMORY_TYPES = ("canonical", "episodic", "semantic", "procedural", "provenance")
MEDIA_TYPE_RE = re.compile(r"^[a-z]+/[a-z0-9][a-z0-9.+-]*$")
# 512 KiB. apps/web/lib/source.ts INLINE_TEXT_BYTES is the same bound.
INLINE_LIMIT = 512 * 1024
# Closed set. text/html and image/svg+xml are not here: a public brain's blob would run as script on this origin.
INLINE_RASTER = frozenset({"image/png", "image/jpeg", "image/gif", "image/webp"})
INLINE_TEXT = frozenset({"text/plain", "text/markdown"})
# sandbox stays off raster and PDF responses so <img> and <object> can still paint them.
DISPLAY_POLICY = "default-src 'none'"
SANDBOX = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'; sandbox"


def normalize_media_type(value: str | None) -> str:
    """Lowercase, parameters stripped. The same shape apps/web `contentMediaType` accepts."""
    raw = (value or "").split(";", 1)[0].strip().lower()
    return raw if MEDIA_TYPE_RE.match(raw) else "application/octet-stream"


def presentation(declared: str, size: int, download: bool) -> tuple[str, bool]:
    """The Content-Type to send, and whether the browser may display it inline.

    Markdown is characters (`text/plain`). HTML and SVG are attachments, never their own types.
    """
    if not download and declared == "application/pdf":
        return "application/pdf", True
    if not download and declared in INLINE_RASTER:
        return declared, True
    if declared in INLINE_TEXT:
        return "text/plain", not download and size <= INLINE_LIMIT
    if declared == "image/svg+xml":
        return "application/octet-stream", False
    if declared == "text/html":
        return "text/plain", False
    return declared, False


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


def install_out(row: BrainInstall | None, manifest_digest: str) -> InstallOut:
    if row is None:
        return InstallOut(state="absent", manifest_digest=manifest_digest)
    return InstallOut(
        state=row.state,
        manifest_digest=row.manifest_digest,
        tag=row.tag,
        snapshot_digest=row.snapshot_digest,
        fetch_bytes=row.fetch_bytes,
        disk_bytes=row.disk_bytes,
        block_count=row.block_count,
        integrity=row.integrity,
        roots=row.roots,
        verified_at=row.verified_at,
        authenticity=row.authenticity,
        attribution=row.attribution,
        error=row.error,
        updated_at=row.updated_at,
    )


async def locate(
    session: AsyncSession, owner: str, project: str, brain: str, user: User | None, tag: str | None
) -> tuple[Project, Brain, BrainHead, BrainInstall | None]:
    project_row, brain_row = await require_brain(session, owner, project, brain, user)
    wanted = tag or brain_row.default_tag
    head = next((h for h in brain_row.heads if h.tag == wanted), None)
    if head is None:
        raise HTTPException(404, {"code": "no_head", "message": f"nothing published under {wanted}"})
    return project_row, brain_row, head, await get_install(session, head.manifest_digest)


async def ready_service(
    session: AsyncSession, owner: str, project: str, brain: str, user: User | None, tag: str | None
) -> Any:
    _, _, head, row = await locate(session, owner, project, brain, user, tag)
    if row is None or row.state != "ready":
        raise HTTPException(
            409,
            {"code": "not_installed", "state": row.state if row else "absent", "manifest_digest": head.manifest_digest},
        )
    return await service_for(row)


@router.get("/install", response_model=InstallOut)
async def install_state(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> InstallOut:
    _, _, head, row = await locate(session, owner, project, brain, user, tag)
    return install_out(row, head.manifest_digest)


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
    return install_out(row, head.manifest_digest)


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
    service = await ready_service(session, owner, project, brain, user, tag)
    return await run(service, "blocks", memory_type, limit=limit, offset=offset, contains=contains or None)


@router.get("/blocks/{block_id}")
async def block(
    owner: str, project: str, brain: str, block_id: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> dict[str, Any]:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", block_id):
        raise HTTPException(422, {"code": "bad_block_id", "message": "a block id is sha256:<64 hex>"})
    service = await ready_service(session, owner, project, brain, user, tag)
    resolved = await run(service, "resolve", block_id)
    related = await run(service, "related", block_id, limit=50)
    return {"block": resolved, "related": related}


@router.get("/content/{digest}")
async def content(
    owner: str,
    project: str,
    brain: str,
    digest: str,
    user: OptionalUser,
    session: DbSession,
    media_type: str | None = Query(default=None, max_length=120),
    download: bool = False,
    name: str | None = Query(default=None, max_length=200),
    tag: str | None = None,
) -> Response:
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise HTTPException(422, {"code": "bad_digest", "message": "a digest is sha256:<64 hex>"})
    service = await ready_service(session, owner, project, brain, user, tag)
    data: bytes = await run(service, "content", digest)
    declared = normalize_media_type(media_type)
    kind, inline = presentation(declared, len(data), download)
    filename = re.sub(r"[^A-Za-z0-9._-]+", "_", name or digest.split(":")[1][:16])
    headers = {
        "Content-Type": "text/plain; charset=utf-8" if kind == "text/plain" else kind,
        "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{filename}"',
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=3600",
        "Content-Security-Policy": DISPLAY_POLICY if kind == "application/pdf" or kind in INLINE_RASTER else SANDBOX,
    }
    return Response(content=data, headers=headers)


@router.get("/catalog")
async def catalog(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> dict[str, Any]:
    service = await ready_service(session, owner, project, brain, user, tag)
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
    service = await ready_service(session, owner, project, brain, user, tag)
    return await run(service, "catalog_browse", [reference])


class SearchIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)
    memory_types: list[str] | None = None
    limit: int = Field(default=10, ge=1, le=50)


@router.post("/search")
async def search(
    owner: str, project: str, brain: str, body: SearchIn, user: OptionalUser, session: DbSession, tag: str | None = None
) -> dict[str, Any]:
    service = await ready_service(session, owner, project, brain, user, tag)
    kinds = [m for m in (body.memory_types or []) if m in MEMORY_TYPES] or None
    return await run(service, "search", body.text, memory_types=kinds, limit=body.limit)
