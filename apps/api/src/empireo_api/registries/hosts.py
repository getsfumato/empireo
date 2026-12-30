"""Which external registry hosts a caller may name, after aliases and the hosted registry are taken out."""

from __future__ import annotations

import re
from dataclasses import dataclass

from empireo_api.registries.ssrf import SsrfRejected, parse_registry_host
from empireo_api.settings import settings

DOCKER_ALIASES = {"registry-1.docker.io", "index.docker.io", "hub.docker.com"}
_ECR_HOST = re.compile(
    r"^(?P<account>\d{12})\."
    r"(?:dkr\.ecr(?:-fips)?|dkr-ecr(?:-fips)?)\."
    r"(?P<region>[a-z0-9-]+)\."
    r"(?:amazonaws\.com(?:\.cn)?|on\.aws)$"
)


@dataclass(frozen=True)
class EcrHost:
    host: str
    account: str
    region: str


def parse_ecr_host(host: str) -> EcrHost | None:
    raw = canonical_host(host).split(":")[0]
    match = _ECR_HOST.fullmatch(raw)
    if not match:
        return None
    return EcrHost(host=raw, account=match.group("account"), region=match.group("region"))


def canonical_host(host: str) -> str:
    h = host.strip().lower()
    if h in DOCKER_ALIASES:
        return "docker.io"
    return h


def hosted_registry(host: str) -> bool:
    raw = settings.registry_host.strip().lower()
    h = host.strip().lower()
    names = {raw, raw.split(":")[0] if not raw.startswith("[") else raw}
    return h in names or canonical_host(h) in names


def allowlisted(host: str) -> bool:
    allowed = {canonical_host(item) for item in settings.external_registry_hosts}
    allowed.update(item.strip().lower() for item in settings.external_registry_hosts)
    h = host.strip().lower()
    return h in allowed or canonical_host(h) in allowed


def host_is_allowed(host: str, provider: str | None = None) -> bool:
    if hosted_registry(host):
        return False
    if allowlisted(host):
        return True
    if parse_ecr_host(host) is not None:
        return True
    if provider == "harbor":
        return True
    return bool(settings.allow_custom_external_registries)


def normalize_external_host(host: str, provider: str | None = None) -> str:
    """Canonical host for storage and credential matching. Raises SsrfRejected or ValueError via parse."""
    canonical = canonical_host(host)
    parse_registry_host(canonical if canonical != "docker.io" else "docker.io")
    if hosted_registry(canonical):
        raise SsrfRejected("hosted_host", "that is the hosted registry")
    if not host_is_allowed(canonical, provider):
        raise SsrfRejected("host_not_allowed", f"{canonical} is not an allowed external registry")
    return canonical
