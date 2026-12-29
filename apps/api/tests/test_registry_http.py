"""The pinned client is exercised directly: the API tests stub http.request."""

from __future__ import annotations

import httpx
import pytest
from empireo_api.registries import http
from empireo_api.registries.http import RegistryHttpError
from empireo_api.registries.ssrf import SsrfRejected


@pytest.fixture
def real_http(monkeypatch):
    monkeypatch.setattr(http, "request", http._unpatched_request)


async def _public(host: str, port: int) -> list[str]:
    if host in {"127.0.0.1", "localhost"}:
        return ["127.0.0.1"]
    if host == "private.example":
        return ["10.0.0.8"]
    return ["1.1.1.1"]


async def test_redirect_to_private_host_is_rejected(real_http, monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://private.example/secret"}, request=request)

    monkeypatch.setattr(http, "_PinnedTransport", lambda pins, **kw: httpx.MockTransport(handler))
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host", _public)
    with pytest.raises(SsrfRejected):
        await http.request("GET", "https://registry.example/v2/", resolver=_public)


async def test_redirect_to_http_is_rejected(real_http, monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "http://registry.example/v2/"}, request=request)

    monkeypatch.setattr(http, "_PinnedTransport", lambda pins, **kw: httpx.MockTransport(handler))
    with pytest.raises(SsrfRejected):
        await http.request("GET", "https://registry.example/v2/", resolver=_public)


async def test_cross_host_redirect_strips_authorization(real_http, monkeypatch):
    seen: list[str | None] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        if request.url.host == "registry.example":
            return httpx.Response(302, headers={"Location": "https://cdn.example/v2/"}, request=request)
        return httpx.Response(200, request=request)

    monkeypatch.setattr(http, "_PinnedTransport", lambda pins, **kw: httpx.MockTransport(handler))
    response = await http.request(
        "GET",
        "https://registry.example/v2/",
        headers={"Authorization": "Bearer secret-token"},
        resolver=_public,
    )
    assert response.status_code == 200
    assert seen[0] == "Bearer secret-token"
    assert seen[1] is None


async def test_too_many_redirects(real_http, monkeypatch):
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(302, headers={"Location": "https://registry.example/next"}, request=request)

    monkeypatch.setattr(http, "_PinnedTransport", lambda pins, **kw: httpx.MockTransport(handler))
    with pytest.raises(RegistryHttpError) as caught:
        await http.request("GET", "https://registry.example/v2/", resolver=_public)
    assert caught.value.code == "ssrf_rejected"


async def test_request_pins_the_validated_address(real_http, monkeypatch):
    pins_seen: list[dict[str, str]] = []

    class RecordingTransport(httpx.MockTransport):
        def __init__(self, pins, **kwargs):
            pins_seen.append(dict(pins))
            super().__init__(lambda request: httpx.Response(200, request=request))

    monkeypatch.setattr(http, "_PinnedTransport", RecordingTransport)
    response = await http.request("GET", "https://registry.example/v2/", resolver=_public)
    assert response.status_code == 200
    assert pins_seen == [{"registry.example": "1.1.1.1"}]
