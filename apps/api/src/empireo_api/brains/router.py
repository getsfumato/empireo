"""/b/{owner}/{project}/{brain}: the repository page, from the index."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel
from sqlalchemy import Select, any_, select

from empireo_api.auth.deps import ApiUser as CurrentUser
from empireo_api.auth.deps import CurrentUser as SessionUser
from empireo_api.auth.deps import DbSession
from empireo_api.auth.deps import OptionalApiUser as OptionalUser
from empireo_api.brains.clients import RegistryRefused
from empireo_api.brains.indexer import IndexBrainGone, IndexLockBusy, IndexLockLost, index_brain
from empireo_api.brains.reader.cache import get_install, hold_reader, run, scoped_reader
from empireo_api.brains.reader.router import InstallOut, install_out
from empireo_api.brains.removal import delete_brain
from empireo_api.db import Brain, BrainHead, IndexedSnapshot, Project, Signature, TrustRootKey, User
from empireo_api.db.models import BrainFootprint, Entitlement, PasskeyConfirmation
from empireo_api.limits import limits_from, require_private_room, storage_full
from empireo_api.projects.schemas import BrainPatch, BrainSummary, HeadOut
from empireo_api.projects.service import brain_summary, head_out, require_brain, require_owner
from empireo_api.registry_token.access import can_write, role_in
from empireo_api.settings import settings

router = APIRouter(prefix="/b/{owner}/{project}/{brain}", tags=["brains"])


class SnapshotOut(BaseModel):
    digest: str
    parents: list[str]
    created_at: datetime | None
    labels: dict[str, Any] | None
    trust_root_digest: str | None
    block_count: int
    modules: dict[str, Any]
    authenticity: str
    source: str
    actors: list[Any] | None = None
    assisted_by: list[Any] | None = None
    integrity: bool | None = None
    authorized: bool | None = None
    head: bool | None = None
    gaps: list[str] = []
    retained: bool | None = None
    reachable: bool | None = None
    first_parent_chain: bool | None = None


class HistoryPlace(BaseModel):
    offset: int


class SignatureOut(BaseModel):
    passkey_confirmed: bool = False
    referrer_digest: str
    snapshot_digest: str
    key_fingerprint: str
    scopes: list[str]
    outcome: str | None
    handle: str | None
    seen_at: datetime


class TrustKeyOut(BaseModel):
    fingerprint: str
    public_key: str
    subject: str | None
    scopes: list[str]
    since: int
    retired_from: int | None
    compromised_from: str | None
    active: bool
    handle: str | None


class HoldingOut(BaseModel):
    """What the owner's plan says about pushing here."""

    branches: int
    branch_limit: int | None
    storage_full: bool


class OcrOut(BaseModel):
    recipient: str
    enabled: bool


class BrainOut(BaseModel):
    brain: BrainSummary
    owner: str
    project: str
    role: str | None
    head: HeadOut | None
    snapshot: SnapshotOut | None
    signatures: list[SignatureOut]
    trust_root: list[TrustKeyOut]
    tags: list[HeadOut]
    pull_reference: str
    install: InstallOut | None = None
    # for those who can push to a brain hosted here
    holding: HoldingOut | None = None
    # for the same people, when the deployment has a model for scanned pages
    ocr: OcrOut | None = None


async def _handles(session, ids: set[uuid.UUID]) -> dict[uuid.UUID, str | None]:
    if not ids:
        return {}
    rows = await session.execute(select(User.id, User.handle).where(User.id.in_(ids)))
    return {uid: handle for uid, handle in rows}


async def holding_out(session, project: Project, brain: Brain, user: User | None) -> HoldingOut | None:
    if brain.provider != "hosted" or not can_write(project, user):
        return None
    footprint = await session.get(BrainFootprint, brain.id)
    # with billing off there is no quota to be over
    limits = limits_from(await session.get(Entitlement, project.owner_user_id)) if settings.billing_enabled else {}
    return HoldingOut(
        branches=footprint.branches if footprint else 0,
        branch_limit=limits.get("branches"),
        storage_full=await storage_full(session, project.owner_user_id),
    )


