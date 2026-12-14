"""POST /hooks/registry: distribution's notifications. A manifest push re-indexes the brain it belongs to."""

from __future__ import annotations

import logging
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.indexer import index_brain
from empireo_api.db import Brain, RegistryEvent, SessionLocal, get_session
from empireo_api.db.base import utcnow
from empireo_api.settings import settings
from empireo_api.usage import record_pull

log = logging.getLogger("empireo.registry")
router = APIRouter(tags=["hooks"])

MANIFEST_MEDIA_TYPES = {
    "application/vnd.oci.image.manifest.v1+json",
    "application/vnd.docker.distribution.manifest.v2+json",
}


async def reindex(repository: str, tags: list[str] | None, key: Any) -> None:
    """Runs after the response: a fresh session, the brain, the index."""
    async with SessionLocal() as session:
        brain = (await session.execute(select(Brain).where(Brain.repository == repository))).scalar_one_or_none()
        if brain is None:
            return
        try:
            await index_brain(session, brain, key, tags)
        except Exception:  # noqa: BLE001
            log.exception("re-index of %s failed", repository)


@router.post("/hooks/registry", status_code=202)
async def registry_hook(
    request: Request,
    background: BackgroundTasks,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, int]:
    expected = f"Bearer {settings.registry_hook_secret}"
    if request.headers.get("authorization", "") != expected:
        raise HTTPException(401, {"code": "unauthorized", "message": "bad hook secret"})
    body = await request.json()
    events = body.get("events") if isinstance(body, dict) else None
    if not isinstance(events, list):
        raise HTTPException(400, {"code": "bad_payload", "message": "expected {events: [...]}"})
    key = getattr(request.app.state, "token_signing_key", None)
    indexer = getattr(request.app.state, "reindex", reindex)
    accepted = 0
    pending: dict[str, set[str] | None] = {}
    for event in events:
        if not isinstance(event, dict) or not event.get("id"):
            continue
        target = event.get("target") or {}
        action = event.get("action", "")
        repository = f"{settings.registry_host}/{target.get('repository', '')}"
        if action == "pull" and target.get("mediaType") not in MANIFEST_MEDIA_TYPES and not target.get("tag"):
            accepted += int(await record_pull(session, repository, event))
            continue
        if action != "push" or target.get("mediaType") not in MANIFEST_MEDIA_TYPES:
            continue
        if await session.get(RegistryEvent, event["id"]) is not None:
            continue
        row = RegistryEvent(
            id=event["id"],
            action=action,
            repository=repository,
            tag=target.get("tag"),
            digest=target.get("digest"),
            media_type=target.get("mediaType"),
            actor=(event.get("actor") or {}).get("name"),
            raw=event,
            processed_at=utcnow(),
        )
        session.add(row)
        accepted += 1
        tag = target.get("tag")
        if tag and not tag.startswith("sha256-"):
            tags = pending.setdefault(repository, set())
            if tags is not None:
                tags.add(tag)
        else:
            pending[repository] = None  # a referrer or an untagged manifest: refresh every tag
    await session.commit()
    if key is not None:
        for repository, tags in pending.items():
            background.add_task(indexer, repository, sorted(tags) if tags else None, key)
    return {"accepted": accepted}
