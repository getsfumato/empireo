"""Provider registry. Importing this module registers the generic OCI adapter."""

from __future__ import annotations

from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.providers.base import (
    CapabilityReport,
    DecryptedCredential,
    DelegatedAuth,
    HeadResult,
    NormalizedRef,
    RegistryProvider,
    WebhookPushEvent,
)
from empireo_api.registries.providers.oci import OciProvider

_PROVIDERS: dict[str, RegistryProvider] = {}
_HOST_OWNERS: dict[str, str] = {}


class UnknownProvider(Exception):
    def __init__(self, provider_id: str) -> None:
        super().__init__(provider_id)
        self.provider_id = provider_id


def register(provider: RegistryProvider, *, hosts: tuple[str, ...] = ()) -> None:
    """Install an adapter. `hosts` lets a later adapter claim docker.io or ghcr.io without changing callers."""
    _PROVIDERS[provider.id] = provider
    for host in hosts:
        _HOST_OWNERS[canonical_host(host)] = provider.id


def get(provider_id: str) -> RegistryProvider:
    try:
        return _PROVIDERS[provider_id]
    except KeyError as exc:
        raise UnknownProvider(provider_id) from exc


def for_host(host: str, provider_id: str | None = None) -> RegistryProvider:
    if provider_id:
        return get(provider_id)
    claimed = _HOST_OWNERS.get(canonical_host(host))
    if claimed:
        return get(claimed)
    return get("oci")


def registered() -> tuple[str, ...]:
    return tuple(sorted(_PROVIDERS))


register(OciProvider())

__all__ = [
    "CapabilityReport",
    "DecryptedCredential",
    "DelegatedAuth",
    "HeadResult",
    "NormalizedRef",
    "OciProvider",
    "RegistryProvider",
    "UnknownProvider",
    "WebhookPushEvent",
    "for_host",
    "get",
    "register",
    "registered",
]