def ocr_out(project: Project, brain: Brain, user: User | None) -> OcrOut | None:
    recipient = settings.ocr_recipient
    if recipient is None or brain.provider != "hosted" or not can_write(project, user):
        return None
    return OcrOut(recipient=recipient, enabled=brain.ocr_recipient == recipient)


async def brain_out(
    session, project_row, brain, owner: str, project: str, user, tag: str | None, *, include_tags=True
) -> BrainOut:
    head = head_out(brain, tag)
    snapshot = None
    signatures: list[SignatureOut] = []
    keys: list[TrustKeyOut] = []
    install = None
    if head is not None:
        head_row = next(h for h in brain.heads if h.tag == head.tag)
        install = install_out(await get_install(session, head_row.manifest_digest), head_row, brain)
        row = await session.get(IndexedSnapshot, {"brain_id": brain.id, "digest": head.snapshot_digest})
        if row is not None:
            snapshot = SnapshotOut(
                digest=row.digest,
                parents=row.parents or [],
                created_at=row.created_at,
                labels=row.labels,
                trust_root_digest=row.trust_root_digest,
                block_count=row.block_count,
                modules=row.modules or {},
                authenticity=row.authenticity,
                source=row.source,
            )
        sig_rows = (
            (
                await session.execute(
                    select(Signature).where(
                        Signature.brain_id == brain.id,
                        Signature.referrer_digest.in_(head_row.signature_refs or []),
                    )
                )
            )
            .scalars()
            .all()
        )
        key_rows = (
            (
                await session.execute(
                    select(TrustRootKey)
                    .where(TrustRootKey.brain_id == brain.id, TrustRootKey.snapshot_digest == head.snapshot_digest)
                    .order_by(TrustRootKey.since)
                )
            )
            .scalars()
            .all()
        )
        order = {d: i for i, d in enumerate(head_row.signature_refs or [])}
        sig_rows = sorted(sig_rows, key=lambda r: order.get(r.referrer_digest, len(order)))
        handles = await _handles(session, {r.user_id for r in [*sig_rows, *key_rows] if r.user_id})
        confirmed = {
            (c.record_digest, c.snapshot, c.fingerprint, c.user_id)
            for c in await session.scalars(
                select(PasskeyConfirmation).where(
                    PasskeyConfirmation.record_digest.in_([r.record_digest for r in sig_rows])
                )
            )
        }
        signatures = [
            SignatureOut(
                passkey_confirmed=s.outcome == "valid"
                and (s.record_digest, s.snapshot_digest, s.key_fingerprint, s.user_id) in confirmed,
                referrer_digest=s.referrer_digest,
                snapshot_digest=s.snapshot_digest,
                key_fingerprint=s.key_fingerprint,
                scopes=s.scopes or [],
                outcome=s.outcome,
                handle=handles.get(s.user_id) if s.user_id else None,
                seen_at=s.seen_at,
            )
            for s in sig_rows
        ]
        keys = [
            TrustKeyOut(
                fingerprint=k.fingerprint,
                public_key=k.public_key,
                subject=k.subject,
                scopes=k.scopes or [],
                since=k.since,
                retired_from=k.retired_from,
                compromised_from=k.compromised_from,
                active=k.active,
                handle=handles.get(k.user_id) if k.user_id else None,
            )
            for k in key_rows
        ]
    return BrainOut(
        brain=brain_summary(brain, user, project_row),
        owner=owner,
        project=project,
        role=role_in(project_row, user),
        head=head,
        snapshot=snapshot,
        signatures=signatures,
        trust_root=keys,
        tags=[h for h in (head_out(brain, t.tag) for t in brain.heads) if h is not None] if include_tags else [],
        pull_reference=brain.repository,
        install=install,
        holding=await holding_out(session, project_row, brain, user),
        ocr=ocr_out(project_row, brain, user),
    )


