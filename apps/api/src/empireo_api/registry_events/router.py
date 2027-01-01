"""POST /hooks/registry: distribution's notifications. A manifest push re-indexes the brain it belongs to."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import RegistryEvent, get_session
from empireo_api.db.base import utcnow
from empireo_api.settings import settings
from empireo_api.usage import record_pull

router = APIRouter(tags=["hooks"])

MANIFEST_MEDIA_TYPES = {
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
}


def require_hook_secret(request: Request) -> None:
    # an empty secret would make "Bearer " a password; bytes, because compare_digest refuses text that is not ASCII
    expected = f"Bearer {settings.registry_hook_secret}".encode()
    given = request.headers.get("authorization", "").encode()
    if not settings.registry_hook_secret or not hmac.compare_digest(given, expected):
        raise HTTPException(401, {"code": "unauthorized", "message": "bad hook secret"})


def _remember_tag(pending: dict[str, set[str] | None], repository: str, tag: str | None) -> None:
    if tag and not tag.startswith("sha256-"):
        tags = pending.setdefault(repository, set())
        if tags is not None:
            tags.add(tag)
    else:
        pending[repository] = None  # a referrer or an untagged manifest: refresh every tag


@router.post("/hooks/registry", status_code=202, dependencies=[Depends(require_hook_secret)])
async def registry_hook(
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, int]:
    body = await request.json()
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list):
        raise HTTPException(400, {"code": "bad_payload", "message": "expected {events: [...]}"})
    key = getattr(request.app.state, "token_signing_key", None)
    # Tests replace this. Production enqueues; the worker loads the signing key itself.
    indexer = getattr(request.app.state, "reindex", None)
    accepted = 0
    pending: dict[str, set[str] | None] = {}
    pushed: set[str] = set()
    for event in events:
        if not isinstance(event, dict) or not event.get("id"):
            continue
        target = event.get("target") or {}
        action = event.get("action", "")
        repository = f"{settings.registry_host}/{target.get('repository', '')}"
        if action == "pull" and target.get("mediaType") not in MANIFEST_MEDIA_TYPES and not target.get("tag"):
            accepted += int(await record_pull(session, repository, event))
            continue
        # whatever is not a blob is a manifest or an index, and either may bring a brain new blobs
        if action == "push" and target.get("mediaType") != "application/octet-stream":
            pushed.add(repository)
        if action != "push" or target.get("mediaType") not in MANIFEST_MEDIA_TYPES:
            continue
        inserted = await session.scalar(
            insert(RegistryEvent)
            .values(
                id=event["id"],
                received_at=utcnow(),
                action=action,
                repository=repository,
                tag=target.get("tag"),
                digest=target.get("digest"),
                media_type=target.get("mediaType"),
                actor=(event.get("actor") or {}).get("name"),
                # not from which address or with which program: nothing here needs it
                raw={name: value for name, value in event.items() if name != "request"},
            )
            .on_conflict_do_nothing(index_elements=[RegistryEvent.id])
            .returning(RegistryEvent.id)
        )
        if inserted is None:
            existing = await session.get(RegistryEvent, event["id"])
            # A finished event stays a duplicate. An unfinished one may still need a dispatch claim.
            if existing is None or existing.processed_at is not None:
                continue
        else:
            accepted += 1
        pending.setdefault(repository, set())
        _remember_tag(pending, repository, target.get("tag"))
    await session.commit()
    if key is not None:
        from empireo_api.jobs import (
            claim_index_dispatch,
            merge_index_tags,
            queue_index,
            queue_measure,
            release_index_dispatch,
            tags_to_reindex,
            take_index_tags,
        )

        # apart from the index, which may fail or not know what this is
        measure = getattr(request.app.state, "measure", None) or queue_measure
        for repository in sorted(pushed):
            await measure(repository)
        for repository in pending:
            incoming = pending[repository]
            await merge_index_tags(repository, None if incoming is None else sorted(incoming))
            claimed = await claim_index_dispatch(session, repository)
            if not claimed:
                continue
            tag_list = tags_to_reindex(claimed)
            found, coalesced = await take_index_tags(repository)
            if found:
                tag_list = coalesced
            await merge_index_tags(repository, tag_list)
            try:
                if indexer is not None:
                    await indexer(repository, tag_list, key)
                else:
                    await queue_index(repository, tag_list)
            except Exception:
                await release_index_dispatch(session, [row.id for row in claimed])
                raise
    return {"accepted": accepted}
