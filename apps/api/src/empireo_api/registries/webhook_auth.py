"""Webhook authentication for BYO registries.

Harbor does not HMAC-sign deliveries: the project webhook policy sends its configured Auth Header verbatim as
`Authorization`. Generic CI and GitHub Actions deliveries use HMAC-SHA256. Secrets are compared in constant time
and never logged.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Mapping

from empireo_api.registries.providers.base import WebhookPushEvent
from empireo_api.registries.providers.oci import ProviderError

HMAC_WINDOW_SECONDS = 300
_EMPIREO_SIG = "x-empireo-signature-256"
_HUB_SIG = "x-hub-signature-256"
_EMPIREO_TS = "x-empireo-timestamp"
_EMPIREO_DELIVERY = "x-empireo-delivery"
_GITHUB_DELIVERY = "x-github-delivery"


def header(headers: Mapping[str, str], name: str) -> str:
    wanted = name.lower()
    for key, value in headers.items():
        if key.lower() == wanted:
            return value
    return ""


def hmac_headers_present(headers: Mapping[str, str]) -> bool:
    return bool(header(headers, _EMPIREO_SIG) or header(headers, _HUB_SIG))


def delivery_id(headers: Mapping[str, str], body: bytes, secret: str = "") -> str:
    """Replay key. Unsigned delivery ids are ignored: only the signed body, and a signed timestamp, count."""
    del secret
    timestamp = header(headers, _EMPIREO_TS).strip()
    if header(headers, _EMPIREO_SIG) and timestamp:
        return hashlib.sha256(timestamp.encode("utf-8") + b"." + body).hexdigest()
    return hashlib.sha256(body).hexdigest()


def hmac_sha256_hex(secret: str, payload: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def verify_hmac(headers: Mapping[str, str], body: bytes, secret: str) -> None:
    if not secret:
        raise ProviderError("webhook_unauthenticated", "webhook secret is missing")
    empireo_sig = header(headers, _EMPIREO_SIG)
    hub_sig = header(headers, _HUB_SIG)
    if empireo_sig:
        timestamp = header(headers, _EMPIREO_TS)
        _check_timestamp(timestamp)
        expected = "sha256=" + hmac_sha256_hex(secret, f"{timestamp}.".encode() + body)
        if not _signature_matches(empireo_sig, expected):
            raise ProviderError("webhook_unauthenticated", "webhook signature failed")
        return
    if hub_sig:
        expected = "sha256=" + hmac_sha256_hex(secret, body)
        if not _signature_matches(hub_sig, expected):
            raise ProviderError("webhook_unauthenticated", "webhook signature failed")
        return
    raise ProviderError("webhook_unauthenticated", "webhook signature is missing")


def hmac_push_events(headers: Mapping[str, str], body: bytes, secret: str) -> list[WebhookPushEvent]:
    """Verify a generic HMAC delivery. The body is a hint: a mismatched repository is ignored, never trusted."""
    verify_hmac(headers, body, secret)
    if not body.strip():
        return [WebhookPushEvent(repository="", tag=None, digest=None)]
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return [WebhookPushEvent(repository="", tag=None, digest=None)]
    if not isinstance(payload, dict):
        return [WebhookPushEvent(repository="", tag=None, digest=None)]
    repository = payload.get("repository")
    if isinstance(repository, dict):
        repository = repository.get("repo_full_name") or repository.get("name")
    if isinstance(repository, str) and repository.strip():
        return [WebhookPushEvent(repository=repository.strip(), tag=None, digest=None)]
    return [WebhookPushEvent(repository="", tag=None, digest=None)]


def _signature_matches(provided: str, expected: str) -> bool:
    offered = provided.strip()
    if not offered.lower().startswith("sha256="):
        return False
    return hmac.compare_digest(offered.lower().encode("ascii"), expected.lower().encode("ascii"))


def _check_timestamp(raw: str) -> None:
    try:
        stamp = int(raw.strip())
    except (TypeError, ValueError) as exc:
        raise ProviderError("webhook_unauthenticated", "webhook timestamp is missing") from exc
    if abs(int(time.time()) - stamp) > HMAC_WINDOW_SECONDS:
        raise ProviderError("webhook_replay", "webhook timestamp is outside the accepted window")
