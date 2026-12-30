"""Which token-realm hosts may receive a stored registry credential.

Generic OCI policy, after normalising host and port (HTTPS port 443 is the default and is omitted):
- the registry host itself, including an explicit port such as `harbor.example:5000`;
- the host the client dials (`registry-1.docker.io` for Docker Hub);
- well-known auth hosts for the curated registries (`auth.docker.io` for Docker Hub, `ghcr.io` for GHCR);
- a host listed in the credential's non-secret `config.token_realm_hosts`.

Sibling hosts are not trusted just because they share a suffix. `harbor.attacker.co.uk` does not trust
`collector.co.uk`, and `a.github.io` does not trust `b.github.io`. A realm that fails this check may still be
contacted for an anonymous token, but the username and secret are never attached.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.ssrf import connect_host

WELL_KNOWN_REALM_HOSTS = {
    "docker.io": frozenset({"auth.docker.io", "registry-1.docker.io", "docker.io"}),
    "ghcr.io": frozenset({"ghcr.io"}),
}


def normalize_hostport(host: str, port: int | None = None) -> str:
    """Lowercase host[:port]. Port 443 and a missing port are the same HTTPS endpoint."""
    raw = host.strip().lower().rstrip(".")
    if raw.startswith("["):
        return raw
    name, sep, port_text = raw.rpartition(":")
    if sep and port_text.isdigit() and name and ":" not in name:
        raw_port = int(port_text)
        name = name
    else:
        name = raw
        raw_port = port or 443
    if port is not None:
        raw_port = port
    if raw_port == 443:
        return name
    return f"{name}:{raw_port}"


def endpoint_of_url(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if not host:
        return ""
    return normalize_hostport(host, parts.port or 443)


def trusted_realm_hosts(registry_host: str, config: dict | None = None) -> set[str]:
    canonical = canonical_host(registry_host)
    dial = connect_host(canonical)
    hosts = {
        normalize_hostport(canonical),
        normalize_hostport(dial),
        *(normalize_hostport(item) for item in WELL_KNOWN_REALM_HOSTS.get(canonical_host(canonical.split(":")[0]), ())),
    }
    # canonical_host does not strip a port; look up well-known hosts by the bare name too.
    bare = canonical.split(":")[0]
    hosts.update(normalize_hostport(item) for item in WELL_KNOWN_REALM_HOSTS.get(bare, ()))
    extra = (config or {}).get("token_realm_hosts") or []
    if isinstance(extra, list):
        hosts.update(normalize_hostport(str(item)) for item in extra if str(item).strip())
    return hosts


def realm_may_receive_credentials(registry_host: str, realm_url: str, config: dict | None = None) -> bool:
    realm = endpoint_of_url(realm_url)
    if not realm:
        return False
    return realm in trusted_realm_hosts(registry_host, config)


def same_registry_endpoint(registry_host: str, url: str) -> bool:
    """True when url is on the registry host and port the client dials."""
    target = endpoint_of_url(url)
    if not target:
        return False
    dial = normalize_hostport(connect_host(canonical_host(registry_host)))
    return target == dial or target == normalize_hostport(registry_host)
