"""Provider registry. Importing this module registers the generic OCI adapter."""

from __future__ import annotations

from collections.abc import Callable

from empireo_api.registries.hosts import canonical_host, parse_ecr_host
from empireo_api.registries.providers.base import (
    CapabilityReport,
    DecryptedCredential,
    DelegatedAuth,
    HeadResult,
    NormalizedRef,
    RegistryProvider,
    WebhookPushEvent,
)
from empireo_api.registries.providers.dockerhub import DockerHubProvider
from empireo_api.registries.providers.ecr import EcrProvider
from empireo_api.registries.providers.ghcr import GhcrProvider
from empireo_api.registries.providers.harbor import HarborProvider
from empireo_api.registries.providers.oci import OciProvider

_PROVIDERS: dict[str, RegistryProvider] = {}
_HOST_OWNERS: dict[str, str] = {}
_HOST_MATCHERS: list[tuple[Callable[[str], bool], str]] = []


class UnknownProvider(Exception):
    def __init__(self, provider_id: str) -> None:
        super().__init__(provider_id)
        self.provider_id = provider_id


def register(
    provider: RegistryProvider,
    *,
    hosts: tuple[str, ...] = (),
    match: Callable[[str], bool] | None = None,
) -> None:
    """Install an adapter. `hosts` lets a later adapter claim docker.io or ghcr.io without changing callers."""
    _PROVIDERS[provider.id] = provider
    for host in hosts:
        _HOST_OWNERS[canonical_host(host)] = provider.id
    if match is not None:
        _HOST_MATCHERS.append((match, provider.id))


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
    for matcher, provider_id in _HOST_MATCHERS:
        if matcher(host):
            return get(provider_id)
    return get("oci")


def registered() -> tuple[str, ...]:
    return tuple(sorted(_PROVIDERS))


register(OciProvider())
register(HarborProvider())
register(DockerHubProvider(), hosts=("docker.io",))
register(GhcrProvider(), hosts=("ghcr.io",))
register(EcrProvider(), match=lambda host: parse_ecr_host(host) is not None)

__all__ = [
    "CapabilityReport",
    "DecryptedCredential",
    "DelegatedAuth",
    "DockerHubProvider",
    "EcrProvider",
    "GhcrProvider",
    "HarborProvider",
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