@router.get("/selection")
async def selection(
    owner: str,
    project: str,
    brain: str,
    user: CurrentUser,
    session: DbSession,
    tag: str | None = None,
    state_only: bool = False,
) -> dict[str, Any]:
    """Read one selected head without expanding unrelated tags or registry details."""
    project_row, row = await require_brain(session, owner, project, brain, user, single_head=True, tag=tag)
    head = head_out(row, tag)
    if tag is not None and head is None:
        raise HTTPException(404, {"code": "no_head"})
    if state_only:
        if head is None:
            return {"head": None, "install": None}
        selected = next(h for h in row.heads if h.tag == head.tag)
        installation = install_out(await get_install(session, head.manifest_digest), selected, row)
        output = {
            "head": head.model_dump(include={"tag", "manifest_digest", "snapshot_digest", "authenticity"}),
            "install": installation.model_dump(include={"state", "integrity", "snapshot_digest", "error"}),
        }
    else:
        metadata = await brain_out(session, project_row, row, owner, project, user, tag, include_tags=False)
        output = metadata.model_dump(
            exclude={"tags": True, "pull_reference": True, "brain": {"head", "repository", "credential_id"}}
        )
    if output.get("install") and output["install"].get("error"):
        output["install"]["error"] = {"code": "INSTALL_FAILED"}
    return output


@router.get("", response_model=BrainOut)
async def get_brain(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, tag: str | None = None
) -> BrainOut:
    project_row, row = await require_brain(session, owner, project, brain, user)
    return await brain_out(session, project_row, row, owner, project, user, tag)


# The page already asks for 200. A larger limit would be the whole chain under another name.
# Above 200 is 422, not a clamp: a client that asked for more used to receive it.
HISTORY_LIMIT = 200
# Past this the index offset is refused. A bigint offset would otherwise be a 500 from Postgres.
HISTORY_OFFSET_MAX = 100_000


def _indexed_history(what: Any, row: Brain, head: BrainHead) -> Select:
    """The history of a head as the index knows it, newest first."""
    # Walk only this head's ancestors before pagination. UNION deduplicates
    # merge parents and terminates even for cyclic index data.
    snapshots = select(IndexedSnapshot.digest, IndexedSnapshot.parents).where(IndexedSnapshot.brain_id == row.id)
    graph = snapshots.where(IndexedSnapshot.digest == head.snapshot_digest).cte("ancestors", recursive=True)
    graph = graph.union(snapshots.join(graph, IndexedSnapshot.digest == any_(graph.c.parents)))
    return (
        select(what)
        .join(graph, IndexedSnapshot.digest == graph.c.digest)
        .where(IndexedSnapshot.brain_id == row.id)
        .order_by(IndexedSnapshot.created_at.desc().nullslast(), IndexedSnapshot.digest.asc())
    )


@router.get("/history/{digest}/place", response_model=HistoryPlace)
async def history_place(
    owner: str,
    project: str,
    brain: str,
    digest: str,
    user: OptionalUser,
    session: DbSession,
    tag: str | None = None,
) -> HistoryPlace:
    """The offset at which `/history` lists a snapshot, so a link can open the page that holds it."""
    _, row = await require_brain(session, owner, project, brain, user, single_head=True, tag=tag)
    head = next((h for h in row.heads if h.tag == (tag or row.default_tag)), None)
    install = await get_install(session, head.manifest_digest) if head else None
    if install is not None and install.state == "ready":
        await session.close()
        async with hold_reader(install) as held:
            service = scoped_reader(held, install, row, head)
            offset = await run(service, "place", digest)
    else:
        listed = await session.scalars(_indexed_history(IndexedSnapshot.digest, row, head)) if head else ()
        offset = next((i for i, known in enumerate(listed) if known == digest), None)
    if offset is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such snapshot in this history"})
    return HistoryPlace(offset=offset)


