"""POST /api/webhooks/registry/{brain_id}: Harbor PUSH_ARTIFACT and generic HMAC push notifications.

The payload is a hint. After authentication the worker HEADs the registry through the provider adapter and
reindexes from that result. A webhook never publishes or signs content.
"""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, RegistryCredential, get_session
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.registries.sync import (
    SyncRefused,
    claim_queue_slot,
    decrypt_webhook_secret,
    flood_allowed,
    mark_pending,
    remember_delivery,
    repository_matches,
    verify_incoming,
)
from empireo_api.registries.webhook_auth import delivery_id
from empireo_api.settings import settings

log = logging.getLogger("empireo.webhooks")

router = APIRouter(tags=["hooks"])


_UNAUTHENTICATED = {"code": "webhook_unauthenticated", "message": "webhook authentication failed"}


async def _read_body(request: Request) -> bytes:
    limit = settings.external_webhook_max_bytes
    declared = request.headers.get("content-length")
    if declared:
        try:
            if int(declared) > limit:
                raise HTTPException(413, {"code": "payload_too_large", "message": "webhook body is too large"})
        except ValueError:
            raise HTTPException(400, {"code": "bad_payload", "message": "invalid Content-Length"}) from None
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, {"code": "payload_too_large", "message": "webhook body is too large"})
        chunks.append(chunk)
    return b"".join(chunks)


@router.post("/webhooks/registry/{brain_id}", status_code=202)
async def registry_webhook(
    brain_id: UUID,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> dict[str, int | str]:
    from empireo_api.metrics import bound_provider, record

    body = await _read_body(request)
    brain = await session.get(Brain, brain_id)
    if brain is None or brain.provider != "external" or not brain.webhook_secret_ciphertext:
        record("webhook", "failure", "unknown")
        raise HTTPException(401, _UNAUTHENTICATED)
    try:
        secret = decrypt_webhook_secret(brain)
        await session.commit()
    except SyncRefused as exc:
        record("webhook", "failure", "unknown")
        if exc.code == "credentials_unavailable":
            raise HTTPException(503, {"code": exc.code, "message": "webhook authentication failed"}) from exc
        raise HTTPException(401, _UNAUTHENTICATED) from exc

    headers = {key: value for key, value in request.headers.items()}
    provider_id = "oci"
    if brain.external_credential_id is not None:
        credential = await session.get(RegistryCredential, brain.external_credential_id)
        if credential is not None:
            provider_id = credential.provider or "oci"
    provider_id = bound_provider(provider_id)
    try:
        events = verify_incoming(provider_id, headers, body, secret)
    except ProviderError as exc:
        record("webhook", "failure", provider_id)
        status = 409 if exc.code == "webhook_replay" else 401
        if exc.code == "webhook_invalid":
            status = 400
        if status == 401:
            raise HTTPException(401, _UNAUTHENTICATED) from exc
        raise HTTPException(status, {"code": exc.code, "message": "webhook authentication failed"}) from exc

    if not events:
        record("webhook", "ignored", provider_id)
        return {"accepted": 0, "status": "ignored"}
    if not any(repository_matches(brain, event.repository) for event in events):
        log.info("ignored webhook for brain %s: repository hint did not match", brain.id)
        record("webhook", "ignored", provider_id)
        return {"accepted": 0, "status": "ignored"}

    if not await flood_allowed(str(brain.id)):
        record("webhook", "failure", provider_id)
        raise HTTPException(429, {"code": "rate_limited", "message": "too many webhook deliveries"})

    delivery = delivery_id(headers, body, secret)
    fresh = await remember_delivery(str(brain.id), delivery)
    if fresh is None:
        record("webhook", "failure", provider_id)
        raise HTTPException(503, {"code": "enqueue_failed", "message": "the reindex could not be queued"})
    already_pending = bool(brain.sync_pending)
    # A repeated body is coalesced, never dropped: the webhook only triggers a registry re-check.
    await mark_pending(session, brain)
    queued = await _enqueue(request, brain)
    if not queued:
        record("webhook", "failure", provider_id)
        raise HTTPException(503, {"code": "enqueue_failed", "message": "the reindex could not be queued"})
    record("webhook", "success", provider_id)
    if not fresh or already_pending:
        return {"accepted": 1, "status": "coalesced"}
    return {"accepted": 1, "status": "queued"}


async def _enqueue(request: Request, brain: Brain) -> bool:
    hook = getattr(request.app.state, "external_sync", None)
    if hook is not None:
        await hook(str(brain.id))
        return True
    if not await claim_queue_slot(str(brain.id)):
        return True
    try:
        from empireo_api.jobs import queue_external_sync

        await queue_external_sync(str(brain.id))
        return True
    except Exception:
        from empireo_api.registries.sync import release_queue_slot

        await release_queue_slot(str(brain.id))
        log.warning("could not enqueue external sync for brain %s", brain.id)
        return False
