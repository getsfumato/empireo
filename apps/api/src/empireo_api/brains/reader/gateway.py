"""Private, opt-in runtime transport. What is sent never writes to a brain: the source is pull-only, and a draft goes to
the brain's own draft repository with a second token."""

import re
import ssl
from typing import Any

import httpx
from fastapi import HTTPException

from empireo_api.registry_token.keys import SigningKey, mint
from empireo_api.settings import DRAFT_SUBJECT, DRAFT_SUFFIX, settings

# the registry tokens of a job ran out before it ended: submitting it again, with new ones, starts it again
CREDENTIAL_EXPIRED = "CREDENTIAL_EXPIRED"


def unavailable() -> HTTPException:
    return HTTPException(503, {"code": "RUNTIME_UNAVAILABLE"})


def misconfigured() -> HTTPException:
    return HTTPException(503, {"code": "RUNTIME_UNAVAILABLE", "retryable": False})


def changed() -> HTTPException:
    return HTTPException(409, {"code": "MANIFEST_CHANGED"})


def invalid_response() -> HTTPException:
    return HTTPException(502, {"code": "RUNTIME_ERROR"})


def check_endpoint(url: str) -> None:
    # no address: the service is not offered here; an address that cannot be used is a fault of this deployment
    if not url:
        raise unavailable()
    if not url.startswith("https://") or not settings.runtime_token:
        raise misconfigured()


# Only expose known public codes. Messages and hints may contain registry details.
_PUBLIC_ERRORS = {
    400: {
        "CONFIG_INVALID",
        "USAGE",
        "QUERY_FAILED",
        "MEMORY_TYPE_INVALID",
        "ACTOR_ID_INVALID",
        "CATALOG_INVALID",
        "BRANCH_NAME_INVALID",
    },
    403: {"DESTINATION_REFUSED", "POLICY_REFUSED"},
    409: {
        "BUSY",
        "SESSION_BUSY",
        "BRAIN_STALE",
        "OCI_TAG_MOVED",
        "PUSH_RACED",
        "DIVERGED",
        "COMMIT_FAILED",
        "RECONCILE_OPEN",
        "RECONCILE_BLOCKED",
        "RECONCILE_FAILED",
        "RESOLUTION_REFUSED",
        "ROLLBACK_REFUSED",
        "BRANCH_EXISTS",
        "BRANCH_UNMERGED",
        "BRANCH_REFUSED",
    },
    410: {"BLOCK_TOMBSTONED"},
    422: {"USAGE", "VALIDATION_REJECTED", "AUTHENTICITY_FAILED", "NO_COMMON_ANCESTOR"},
    502: {"REGISTRY_FAILED"},
    503: {"INSTALL_INTERRUPTED"},
}


def _failure(response: httpx.Response) -> HTTPException:
    status = response.status_code
    body = response.json()
    error = body.get("error")
    if body.get("ok") is not False or not isinstance(error, dict):
        return invalid_response()
    code, retryable = error.get("code"), error.get("retryable")
    if not isinstance(code, str) or not isinstance(retryable, bool):
        return invalid_response()
    if status == 404 and code in {
        "NOT_FOUND",
        "REFERENCE_NOT_FOUND",
        "BLOCK_NOT_FOUND",
        "BRANCH_NOT_FOUND",
        "BRAIN_NOT_FOUND",
    }:
        return HTTPException(404, {"code": "not_found"})
    if status == 409 and code == "MANIFEST_CHANGED":
        return changed()
    if code in _PUBLIC_ERRORS.get(status, ()):
        return HTTPException(status, {"code": code, "retryable": retryable})
    if status == 503:
        return HTTPException(503, {"code": "RUNTIME_UNAVAILABLE", "retryable": retryable})
    return invalid_response()


def registry_authorization(token) -> str:
    """Format a hosted JWT or a provider DelegatedAuth for X-Registry-Authorization. Never logs the value."""
    if hasattr(token, "scheme") and hasattr(token, "value"):
        scheme = "Basic" if str(token.scheme).lower() == "basic" else "Bearer"
        value = token.value
        if not isinstance(value, str) or not value or any(character.isspace() for character in value):
            raise misconfigured()
        return f"{scheme} {value}"
    if not isinstance(token, str) or not token:
        raise misconfigured()
    return f"Bearer {token}"


