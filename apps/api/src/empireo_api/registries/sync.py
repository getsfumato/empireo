"""Keep linked external brains fresh: conditional HEAD polling and webhook-triggered reindex.

A webhook is only a trigger. The digest always comes from a HEAD through the RegistryProvider and its
SSRF-guarded transport. Secrets stay encrypted and are never logged.
"""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import host_of
from empireo_api.brains.indexer import IndexLockLost, index_brain
from empireo_api.db import Brain, BrainHead, RegistryCredential
from empireo_api.db.base import utcnow
from empireo_api.locks import lock_held, redis_client
from empireo_api.registries.crypto import CredentialsUnavailable, decrypt, encrypt, needs_rotate, rotate
from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.http import RegistryHttpError
from empireo_api.registries.providers import DecryptedCredential, HeadResult, for_host
from empireo_api.registries.providers import get as get_provider
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.registries.ssrf import SsrfRejected
from empireo_api.registries.webhook_auth import hmac_headers_present
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings

log = logging.getLogger("empireo.sync")

AUTH_BACKOFF_SECONDS = 15 * 60
MAX_BACKOFF_SECONDS = 6 * 60 * 60
QUEUE_KEY = "empireo:syncq:"
FLOOD_KEY = "empireo:whflood:"
REPLAY_KEY = "empireo:whreplay:"
REPLAY_TTL = 10 * 60


