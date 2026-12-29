"""Which token-realm hosts may receive a stored registry credential.

Generic OCI policy:
- the registry host itself, and the host the client dials (`registry-1.docker.io` for Docker Hub);
- a host that shares the registry's registrable domain (last two labels: `auth.docker.io` with `docker.io`);
- a host listed in the credential's non-secret `config.token_realm_hosts`;
- well-known auth hosts for the curated registries (`auth.docker.io` for Docker Hub, `ghcr.io` for GHCR).

A realm that fails this check may still be contacted for an anonymous token, but the username and secret are
never attached. Provider adapters added later declare their own trusted hosts the same way.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.ssrf import connect_host

WELL_KNOWN_REALM_HOSTS = {
    "docker.io": frozenset({"auth.docker.io", "registry-1.docker.io", "docker.io"}),
    "ghcr.io": frozenset({"ghcr.io"}),
}


def registrable_domain(host: str) -> str:
    labels = host.strip().lower().rstrip(".").split(".")
    if len(labels) >= 2:
        return ".".join(labels[-2:])
    return host.strip().lower()


def trusted_realm_hosts(registry_host: str, config: dict | None = None) -> set[str]:
    canonical = canonical_host(registry_host)
    dial = connect_host(canonical)
    hosts = {canonical, dial, *WELL_KNOWN_REALM_HOSTS.get(canonical, ())}
    extra = (config or {}).get("token_realm_hosts") or []
    if isinstance(extra, list):
        hosts.update(str(item).strip().lower() for item in extra if str(item).strip())
    return hosts


def realm_may_receive_credentials(registry_host: str, realm_url: str, config: dict | None = None) -> bool:
    realm_host = (urlsplit(realm_url).hostname or "").lower()
    if not realm_host:
        return False
    trusted = trusted_realm_hosts(registry_host, config)
    if realm_host in trusted:
        return True
    registry_domain = registrable_domain(connect_host(canonical_host(registry_host)))
    return registrable_domain(realm_host) == registry_domain