async def _exchange(url: str, payload=None, token=None, *, output_token=None, submission_id=None) -> dict[str, Any]:
    check_endpoint(url)
    headers = {"Authorization": f"Bearer {settings.runtime_token}"}
    if submission_id is not None:
        headers["Idempotency-Key"] = str(submission_id)
    if token:
        headers["X-Registry-Authorization"] = registry_authorization(token)
    if output_token:
        headers["X-Registry-Output-Authorization"] = registry_authorization(output_token)
    try:
        tls = ssl.create_default_context(cafile=settings.runtime_ca_file) if settings.runtime_ca_file else True
        async with httpx.AsyncClient(verify=tls, timeout=15, follow_redirects=False, trust_env=False) as client:
            if payload is None:
                response = await client.get(url, headers=headers)
            else:
                response = await client.post(url, json=payload, headers=headers)
        if not response.is_success:
            raise _failure(response)
        result = response.json()
        if result.get("ok") is not True or not isinstance(result.get("data"), dict):
            raise invalid_response()
        return result["data"]
    except httpx.TimeoutException:
        raise HTTPException(504, {"code": "RUNTIME_TIMEOUT"}) from None
    except (OSError, httpx.HTTPError, ValueError, AttributeError, TypeError):
        raise invalid_response() from None


def _hosted_name(repository: str) -> str:
    host, _, name = repository.partition("/")
    if host != settings.registry_host or not name:
        raise unavailable()
    return name


def _registry_token(key: SigningKey, repository: str, actions: list[str], *, draft: bool) -> str:
    return mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject=DRAFT_SUBJECT if draft else "empireo/reader",
        access=[{"type": "repository", "name": _hosted_name(repository), "actions": actions}],
        ttl_seconds=settings.draft_token_ttl_seconds if draft else settings.token_ttl_seconds,
    ).token


async def submit(url, resource, head, key, parameters, *, output=None, submission_id=None, registry_auth=None):
    """`output` is the repository a job publishes to. Without it nothing can be written anywhere."""
    check_endpoint(url)
    draft = output is not None
    if draft:
        if key is None:
            raise misconfigured()
        if output == resource.repository:
            raise misconfigured()
        if output.partition("/")[0] != settings.registry_host:
            raise misconfigured()
        if resource.provider == "hosted":
            token = _registry_token(key, resource.repository, ["pull"], draft=True)
            target = dict(repository=resource.repository, tag=head.tag, expected_manifest_digest=head.manifest_digest)
        else:
            if not settings.external_runtime_enabled:
                raise unavailable()
            # External credentials stay in the API. The worker pulls the mirrored head from Empireo.
            source = output[: -len(DRAFT_SUFFIX)] if output.endswith(DRAFT_SUFFIX) else ""
            if not source or source == output:
                raise misconfigured()
            token = _registry_token(key, source, ["pull"], draft=True)
            target = dict(repository=source, tag=head.tag, expected_manifest_digest=head.manifest_digest)
        body = {**parameters, "brain": target}
        # pull as well: a worker that takes over looks for what the one before it may have published
        output_token = _registry_token(key, output, ["pull", "push"], draft=True)
        body["output"] = {"repository": output}
        return await _exchange(url, body, token, output_token=output_token, submission_id=submission_id)
    if resource.provider == "hosted":
        if key is None:
            raise misconfigured()
        token = _registry_token(key, resource.repository, ["pull"], draft=False)
        target = dict(repository=resource.repository, tag=head.tag, expected_manifest_digest=head.manifest_digest)
        return await _exchange(url, {**parameters, "brain": target}, token, submission_id=submission_id)
    if not settings.external_runtime_enabled:
        raise unavailable()
    if registry_auth is None:
        raise unavailable()
    target = dict(
        repository=_external_runtime_repository(resource.repository),
        tag=head.tag,
        expected_manifest_digest=head.manifest_digest,
    )
    return await _exchange(url, {**parameters, "brain": target}, registry_auth, submission_id=submission_id)


def _external_runtime_repository(repository: str) -> str:
    from empireo_api.brains.clients import host_of
    from empireo_api.registries.hosts import canonical_host
    from empireo_api.registries.providers import for_host

    host = canonical_host(host_of(repository))
    ref = for_host(host).normalize_ref(repository)
    return f"{ref.connect_host}/{ref.name}"


async def _query(url, resource, head, key, parameters, *, registry_auth=None):
    # The server selects an operator-approved profile from the verified snapshot.
    payload = {**parameters, "config": {"embedding": {}}}
    if registry_auth is None:
        data = await submit(url, resource, head, key, payload)
    else:
        data = await submit(url, resource, head, key, payload, registry_auth=registry_auth)
    digest = data.get("manifest_digest")
    if not isinstance(digest, str) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
        raise invalid_response()
    if digest != head.manifest_digest:
        raise changed()
    return data


