"""Harbor adapter: custom HTTPS hosts, project robot accounts, /service/token, PUSH_ARTIFACT webhooks.

Harbor speaks Distribution token auth. An unauthenticated /v2/ returns
`Bearer realm="https://<harbor>/service/token",service="harbor-registry"`. The client exchanges the robot
username (`<prefix><project>+<name>`, prefix often `robot$`) and secret for a short-lived Bearer token.
Harbor does not HMAC-sign webhooks: the policy auth header is sent verbatim as `Authorization`.
"""

from __future__ import annotations

import hmac
import json
from collections.abc import Mapping
from typing import Any

from empireo_api.registries.hosts import canonical_host, parse_ecr_host
from empireo_api.registries.providers.base import WebhookPushEvent
from empireo_api.registries.providers.oci import OciProvider, ProviderError

_CURATED_HOSTS = {"docker.io", "ghcr.io"}


class HarborProvider(OciProvider):
    id = "harbor"
    supports_custom_host = True
    supports_if_match_tag = False

    def validate_config(self, host: str, config: dict[str, Any]) -> None:
        canonical = canonical_host(host)
        if canonical in _CURATED_HOSTS or parse_ecr_host(canonical) is not None:
            raise ProviderError("bad_config", "Harbor credentials need the Harbor registry hostname")
        super().validate_config(host, config)

    def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> list[WebhookPushEvent]:
        if not secret:
            raise ProviderError("webhook_unauthenticated", "Harbor webhook secret is missing")
        provided = _header(headers, "authorization")
        if not provided or not _authorization_matches(provided, secret):
            raise ProviderError("webhook_unauthenticated", "Harbor webhook authorization failed")
        try:
            payload = json.loads(body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("webhook_invalid", "Harbor webhook body is not JSON") from exc
        if not isinstance(payload, dict):
            raise ProviderError("webhook_invalid", "Harbor webhook body is not an object")
        event_type, data = _event_payload(payload)
        if event_type not in {"PUSH_ARTIFACT", "harbor.artifact.pushed"}:
            return []
        repository = _repository_name(data)
        if not repository:
            raise ProviderError("webhook_invalid", "Harbor webhook is missing the repository")
        events: list[WebhookPushEvent] = []
        resources = data.get("resources") if isinstance(data, dict) else None
        if not isinstance(resources, list) or not resources:
            raise ProviderError("webhook_invalid", "Harbor PUSH_ARTIFACT webhook has no resources")
        for item in resources:
            if not isinstance(item, dict):
                continue
            digest = item.get("digest") if isinstance(item.get("digest"), str) else None
            tag = item.get("tag") if isinstance(item.get("tag"), str) else None
            events.append(WebhookPushEvent(repository=repository, tag=tag, digest=digest))
        if not events:
            raise ProviderError("webhook_invalid", "Harbor PUSH_ARTIFACT webhook has no usable resources")
        return events


def _header(headers: Mapping[str, str], name: str) -> str:
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return ""


def _authorization_matches(provided: str, secret: str) -> bool:
    candidates = [secret]
    if not secret.lower().startswith("bearer "):
        candidates.append(f"Bearer {secret}")
    offered = provided.encode("utf-8")
    return any(hmac.compare_digest(offered, candidate.encode("utf-8")) for candidate in candidates)


def _event_payload(payload: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    event_type = str(payload.get("type") or "")
    if event_type == "harbor.artifact.pushed":
        data = payload.get("data")
        return event_type, data if isinstance(data, dict) else {}
    data = payload.get("event_data")
    return event_type, data if isinstance(data, dict) else {}


def _repository_name(data: dict[str, Any]) -> str:
    repository = data.get("repository")
    if not isinstance(repository, dict):
        return ""
    full = repository.get("repo_full_name")
    if isinstance(full, str) and full.strip():
        return full.strip()
    namespace = repository.get("namespace")
    name = repository.get("name")
    if isinstance(namespace, str) and isinstance(name, str) and namespace and name:
        return f"{namespace}/{name}"
    return ""
