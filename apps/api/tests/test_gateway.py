from types import SimpleNamespace

import httpx
import pytest
from empireo_api.brains.reader.gateway import ranked_search
from empireo_api.registry_token.keys import SigningKey, verify
from empireo_api.settings import settings
from fastapi import HTTPException


@pytest.mark.parametrize("mode", ["success", "timeout", "moved", "unavailable"])
async def test_pinned_search(monkeypatch, mode):
    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "runtime_token", "service")
    key = SigningKey.generate()
    resource = SimpleNamespace(provider="hosted", repository=settings.registry_host + "/alice/example")
    head = SimpleNamespace(tag="v2", manifest_digest="sha256:" + "ab" * 32)

    async def post(self, url, *, json, headers):
        assert url == settings.pinned_search_url
        assert json["brain"] == dict(
            repository=resource.repository, tag=head.tag, expected_manifest_digest=head.manifest_digest
        )
        assert headers["Authorization"] == "Bearer service"
        claims = verify(
            headers["X-Registry-Authorization"].removeprefix("Bearer "),
            key,
            issuer=settings.token_issuer,
            audience=settings.token_service,
        )
        assert claims["access"] == [dict(type="repository", name="alice/example", actions=["pull"])]
        if mode == "timeout":
            raise httpx.ReadTimeout("secret")
        if mode == "unavailable":
            raise httpx.ConnectError("secret")
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "ok": True,
                "data": {
                    "manifest_digest": "other" if mode == "moved" else head.manifest_digest,
                    "evidence": {"matches": []},
                },
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    if mode == "success":
        assert await ranked_search(resource, head, key, text="query") == {"matches": []}
    else:
        with pytest.raises(HTTPException) as caught:
            await ranked_search(resource, head, key, text="query")
        assert caught.value.status_code == {"timeout": 504, "moved": 409, "unavailable": 502}[mode]
        assert "secret" not in str(caught.value.detail)
