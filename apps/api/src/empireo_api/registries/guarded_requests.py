"""A requests session for external structural reads that re-checks SSRF on every hop and pins the address.

ORAS resolves the hostname again when it connects and follows redirects. This wrapper validates the URL,
pins the TCP connection to an address that passed the guard, keeps TLS checks on the original hostname,
refuses automatic redirects, and strips credentials when a redirect leaves the original host. A stored
credential is never attached to a token realm that fails the provider trust policy.
"""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urljoin, urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.connection import HTTPSConnection
from urllib3.connectionpool import HTTPSConnectionPool

from empireo_api.registries.realms import realm_may_receive_credentials
from empireo_api.registries.ssrf import SsrfRejected, assert_safe_url_sync

log = logging.getLogger("empireo.registries")

MAX_REDIRECTS = 3
REDIRECTS = {301, 302, 303, 307, 308}


class GuardedRegistryError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _PinnedHTTPSConnectionPool(HTTPSConnectionPool):
    def __init__(self, host: str, port: int | None = None, *, pinned_ip: str, **kwargs: Any) -> None:
        self._pinned_ip = pinned_ip
        super().__init__(host, port, server_hostname=host, assert_hostname=host, **kwargs)

    def _new_conn(self) -> HTTPSConnection:
        self.num_connections += 1
        return HTTPSConnection(
            host=self._pinned_ip,
            port=self.port,
            timeout=self.timeout.connect_timeout,
            server_hostname=self.host,
            assert_hostname=self.host,
            cert_reqs=self.cert_reqs,
            ca_certs=self.ca_certs,
            ca_cert_dir=self.ca_cert_dir,
        )


def host_header(hostname: str, port: int) -> str:
    return hostname if port == 443 else f"{hostname}:{port}"


class _PinnedAdapter(HTTPAdapter):
    def get_connection_with_tls_context(self, request, verify, proxies=None, cert=None):  # type: ignore[no-untyped-def]
        hostname, port, addresses = assert_safe_url_sync(request.url, allow_query=True)
        return _PinnedHTTPSConnectionPool(
            hostname,
            port,
            pinned_ip=addresses[0],
            cert_reqs="CERT_REQUIRED" if verify else "CERT_NONE",
        )

    def send(self, request, **kwargs):  # type: ignore[no-untyped-def]
        hostname, port, _addresses = assert_safe_url_sync(request.url, allow_query=True)
        # The TCP peer is the pinned IP; the registry still has to see its own name.
        request.headers["Host"] = host_header(hostname, port)
        return super().send(request, **kwargs)


def _has_credentials(headers: dict[str, str], auth: Any) -> bool:
    return bool(auth) or any(key.lower() == "authorization" for key in headers)


def install_guard(session: requests.Session, registry_host: str, config: dict | None = None) -> None:
    """Replace session.request so every external registry call is checked, pinned and redirect-safe."""
    session.trust_env = False
    original = session.request
    session.mount("https://", _PinnedAdapter())

    def guarded(method: str, url: str, **kwargs: Any) -> requests.Response:
        kwargs["allow_redirects"] = False
        headers = dict(kwargs.pop("headers", None) or {})
        current = url
        current_method = method
        for _ in range(MAX_REDIRECTS + 1):
            try:
                hostname, _port, _addresses = assert_safe_url_sync(current, allow_query=True)
            except SsrfRejected as exc:
                raise GuardedRegistryError(exc.code, exc.message) from exc
            if _has_credentials(headers, kwargs.get("auth")) and not realm_may_receive_credentials(
                registry_host, current, config
            ):
                log.info("refused to send a registry credential to untrusted host %s", hostname)
                raise GuardedRegistryError(
                    "untrusted_realm",
                    "the registry named a token host that is not trusted for this credential",
                )
            try:
                response = original(current_method, current, headers=headers, **kwargs)
            except SsrfRejected as exc:
                raise GuardedRegistryError(exc.code, exc.message) from exc
            if response.status_code not in REDIRECTS:
                return response
            location = response.headers.get("Location")
            if not location:
                return response
            nxt = urljoin(current, location)
            try:
                assert_safe_url_sync(nxt, allow_query=True)
            except SsrfRejected as exc:
                raise GuardedRegistryError(exc.code, exc.message) from exc
            if urlsplit(nxt).hostname != hostname:
                headers = {key: value for key, value in headers.items() if key.lower() != "authorization"}
                kwargs = {**kwargs, "auth": None}
            current = nxt
            if response.status_code in {302, 303}:
                current_method = "GET"
                kwargs.pop("data", None)
                kwargs.pop("json", None)
        raise GuardedRegistryError("ssrf_rejected", "the registry redirected too many times")

    session.request = guarded  # type: ignore[method-assign]
