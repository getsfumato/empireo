"""Optional hosted search. Only configure a service enforcing manifest pins."""

import httpx
from fastapi import HTTPException

from empireo_api.registry_token.keys import mint
from empireo_api.settings import settings


async def ranked_search(resource, head, key, **parameters):
    url = settings.pinned_search_url
    if (
        not url.startswith("https://")
        or not settings.runtime_token
        or key is None
        or resource.provider != "hosted"
        or not resource.repository.startswith(settings.registry_host + "/")
    ):
        raise HTTPException(503, {"code": "RUNTIME_UNAVAILABLE"})
    token = mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject="empireo/reader",
        access=[{"type": "repository", "name": resource.repository.split("/", 1)[1], "actions": ["pull"]}],
        ttl_seconds=min(120, settings.token_ttl_seconds),
    ).token
    target = dict(repository=resource.repository, tag=head.tag, expected_manifest_digest=head.manifest_digest)
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as client:
            response = await client.post(
                url,
                json={"brain": target, **parameters},
                headers={
                    "Authorization": f"Bearer {settings.runtime_token}",
                    "X-Registry-Authorization": f"Bearer {token}",
                },
            )
        if response.status_code == 409:
            raise HTTPException(409, {"code": "MANIFEST_CHANGED"})
        response.raise_for_status()
        result = response.json()
        if result.get("ok") is not True:
            raise ValueError
        data = result["data"]
        if data["manifest_digest"] != head.manifest_digest:
            raise HTTPException(409, {"code": "MANIFEST_CHANGED"})
        if not isinstance(data["evidence"], dict):
            raise ValueError
        return data["evidence"]
    except httpx.TimeoutException:
        raise HTTPException(504, {"code": "RUNTIME_TIMEOUT"}) from None
    except (httpx.HTTPError, ValueError, KeyError, AttributeError, TypeError):
        raise HTTPException(502, {"code": "RUNTIME_ERROR"}) from None