class SyncRefused(Exception):
    def __init__(self, code: str, message: str, *, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after


def webhook_url(brain_id: UUID) -> str:
    return f"{settings.public_api_url.rstrip('/')}/webhooks/registry/{brain_id}"


def new_webhook_secret() -> str:
    return secrets.token_urlsafe(32)


async def rotate_webhook_secret(session: AsyncSession, brain: Brain) -> str:
    if brain.provider != "external":
        raise SyncRefused("not_external", "webhook secrets belong to linked external brains")
    secret = new_webhook_secret()
    try:
        brain.webhook_secret_ciphertext = encrypt(secret)
    except CredentialsUnavailable as exc:
        raise SyncRefused("credentials_unavailable", str(exc)) from exc
    await session.commit()
    return secret


async def revoke_webhook_secret(session: AsyncSession, brain: Brain) -> None:
    brain.webhook_secret_ciphertext = None
    await session.commit()


def decrypt_webhook_secret(brain: Brain) -> str:
    blob = brain.webhook_secret_ciphertext
    if not blob:
        raise SyncRefused("webhook_unconfigured", "this brain has no webhook secret")
    try:
        secret = decrypt(blob)
        if needs_rotate(blob):
            brain.webhook_secret_ciphertext = rotate(blob)
        return secret
    except CredentialsUnavailable as exc:
        raise SyncRefused("credentials_unavailable", str(exc)) from exc


def repository_matches(brain: Brain, hinted: str) -> bool:
    """True when a payload repository names this brain. Empty hints are accepted: the body is not authoritative."""
    hint = hinted.strip().lower().strip("/")
    if not hint:
        return True
    full = brain.repository.lower()
    name = full.split("/", 1)[1] if "/" in full else full
    host = full.split("/", 1)[0]
    return hint in {full, name, f"{host}/{name}"}


async def provider_auth_for(session: AsyncSession, brain: Brain):
    """Adapter, reference and delegated auth for one external brain."""
    host = canonical_host(host_of(brain.repository))
    from empireo_api.registries.service import guard_host

    if brain.provider != "external":
        raise SyncRefused("not_external", "only linked external brains are polled")
    from empireo_api.registries.hosts import host_is_allowed

    if not host_is_allowed(host):
        raise SyncRefused("host_not_allowed", f"{host} is not an allowed external registry")
    try:
        await guard_host(host)
    except SsrfRejected as exc:
        raise SyncRefused(exc.code, exc.message) from exc

    stored_provider = "oci"
    cred = None
    credential = None
    if brain.external_credential_id is not None:
        credential = await session.get(RegistryCredential, brain.external_credential_id)
        if credential is not None and credential.host == host:
            stored_provider = credential.provider or "oci"
            try:
                secret = decrypt(credential.token_ciphertext)
                if needs_rotate(credential.token_ciphertext):
                    credential.token_ciphertext = rotate(credential.token_ciphertext)
            except CredentialsUnavailable as exc:
                raise SyncRefused("credentials_unavailable", str(exc)) from exc
            cred = DecryptedCredential(
                username=credential.username,
                secret=secret,
                config=dict(credential.config or {}),
                credential_id=str(credential.id),
                owner_id=str(credential.user_id),
            )
            if credential.status == "auth_failed":
                raise SyncRefused("auth_failed", "the stored registry credential was refused")
    provider = for_host(host) if stored_provider == "oci" else for_host(host, stored_provider)
    ref = provider.normalize_ref(brain.repository)
    try:
        auth = await provider.authenticate(ref, cred, ("pull",))
    except ProviderError as exc:
        raise SyncRefused(exc.code, exc.message, retry_after=exc.retry_after) from exc
    except SsrfRejected as exc:
        raise SyncRefused(exc.code, exc.message) from exc
    except RegistryHttpError as exc:
        raise SyncRefused(exc.code, exc.message) from exc
    return provider, ref, auth


def _validator(head: HeadResult, fallback: str | None) -> str | None:
    return head.etag or head.digest or fallback


def _backoff_seconds(failures: int, *, auth: bool, retry_after: int | None) -> int:
    if retry_after:
        return min(max(retry_after, 1), MAX_BACKOFF_SECONDS)
    base = AUTH_BACKOFF_SECONDS if auth else max(settings.external_poll_interval_seconds, 30)
    delay = base * (2 ** max(failures - 1, 0))
    return min(delay, MAX_BACKOFF_SECONDS)


async def record_sync_failure(
    session: AsyncSession, brain: Brain, code: str, *, retry_after: int | None = None
) -> None:
    brain.poll_failures = int(brain.poll_failures or 0) + 1
    brain.sync_error_code = code[:64]
    auth = code in {"auth_failed", "credentials_unavailable", "webhook_unauthenticated"}
    delay = _backoff_seconds(brain.poll_failures, auth=auth, retry_after=retry_after)
    brain.next_poll_at = utcnow() + timedelta(seconds=delay)
    await session.commit()
    log.info("external sync of %s failed: %s; next poll in %ss", brain.repository, code, delay)


def index_failed(result: Any, default_tag: str | None = None) -> bool:
    """True when the default tag was not indexed. Other tag errors also keep the sync from succeeding."""
    if default_tag and (default_tag in result.errors or (result.errors and default_tag not in result.heads)):
        return True
    if result.errors:
        return True
    return not result.heads and bool(result.errors)


async def record_sync_success(
    session: AsyncSession, brain: Brain, etag: str | None, *, started_at: datetime | None = None
) -> None:
    await session.refresh(brain)
    brain.last_synced_at = utcnow()
    brain.sync_error_code = None
    brain.poll_failures = 0
    requested = brain.sync_requested_at
    if started_at is not None and requested is not None and requested > started_at:
        # A webhook arrived after this run started: keep the trigger and ask for an immediate follow-up.
        brain.sync_pending = True
        brain.next_poll_at = utcnow()
    else:
        brain.sync_pending = False
        interval = settings.external_poll_interval_seconds or 300
        brain.next_poll_at = utcnow() + timedelta(seconds=interval)
    if etag:
        brain.sync_etag = etag[:128]
    await session.commit()


async def indexed_digest(session: AsyncSession, brain: Brain, tag: str) -> str | None:
    head = await session.get(BrainHead, {"brain_id": brain.id, "tag": tag})
    return head.manifest_digest if head is not None else None


async def head_default_tag(session: AsyncSession, brain: Brain) -> HeadResult:
    provider, ref, auth = await provider_auth_for(session, brain)
    etag = brain.sync_etag or await indexed_digest(session, brain, brain.default_tag)
    try:
        return await provider.head_manifest(ref, brain.default_tag, auth, etag)
    except ProviderError:
        raise
    except SsrfRejected as exc:
        raise SyncRefused(exc.code, exc.message) from exc
    except RegistryHttpError as exc:
        raise SyncRefused(exc.code, exc.message) from exc


def _head_error(result: HeadResult) -> tuple[str, int | None] | None:
    if result.status in {200, 304}:
        return None
    if result.status in {401, 403}:
        return "auth_failed", result.retry_after
    if result.status == 429:
        return "rate_limited", result.retry_after
    if result.status == 404:
        return "not_found", result.retry_after
    return "unreachable", result.retry_after


async def _note_sync(session: AsyncSession, brain: Brain, outcome: str) -> None:
    from empireo_api.metrics import provider_for_brain, record

    if outcome == "busy":
        return
    ok = outcome in {"unchanged", "indexed"}
    record("poll", "success" if ok else "failure", await provider_for_brain(session, brain))


async def poll_brain(session: AsyncSession, brain: Brain, key: SigningKey | None) -> str:
    """HEAD the default tag. Reindex only when the manifest changed. Returns a short outcome code."""
    outcome = await _poll_brain(session, brain, key)
    await _note_sync(session, brain, outcome)
    return outcome


async def _poll_brain(session: AsyncSession, brain: Brain, key: SigningKey | None) -> str:
    started_at = utcnow()
    if await lock_held("index", brain.repository):
        return "busy"
    try:
        result = await head_default_tag(session, brain)
    except ProviderError as exc:
        await record_sync_failure(session, brain, exc.code, retry_after=exc.retry_after)
        return exc.code
    except SyncRefused as exc:
        await record_sync_failure(session, brain, exc.code, retry_after=exc.retry_after)
        return exc.code

    error = _head_error(result)
    if error is not None:
        await record_sync_failure(session, brain, error[0], retry_after=error[1])
        return error[0]

    current = await indexed_digest(session, brain, brain.default_tag)
    unchanged = result.status == 304 or (result.digest is not None and result.digest == current)
    await session.refresh(brain)
    if unchanged and not brain.sync_pending:
        await record_sync_success(session, brain, _validator(result, current), started_at=started_at)
        return "unchanged"

    brain.sync_pending = True
    if brain.sync_requested_at is None:
        brain.sync_requested_at = started_at
    await session.commit()
    try:
        indexed = await index_brain(session, brain, key)
    except IndexLockLost:
        return "busy"
    except Exception as exc:  # noqa: BLE001 - recorded, never includes a secret
        code = getattr(exc, "code", None) or "index_failed"
        await record_sync_failure(session, brain, str(code))
        return str(code)
    if index_failed(indexed, brain.default_tag):
        brain.sync_pending = True
        await record_sync_failure(session, brain, "index_failed")
        return "index_failed"
    indexed_default = indexed.heads.get(brain.default_tag)
    etag = indexed_default.manifest_digest if indexed_default is not None else None
    await record_sync_success(session, brain, etag, started_at=started_at)
    return "indexed"


async def reindex_brain(session: AsyncSession, brain: Brain, key: SigningKey | None) -> str:
    """Authoritative re-check used after a webhook: HEAD, then index. Payload digests are ignored."""
    outcome = await _reindex_brain(session, brain, key)
    await _note_sync(session, brain, outcome)
    return outcome


async def _reindex_brain(session: AsyncSession, brain: Brain, key: SigningKey | None) -> str:
    started_at = utcnow()
    if await lock_held("index", brain.repository):
        brain.sync_pending = True
        await session.commit()
        return "busy"
    try:
        result = await head_default_tag(session, brain)
    except (ProviderError, SyncRefused) as exc:
        code = getattr(exc, "code", "unreachable")
        await record_sync_failure(session, brain, code, retry_after=getattr(exc, "retry_after", None))
        return code
    error = _head_error(result)
    if error is not None:
        await record_sync_failure(session, brain, error[0], retry_after=error[1])
        return error[0]
    try:
        indexed = await index_brain(session, brain, key)
    except IndexLockLost:
        brain.sync_pending = True
        await session.commit()
        return "busy"
    except Exception as exc:  # noqa: BLE001
        code = getattr(exc, "code", None) or "index_failed"
        await record_sync_failure(session, brain, str(code))
        return str(code)
    if index_failed(indexed, brain.default_tag):
        brain.sync_pending = True
        await record_sync_failure(session, brain, "index_failed")
        return "index_failed"
    indexed_default = indexed.heads.get(brain.default_tag)
    etag = indexed_default.manifest_digest if indexed_default is not None else None
    await record_sync_success(session, brain, etag, started_at=started_at)
    return "indexed"


async def due_external_brains(session: AsyncSession, limit: int, *, pending_only: bool = False) -> list[Brain]:
    now = utcnow()
    filters = [
        Brain.provider == "external",
        or_(Brain.next_poll_at.is_(None), Brain.next_poll_at <= now),
    ]
    if pending_only:
        filters.append(Brain.sync_pending.is_(True))
    rows = (
        (
            await session.execute(
                select(Brain)
                .where(*filters)
                .order_by(Brain.next_poll_at.asc().nullsfirst(), Brain.created_at.asc())
                .limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)


async def poll_due_brains(session: AsyncSession, key: SigningKey | None) -> int:
    pending_only = settings.external_poll_interval_seconds <= 0
    brains = await due_external_brains(session, settings.external_poll_batch, pending_only=pending_only)
    checked = 0
    for brain in brains:
        await poll_brain(session, brain, key)
        checked += 1
    return checked


async def mark_pending(session: AsyncSession, brain: Brain) -> None:
    now = utcnow()
    brain.sync_pending = True
    brain.sync_requested_at = now
    brain.next_poll_at = now
    await session.commit()


async def claim_queue_slot(brain_id: str) -> bool:
    """True when this caller should enqueue. False means a sync is already queued or running."""
    try:
        client = await redis_client()
        return bool(await client.set(QUEUE_KEY + brain_id, "1", nx=True, ex=120))
    except Exception:
        return True


async def release_queue_slot(brain_id: str) -> None:
    try:
        client = await redis_client()
        await client.delete(QUEUE_KEY + brain_id)
    except Exception:
        return


async def flood_allowed(brain_id: str) -> bool:
    try:
        client = await redis_client()
        key = FLOOD_KEY + brain_id
        count = await client.incr(key)
        if count == 1:
            await client.expire(key, 60)
        return int(count) <= settings.external_webhook_max_per_minute
    except Exception:
        return False


async def remember_delivery(brain_id: str, delivery: str) -> bool | None:
    """True when this delivery is new. False is a replay. None means Redis could not record it."""
    try:
        client = await redis_client()
        return bool(await client.set(REPLAY_KEY + brain_id + ":" + delivery, "1", nx=True, ex=REPLAY_TTL))
    except Exception:
        return None


async def reset_poll_schedule(session: AsyncSession, credential_id: UUID) -> None:
    brains = (await session.execute(select(Brain).where(Brain.external_credential_id == credential_id))).scalars().all()
    for brain in brains:
        brain.next_poll_at = utcnow()
        if brain.sync_error_code in {"auth_failed", "credentials_unavailable"}:
            brain.sync_error_code = None
            brain.poll_failures = 0


def verify_incoming(provider_id: str, headers: dict[str, str], body: bytes, secret: str) -> list[Any]:
    """Harbor Authorization or generic HMAC, chosen from the request, never from an untrusted digest."""
    if provider_id == "harbor" and not hmac_headers_present(headers):
        return get_provider("harbor").verify_webhook(headers, body, secret)
    from empireo_api.registries.providers.oci import OciProvider

    return OciProvider().verify_webhook(headers, body, secret)