@router.get("/history", response_model=list[SnapshotOut])
async def history(
    owner: str,
    project: str,
    brain: str,
    user: OptionalUser,
    session: DbSession,
    limit: int = Query(default=100, ge=1, le=HISTORY_LIMIT),
    tag: str | None = None,
    offset: int = Query(default=0, ge=0, le=HISTORY_OFFSET_MAX),
) -> list[SnapshotOut]:
    _, row = await require_brain(session, owner, project, brain, user, single_head=True, tag=tag)
    head = next((h for h in row.heads if h.tag == (tag or row.default_tag)), None)
    if tag and head is None:
        raise HTTPException(404, {"code": "no_head"})
    if head is not None and head.history_count is not None and offset >= head.history_count:
        return []
    install = await get_install(session, head.manifest_digest) if head else None
    if install is not None and install.state == "ready":
        await session.close()
        async with hold_reader(install) as held:
            service = scoped_reader(held, install, row, head)
            data = await run(service, "history", limit=limit, offset=offset)
            out = []
            for c in list(data.get("commits") or []):
                out.append(
                    SnapshotOut(
                        digest=c["digest"],
                        parents=list(c.get("parents") or []),
                        created_at=c.get("created_at"),
                        labels=c.get("labels"),
                        trust_root_digest=(c.get("trust_root") or {}).get("digest")
                        if isinstance(c.get("trust_root"), dict)
                        else c.get("trust_root"),
                        block_count=int(c.get("block_count") or 0),
                        modules=c.get("modules") or {},
                        authenticity=str(c.get("authenticity") or "unknown"),
                        source="sdk",
                        actors=c.get("actors"),
                        assisted_by=c.get("assisted_by"),
                        integrity=c.get("integrity"),
                        authorized=c.get("authorized"),
                        head=c.get("head"),
                        gaps=c.get("gaps", []),
                        retained=c.get("retained"),
                        reachable=c.get("reachable"),
                        first_parent_chain=c.get("first_parent_chain"),
                    )
                )
            return out
    if head is None or not head.snapshot_digest:
        return []
    rows = await session.scalars(_indexed_history(IndexedSnapshot, row, head).offset(offset).limit(limit))
    return [
        SnapshotOut(
            digest=s.digest,
            parents=s.parents or [],
            created_at=s.created_at,
            labels=s.labels,
            trust_root_digest=s.trust_root_digest,
            block_count=s.block_count,
            modules=s.modules or {},
            authenticity=s.authenticity,
            source=s.source,
        )
        for s in rows
    ]


@router.patch("", response_model=BrainSummary)
async def patch_brain(
    owner: str, project: str, brain: str, body: BrainPatch, user: CurrentUser, session: DbSession
) -> BrainSummary:
    parent, row = await require_brain(session, owner, project, brain, user, write=True)
    if body.visibility is not None and body.visibility != row.visibility:
        require_owner(parent, user)
    if body.visibility == "private" and row.visibility != "private" and row.provider == "hosted":
        await require_private_room(session, parent.owner_user_id)
    if body.ocr_recipient is not None and (body.ocr_recipient or None) != row.ocr_recipient:
        require_owner(parent, user, "only the owner decides who reads scanned pages")
        if body.ocr_recipient and (row.provider != "hosted" or body.ocr_recipient != settings.ocr_recipient):
            # what the owner agreed to is not what would happen
            raise HTTPException(409, {"code": "ocr_changed", "message": "the model that reads pages has changed"})
        row.ocr_recipient = body.ocr_recipient or None
    if body.description is not None:
        row.description = body.description
    if body.visibility is not None:
        row.visibility = body.visibility
    if body.default_tag is not None:
        row.default_tag = body.default_tag.strip() or "latest"
    await session.commit()
    parent, row = await require_brain(session, owner, project, brain, user)
    return brain_summary(row, user, parent)


@router.delete("", status_code=204)
async def remove_brain(owner: str, project: str, brain: str, user: SessionUser, session: DbSession) -> None:
    """Delete a brain, or unlink one that lives elsewhere. The owner alone, signed in: an access token cannot."""
    parent, row = await require_brain(session, owner, project, brain, user)
    require_owner(parent, user, "only the owner deletes a brain")
    await delete_brain(session, row.id)


