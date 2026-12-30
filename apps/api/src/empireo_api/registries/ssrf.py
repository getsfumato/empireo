"""SSRF guard for user-supplied registry hosts and Bearer token-realm URLs.

HTTPS only. IP literals, userinfo, and (for registry addresses) query strings and fragments are rejected.
Every DNS answer must be a public unicast address: RFC1918, loopback, link-local, cloud metadata, CGNAT,
multicast and reserved ranges are refused. Connections are pinned to the addresses that passed the check so a
later rebound answer cannot redirect the request onto a private network.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Awaitable, Callable, Sequence
from urllib.parse import urlsplit

from empireo_api.settings import settings

Resolver = Callable[[str, int], Awaitable[Sequence[str]]]

_BLOCKED_NETWORKS = (
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),  # CGNAT
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),  # link-local and cloud metadata
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.18.0.0/15"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::/128"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("fec0::/10"),  # deprecated site-local
    ipaddress.ip_network("ff00::/8"),
    ipaddress.ip_network("2001:db8::/32"),
)


class SsrfRejected(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _normalise_dns_name(host: str) -> str:
    """Lowercase a DNS name and drop a single trailing dot, so ghcr.io. matches ghcr.io."""
    return host.strip().lower().rstrip(".")


def _hosted_names() -> set[str]:
    raw = _normalise_dns_name(settings.registry_host)
    names = {raw}
    if raw.startswith("["):
        end = raw.find("]")
        if end != -1:
            names.add(raw[: end + 1])
            names.add(raw[1:end])
    else:
        names.add(raw.split(":")[0])
    names.update({"localhost", "localhost.localdomain"})
    return {_normalise_dns_name(name) for name in names if name}


def _is_ip_literal(host: str) -> bool:
    candidate = host[1:-1] if host.startswith("[") and host.endswith("]") else host
    try:
        ipaddress.ip_address(candidate)
        return True
    except ValueError:
        return False


def _blocked_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return True
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    if (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
        or not address.is_global
    ):
        return True
    return any(address in network for network in _BLOCKED_NETWORKS)


def resolve_host_sync(host: str, port: int) -> list[str]:
    """Resolve A and AAAA records. Tests replace this to avoid the network."""
    found: list[str] = []
    try:
        answers = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as exc:
        raise SsrfRejected("unreachable", f"{host} did not resolve") from exc
    for answer in answers:
        ip = answer[4][0]
        if ip not in found:
            found.append(ip)
    return found


async def resolve_host(host: str, port: int) -> list[str]:
    """Resolve A and AAAA records. Tests replace this to avoid the network."""
    return await asyncio.to_thread(resolve_host_sync, host, port)


def parse_registry_host(host: str) -> tuple[str, int]:
    """A registry address is a hostname, optionally with a port. No scheme, userinfo, path, query or fragment."""
    raw = host.strip()
    if not raw:
        raise SsrfRejected("ssrf_rejected", "a registry host is required")
    if any(part in raw for part in ("://", "/", "?", "#", "@", "\\", " ")):
        raise SsrfRejected("ssrf_rejected", "a registry host cannot include a scheme, path, query or credentials")
    if raw.startswith("["):
        raise SsrfRejected("ssrf_rejected", "IP literals are not allowed as registry hosts")
    name, sep, port_text = raw.partition(":")
    if not name or name.endswith(".") or ".." in name:
        raise SsrfRejected("ssrf_rejected", "that is not a valid registry hostname")
    if _is_ip_literal(name) or _is_ip_literal(raw):
        raise SsrfRejected("ssrf_rejected", "IP literals are not allowed as registry hosts")
    port = 443
    if sep:
        if not port_text.isdigit() or not (1 <= int(port_text) <= 65535):
            raise SsrfRejected("ssrf_rejected", "that registry port is not valid")
        port = int(port_text)
    lowered = raw.lower()
    hostname = name.lower()
    if lowered in _hosted_names() or hostname in _hosted_names():
        raise SsrfRejected("hosted_host", "that is the hosted registry")
    return hostname, port


def parse_https_url(url: str, *, allow_query: bool) -> tuple[str, int, str]:
    parts = urlsplit(url)
    if parts.scheme.lower() != "https":
        raise SsrfRejected("ssrf_rejected", "only HTTPS registry URLs are allowed")
    if parts.username is not None or parts.password is not None:
        raise SsrfRejected("ssrf_rejected", "registry URLs cannot include credentials")
    if parts.fragment:
        raise SsrfRejected("ssrf_rejected", "registry URLs cannot include a fragment")
    if parts.query and not allow_query:
        raise SsrfRejected("ssrf_rejected", "registry URLs cannot include a query string")
    host = parts.hostname
    if not host:
        raise SsrfRejected("ssrf_rejected", "that URL has no host")
    if _is_ip_literal(host):
        raise SsrfRejected("ssrf_rejected", "IP literals are not allowed as registry hosts")
    port = parts.port or 443
    hostname = _normalise_dns_name(host)
    netloc = _normalise_dns_name(parts.netloc)
    hosted = _hosted_names()
    if hostname in hosted or netloc in hosted or f"{hostname}:{port}" in hosted:
        raise SsrfRejected("hosted_host", "that is the hosted registry")
    return hostname, port, parts.path or "/"


async def resolve_public(host: str, port: int, *, resolver: Resolver | None = None) -> list[str]:
    lookup = resolver or resolve_host
    answers = list(await lookup(host, port))
    if not answers:
        raise SsrfRejected("unreachable", f"{host} did not resolve")
    blocked = [ip for ip in answers if _blocked_ip(ip)]
    if blocked:
        raise SsrfRejected("ssrf_rejected", f"{host} resolved to a blocked address")
    return answers


async def assert_safe_host(host: str, *, resolver: Resolver | None = None) -> tuple[str, int, list[str]]:
    hostname, port = parse_registry_host(host)
    addresses = await resolve_public(hostname, port, resolver=resolver)
    return hostname, port, addresses


async def assert_safe_url(
    url: str, *, allow_query: bool = True, resolver: Resolver | None = None
) -> tuple[str, int, list[str]]:
    hostname, port, _path = parse_https_url(url, allow_query=allow_query)
    addresses = await resolve_public(hostname, port, resolver=resolver)
    return hostname, port, addresses


def resolve_public_sync(host: str, port: int) -> list[str]:
    answers = list(resolve_host_sync(host, port))
    if not answers:
        raise SsrfRejected("unreachable", f"{host} did not resolve")
    blocked = [ip for ip in answers if _blocked_ip(ip)]
    if blocked:
        raise SsrfRejected("ssrf_rejected", f"{host} resolved to a blocked address")
    return answers


def assert_safe_url_sync(url: str, *, allow_query: bool = True) -> tuple[str, int, list[str]]:
    hostname, port, _path = parse_https_url(url, allow_query=allow_query)
    return hostname, port, resolve_public_sync(hostname, port)


def connect_host(repository_host: str) -> str:
    """The hostname a client actually dials. docker.io is an index; the registry is registry-1.docker.io."""
    host = repository_host.strip().lower()
    if host in ("docker.io", "registry-1.docker.io", "index.docker.io", "hub.docker.com"):
        return "registry-1.docker.io"
    return host