async def ranked_search(resource, head, key, *, registry_auth=None, **parameters):
    data = await _query(settings.pinned_search_url, resource, head, key, parameters, registry_auth=registry_auth)
    evidence = data.get("evidence")
    if not isinstance(evidence, dict) or not isinstance(evidence.get("matches"), list):
        raise invalid_response()
    model = data.get("embedding")
    if not isinstance(model, dict) or not isinstance(model.get("semantic"), bool):
        raise invalid_response()
    for field in ("declared", "effective"):
        if not isinstance(model.get(field), list) or not all(isinstance(v, str) for v in model[field]):
            raise invalid_response()
    # Do not expose arbitrary upstream warning strings or endpoint configuration.
    warnings = []
    if model["declared"] and set(model["declared"]) != set(model["effective"]):
        warnings.append("EMBEDDING_MISMATCH")
    if not model["semantic"]:
        warnings.append("SEMANTIC_RANKING_UNAVAILABLE")
    return {
        **evidence,
        "warnings": warnings,
        "manifest_digest": head.manifest_digest,
        "embedding": {field: model[field] for field in ("declared", "effective", "semantic")},
    }


async def explain(resource, head, key, *, registry_auth=None, **parameters):
    data = await _query(settings.pinned_explain_url, resource, head, key, parameters, registry_auth=registry_auth)
    plan = data.get("explanation")
    if not isinstance(plan, dict) or not isinstance(plan.get("chosen"), dict):
        raise invalid_response()
    operators = plan["chosen"].get("operators")
    degradations = plan.get("degradations")
    if (
        not isinstance(operators, list)
        or not operators
        or not all(isinstance(op, dict) and isinstance(op.get("op"), str) for op in operators)
    ):
        raise invalid_response()
    if not isinstance(degradations, list) or not all(
        isinstance(item, dict) and isinstance(item.get("kind"), str) for item in degradations
    ):
        raise invalid_response()
    warnings = ["PLAN_DEGRADED"] if plan.get("degradations") else []
    return {"explanation": plan, "manifest_digest": head.manifest_digest, "warnings": warnings}


def _pages(result) -> dict[str, dict[str, int]]:
    """How much of the documents was read. An older runtime does not say, and text has no pages."""
    pages = result.get("pages") if isinstance(result, dict) else None
    if not isinstance(pages, dict):
        return {}
    counts = {key: pages.get(key) for key in ("total", "unread", "read")}
    if not all(type(count) is int and count >= 0 for count in counts.values()):
        raise invalid_response()
    return {"pages": counts} if counts["total"] else {}


async def draft_status(job, repository: str | None):
    check_endpoint(settings.pinned_draft_url)
    data = await _exchange(f"{settings.pinned_draft_url.rstrip('/')}/{job.upstream_id.hex}")
    if data.get("job_id") != job.upstream_id.hex:
        raise invalid_response()
    state = data.get("status")
    if state not in ("queued", "running", "completed", "failed", "partial"):
        raise invalid_response()
    error = data.get("error")
    if isinstance(error, dict) and error.get("code") == "MANIFEST_CHANGED":
        raise changed()
    if state in ("completed", "partial"):
        result = data.get("result")
        source = result.get("input") if isinstance(result, dict) else None
        if not isinstance(source, dict) or source.get("manifest_digest") != job.manifest_digest:
            raise changed()
        output = result.get("output")
        if output is not None or result.get("changed") is True:
            if not repository or not isinstance(output, dict) or result.get("changed") is not True:
                raise invalid_response()
            digest = output.get("digest")
            if (
                output.get("repository") != repository
                or output.get("tag") != f"ingest-{job.upstream_id.hex}"
                or not isinstance(digest, str)
                or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
            ):
                raise invalid_response()
            # A partial result can have an artifact, but cannot be submitted for signing.
            if state == "completed":
                return {"job_id": job.id, "status": state, "draft_digest": digest, **_pages(result)}
    if state == "failed" and isinstance(error, dict) and error.get("code") == CREDENTIAL_EXPIRED:
        return {"job_id": job.id, "status": state, "error": {"code": CREDENTIAL_EXPIRED, "retryable": True}}
    return {
        "job_id": job.id,
        "status": state,
        **(_pages(data.get("result")) if state in ("completed", "partial") else {}),
    }