@router.post("/sync", response_model=BrainOut)
async def sync(
    owner: str, project: str, brain: str, request: Request, user: CurrentUser, session: DbSession
) -> BrainOut:
    project_row, row = await require_brain(session, owner, project, brain, user)
    if role_in(project_row, user) is None:
        raise HTTPException(403, {"code": "forbidden", "message": "members only"})
    key = getattr(request.app.state, "token_signing_key", None)
    try:
        result = await index_brain(session, row, key, wait=False)
    except IndexLockBusy as exc:
        raise HTTPException(409, {"code": "index_busy", "message": str(exc)}, headers={"Retry-After": "5"}) from exc
    except IndexBrainGone as exc:
        raise HTTPException(404, {"code": "not_found", "message": "no such brain"}) from exc
    except IndexLockLost as exc:
        raise HTTPException(503, {"code": "index_busy", "message": str(exc)}) from exc
    except RegistryRefused as exc:
        raise HTTPException(503, {"code": exc.code, "message": str(exc)}) from exc
    if row.provider == "external":
        from empireo_api.registries.sync import index_failed

        failed = index_failed(result, row.default_tag)
    else:
        failed = not result.heads and bool(result.errors)
    if failed:
        raise HTTPException(
            502, {"code": "index_failed", "message": "; ".join(f"{k}: {v}" for k, v in result.errors.items())[:500]}
        )
    project_row, row = await require_brain(session, owner, project, brain, user)
    return await brain_out(session, project_row, row, owner, project, user, None)


class WebhookSecretOut(BaseModel):
    configured: bool
    url: str
    secret: str | None = None
    authorization_header: str | None = None
    last_synced_at: datetime | None = None
    sync_error_code: str | None = None


@router.get("/webhook", response_model=WebhookSecretOut)
async def webhook_status(
    owner: str, project: str, brain: str, user: CurrentUser, session: DbSession
) -> WebhookSecretOut:
    project_row, row = await require_brain(session, owner, project, brain, user)
    if role_in(project_row, user) is None:
        raise HTTPException(403, {"code": "forbidden", "message": "members only"})
    if row.provider != "external":
        raise HTTPException(
            422, {"code": "not_external", "message": "webhook secrets belong to linked external brains"}
        )
    from empireo_api.registries.sync import webhook_url

    return WebhookSecretOut(
        configured=row.webhook_secret_ciphertext is not None,
        url=webhook_url(row.id),
        last_synced_at=row.last_synced_at,
        sync_error_code=row.sync_error_code,
    )


@router.post("/webhook", response_model=WebhookSecretOut)
async def rotate_webhook(
    owner: str, project: str, brain: str, user: CurrentUser, session: DbSession
) -> WebhookSecretOut:
    """Generate or rotate the per-brain webhook secret. The secret is returned once and never again."""
    _, row = await require_brain(session, owner, project, brain, user, write=True)
    from empireo_api.registries.sync import SyncRefused, rotate_webhook_secret, webhook_url

    try:
        secret = await rotate_webhook_secret(session, row)
    except SyncRefused as exc:
        status = 503 if exc.code == "credentials_unavailable" else 422
        raise HTTPException(status, {"code": exc.code, "message": exc.message}) from exc
    return WebhookSecretOut(
        configured=True,
        url=webhook_url(row.id),
        secret=secret,
        authorization_header=f"Bearer {secret}",
        last_synced_at=row.last_synced_at,
        sync_error_code=row.sync_error_code,
    )


@router.delete("/webhook", status_code=204)
async def revoke_webhook(owner: str, project: str, brain: str, user: CurrentUser, session: DbSession) -> None:
    _, row = await require_brain(session, owner, project, brain, user, write=True)
    if row.provider != "external":
        raise HTTPException(
            422, {"code": "not_external", "message": "webhook secrets belong to linked external brains"}
        )
    from empireo_api.registries.sync import revoke_webhook_secret

    await revoke_webhook_secret(session, row)
