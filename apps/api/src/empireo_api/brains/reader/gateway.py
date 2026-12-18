"""Private, opt-in runtime transport. Registry credentials are always pull-only."""

from typing import Any

import httpx
from fastapi import HTTPException

from empireo_api.registry_token.keys import mint
from empireo_api.settings import settings


def unavailable() -> HTTPException:
    return HTTPException(503, {"code": "RUNTIME_UNAVAILABLE"})


def changed() -> HTTPException:
    return HTTPException(409, {"code": "MANIFEST_CHANGED"})


def invalid_response() -> HTTPException:
    return HTTPException(502, {"code": "RUNTIME_ERROR"})


def check_endpoint(url: str) -> None:
    if not url.startswith("https://") or not settings.runtime_token:
        raise unavailable()


async def _exchange(url: str, payload=None, token=None, *, submission_id=None) -> dict[str, Any]:
    check_endpoint(url)
    headers = {"Authorization": f"Bearer {settings.runtime_token}"}
    if submission_id is not None:
        headers["Idempotency-Key"] = str(submission_id)
    if token:
        headers["X-Registry-Authorization"] = f"Bearer {token}"
    try:
        async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as client:
            if payload is None:
                response = await client.get(url, headers=headers)
            else:
                response = await client.post(url, json=payload, headers=headers)
        if response.status_code == 409:
            raise changed()
        if response.status_code == 404 and payload is None:
            raise HTTPException(404, {"code": "not_found"})
        response.raise_for_status()
        result = response.json()
        if result.get("ok") is not True or not isinstance(result.get("data"), dict):
            raise invalid_response()
        return result["data"]
    except httpx.TimeoutException:
        raise HTTPException(504, {"code": "RUNTIME_TIMEOUT"}) from None
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        raise invalid_response() from None


async def submit(url, resource, head, key, parameters, *, submission_id=None):
    check_endpoint(url)
    if key is None or resource.provider != "hosted" or not resource.repository.startswith(settings.registry_host + "/"):
        raise unavailable()
    token = mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject="empireo/reader",
        access=[{"type": "repository", "name": resource.repository.split("/", 1)[1], "actions": ["pull"]}],
        ttl_seconds=min(120, settings.token_ttl_seconds),
    ).token
    target = dict(repository=resource.repository, tag=head.tag, expected_manifest_digest=head.manifest_digest)
    return await _exchange(url, {**parameters, "brain": target}, token, submission_id=submission_id)


async def ranked_search(resource, head, key, **parameters):
    data = await submit(settings.pinned_search_url, resource, head, key, parameters)
    if data.get("manifest_digest") != head.manifest_digest:
        raise changed()
    if not isinstance(data.get("evidence"), dict):
        raise invalid_response()
    return data["evidence"]


async def draft_status(job):
    check_endpoint(settings.pinned_draft_url)
    data = await _exchange(f"{settings.pinned_draft_url.rstrip('/')}/{job.upstream_id.hex}")
    if data.get("job_id") != job.upstream_id.hex:
        raise invalid_response()
    state = data.get("status")
    if state not in ("queued", "running", "completed", "failed", "partial"):
        raise invalid_response()
    if state in ("completed", "partial"):
        result = data.get("result")
        source = result.get("input") if isinstance(result, dict) else None
        if not isinstance(source, dict) or source.get("manifest_digest") != job.manifest_digest:
            raise changed()
    error = data.get("error")
    if isinstance(error, dict) and error.get("code") == "MANIFEST_CHANGED":
        raise changed()
    return {"job_id": job.id, "status": state}
