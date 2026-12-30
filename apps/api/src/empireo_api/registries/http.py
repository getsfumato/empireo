"""HTTPS requests to external registries, pinned to addresses the SSRF guard already accepted."""

from __future__ import annotations

import logging
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

from empireo_api.registries.ssrf import SsrfRejected, assert_safe_url, resolve_public

log = logging.getLogger("empireo.registries")

TIMEOUT = 15.0
MAX_REDIRECTS = 3


class RegistryHttpError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _pin_url(url: str, ip: str) -> str:
    parts = urlsplit(url)
    host = f"[{ip}]" if ":" in ip else ip
    netloc = f"{host}:{parts.port}" if parts.port else host
    return urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))


class _PinnedTransport(httpx.AsyncHTTPTransport):
    """Dial the pinned address while keeping SNI and certificate checks on the original hostname."""

    def __init__(self, pins: dict[str, str], **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self._pins = pins

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        hostname = request.url.host
        ip = self._pins.get(hostname or "")
        if ip and hostname:
            original = str(request.url)
            pinned = httpx.URL(_pin_url(original, ip))
            headers = httpx.Headers(request.headers)
            default_port = 443 if request.url.scheme == "https" else 80
            headers["Host"] = (
                hostname if (request.url.port or default_port) == default_port else f"{hostname}:{request.url.port}"
            )
            extensions = dict(request.extensions)
            extensions["sni_hostname"] = hostname
            request = httpx.Request(
                request.method,
                pinned,
                headers=headers,
                stream=request.stream,
                extensions=extensions,
            )
        return await super().handle_async_request(request)


async def request(
    method: str,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    content: bytes | None = None,
    auth: tuple[str, str] | None = None,
    resolver=None,
) -> httpx.Response:
    """One HTTPS request. Redirects are followed only after the next URL passes the SSRF guard.

    Authorization is not forwarded to a different host. Secrets are never logged.
    """
    current = url
    current_headers = dict(headers or {})
    current_auth = auth
    for _ in range(MAX_REDIRECTS + 1):
        hostname, port, _addresses = await assert_safe_url(current, allow_query=True, resolver=resolver)
        addresses = await resolve_public(hostname, port, resolver=resolver)
        pins = {hostname: addresses[0]}
        try:
            async with httpx.AsyncClient(
                transport=_PinnedTransport(pins, verify=True),
                timeout=TIMEOUT,
                follow_redirects=False,
                trust_env=False,
            ) as client:
                response = await client.request(
                    method, current, headers=current_headers, content=content, auth=current_auth
                )
        except SsrfRejected:
            raise
        except httpx.TimeoutException as exc:
            raise RegistryHttpError("unreachable", "the registry did not answer in time") from exc
        except httpx.HTTPError as exc:
            raise RegistryHttpError("unreachable", "the registry could not be reached") from exc
        if response.status_code not in {301, 302, 303, 307, 308}:
            return response
        location = response.headers.get("location")
        if not location:
            return response
        nxt = urljoin(current, location)
        await assert_safe_url(nxt, allow_query=True, resolver=resolver)
        if urlsplit(nxt).hostname != hostname:
            current_headers.pop("Authorization", None)
            current_headers.pop("authorization", None)
            current_auth = None
        current = nxt
        if response.status_code in {302, 303}:
            method = "GET"
            content = None
    raise RegistryHttpError("ssrf_rejected", "the registry redirected too many times")
