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
        assert json["config"] == {"embedding": {}}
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
                    "manifest_digest": "sha256:" + "cd" * 32 if mode == "moved" else head.manifest_digest,
                    "evidence": {"matches": []},
                    "embedding": {"declared": ["a"], "effective": ["b"], "semantic": False},
                },
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    if mode == "success":
        assert await ranked_search(resource, head, key, text="query") == {
            "matches": [],
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": ["a"], "effective": ["b"], "semantic": False},
            "warnings": ["EMBEDDING_MISMATCH", "SEMANTIC_RANKING_UNAVAILABLE"],
        }
    else:
        with pytest.raises(HTTPException) as caught:
            await ranked_search(resource, head, key, text="query")
        assert caught.value.status_code == {"timeout": 504, "moved": 409, "unavailable": 502}[mode]
        assert "secret" not in str(caught.value.detail)


@pytest.mark.parametrize("scheme,value", [("Bearer", "pull-token"), ("Basic", "QVdTOnRlbXA=")])
async def test_external_search_forwards_delegated_auth(monkeypatch, scheme, value):
    from empireo_api.registries.providers import DelegatedAuth

    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "runtime_token", "service")
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    resource = SimpleNamespace(provider="external", repository="ghcr.io/acme/brain")
    head = SimpleNamespace(tag="latest", manifest_digest="sha256:" + "ab" * 32)
    seen = {}

    async def post(self, url, *, json, headers):
        seen["headers"] = headers
        seen["brain"] = json["brain"]
        return httpx.Response(
            200,
            request=httpx.Request("POST", url),
            json={
                "ok": True,
                "data": {
                    "manifest_digest": head.manifest_digest,
                    "evidence": {"matches": []},
                    "embedding": {"declared": [], "effective": [], "semantic": True},
                },
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    result = await ranked_search(
        resource, head, None, registry_auth=DelegatedAuth(scheme=scheme, value=value), text="query"
    )
    assert result["manifest_digest"] == head.manifest_digest
    assert seen["headers"]["X-Registry-Authorization"] == f"{scheme} {value}"
    assert seen["brain"]["expected_manifest_digest"] == head.manifest_digest
    assert seen["brain"]["repository"] == "ghcr.io/acme/brain"
    assert "service" not in value


async def test_external_search_stays_gated(monkeypatch):
    from empireo_api.brains.reader.gateway import submit
    from empireo_api.registries.providers import DelegatedAuth

    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "runtime_token", "service")
    monkeypatch.setattr(settings, "external_runtime_enabled", False)
    resource = SimpleNamespace(provider="external", repository="ghcr.io/acme/brain")
    head = SimpleNamespace(tag="latest", manifest_digest="sha256:" + "ab" * 32)
    with pytest.raises(HTTPException) as caught:
        await submit(
            settings.pinned_search_url,
            resource,
            head,
            None,
            {},
            registry_auth=DelegatedAuth(scheme="Bearer", value="pull-token"),
        )
    assert caught.value.status_code == 503
    assert caught.value.detail == {"code": "RUNTIME_UNAVAILABLE"}


async def test_external_ingestion_sends_pull_only_source_credentials(monkeypatch):
    from empireo_api.brains.reader.gateway import submit
    from empireo_api.registries.providers import DelegatedAuth

    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "service")
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    resource = SimpleNamespace(provider="external", repository="ghcr.io/acme/brain")
    head = SimpleNamespace(tag="latest", manifest_digest="sha256:" + "ab" * 32)
    seen = {}

    async def exchange(url, payload=None, token=None, *, output_token=None, submission_id=None):
        seen["token"] = token
        seen["output"] = output_token
        seen["payload"] = payload
        return {"job_id": "ab" * 16}

    monkeypatch.setattr("empireo_api.brains.reader.gateway._exchange", exchange)
    key = SigningKey.generate()
    output = settings.registry_host + "/alice/facultad-brain-draft"
    await submit(
        settings.pinned_draft_url,
        resource,
        head,
        key,
        {},
        output=output,
        registry_auth=DelegatedAuth(scheme="Bearer", value="pull-token"),
    )
    source = verify(
        seen["token"],
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
    )
    assert source["access"] == [{"type": "repository", "name": "alice/facultad-brain", "actions": ["pull"]}]
    claims = verify(
        seen["output"],
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
    )
    assert claims["access"] == [
        {"type": "repository", "name": "alice/facultad-brain-draft", "actions": ["pull", "push"]}
    ]
    assert seen["payload"]["brain"]["repository"] == settings.registry_host + "/alice/facultad-brain"
    assert seen["payload"]["output"] == {"repository": output}
    assert "ghcr.io" not in str(seen["payload"])


@pytest.mark.parametrize("state", ["failed", "completed", "partial"])
async def test_draft_rejects_moved_input(monkeypatch, state):
    from uuid import uuid4

    from empireo_api.brains.reader import gateway

    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "service")
    job = SimpleNamespace(id=uuid4(), upstream_id=uuid4(), manifest_digest="sha256:" + "ab" * 32)

    async def fetch(url):
        data = {"status": state, "job_id": job.upstream_id.hex}
        if state == "failed":
            data["error"] = {"code": "MANIFEST_CHANGED"}
        else:
            data["result"] = {"input": {"manifest_digest": "sha256:" + "cd" * 32}}
        return data

    monkeypatch.setattr(gateway, "_exchange", fetch)
    with pytest.raises(HTTPException) as error:
        await gateway.draft_status(job, None)
    assert error.value.status_code == 409
    assert error.value.detail == {"code": "MANIFEST_CHANGED"}


@pytest.mark.parametrize(
    "status,code,retryable,expected",
    [
        (409, "MANIFEST_CHANGED", True, (409, {"code": "MANIFEST_CHANGED"})),
        *(
            (409, code, True, (409, {"code": code, "retryable": True}))
            for code in ("BUSY", "PUSH_RACED", "DIVERGED", "COMMIT_FAILED", "OCI_TAG_MOVED")
        ),
        (503, "INSTALL_INTERRUPTED", True, (503, {"code": "INSTALL_INTERRUPTED", "retryable": True})),
        (503, "secret", False, (503, {"code": "RUNTIME_UNAVAILABLE", "retryable": False})),
        (403, "DESTINATION_REFUSED", False, (403, {"code": "DESTINATION_REFUSED", "retryable": False})),
        (400, "USAGE", False, (400, {"code": "USAGE", "retryable": False})),
        (422, "USAGE", False, (422, {"code": "USAGE", "retryable": False})),
        (409, "secret", True, (502, {"code": "RUNTIME_ERROR"})),
        (400, "MANIFEST_CHANGED", False, (502, {"code": "RUNTIME_ERROR"})),
        (409, "BUSY", "secret", (502, {"code": "RUNTIME_ERROR"})),
        (400, "CONFIG_INVALID", False, (400, {"code": "CONFIG_INVALID", "retryable": False})),
        (404, "BUSY", True, (502, {"code": "RUNTIME_ERROR"})),
        (404, None, False, (502, {"code": "RUNTIME_ERROR"})),
        (404, "NOT_FOUND", False, (404, {"code": "not_found"})),
        (404, "REFERENCE_NOT_FOUND", False, (404, {"code": "not_found"})),
    ],
)
async def test_runtime_failure(monkeypatch, status, code, retryable, expected):
    from empireo_api.brains.reader import gateway

    monkeypatch.setattr(settings, "runtime_token", "service")

    async def post(self, url, **kwargs):
        if code is None:
            return httpx.Response(status, json={"detail": "Not Found"})
        error = dict(code=code, retryable=retryable, message="secret", hint="secret")
        return httpx.Response(status, json={"ok": False, "error": error})

    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises(HTTPException) as exc:
        await gateway._exchange("https://runtime.example/v1/search", {})
    assert (exc.value.status_code, exc.value.detail) == expected


@pytest.mark.parametrize(
    "override",
    [
        {},
        {"manifest_digest": None},
        {"manifest_digest": 1},
        {"manifest_digest": "sha256:abc"},
        {"manifest_digest": "sha256:" + "z" * 64},
        {"evidence": {}},
        {"evidence": {"matches": None}},
        {"evidence": {"matches": {}}},
    ],
)
async def test_malformed_search_success(monkeypatch, override):
    from empireo_api.brains.reader import gateway

    head = SimpleNamespace(manifest_digest="sha256:" + "ab" * 32)

    async def submit(*args):
        if "evidence" in override:
            return {"manifest_digest": head.manifest_digest, **override}
        return {"evidence": {"matches": []}, **override}

    monkeypatch.setattr(gateway, "submit", submit)
    with pytest.raises(HTTPException) as exc:
        await ranked_search(None, head, None)
    assert exc.value.status_code == 502
    assert exc.value.detail == {"code": "RUNTIME_ERROR"}


@pytest.mark.parametrize(
    "plan",
    [
        {"chosen": {}, "degradations": []},
        {"chosen": {"operators": [1]}, "degradations": []},
        {"chosen": {"operators": [{"op": "Resolve"}]}, "degradations": [None]},
    ],
)
async def test_malformed_explanation(monkeypatch, plan):
    from empireo_api.brains.reader import gateway

    head = SimpleNamespace(manifest_digest="sha256:" + "ab" * 32)

    async def submit(*args):
        return {"manifest_digest": head.manifest_digest, "explanation": plan}

    monkeypatch.setattr(gateway, "submit", submit)
    with pytest.raises(HTTPException) as exc:
        await gateway.explain(None, head, None)
    assert exc.value.status_code == 502


def test_missing_service_is_told_from_a_broken_one(monkeypatch):
    from empireo_api.brains.reader.gateway import check_endpoint

    monkeypatch.setattr(settings, "runtime_token", "")
    for url, detail in (
        ("", {"code": "RUNTIME_UNAVAILABLE"}),
        ("https://runtime.example/v1/search", {"code": "RUNTIME_UNAVAILABLE", "retryable": False}),
    ):
        with pytest.raises(HTTPException) as caught:
            check_endpoint(url)
        assert (caught.value.status_code, caught.value.detail) == (503, detail)


@pytest.mark.parametrize("case", ["valid", "other", "tag", "digest", "missing", "partial", "unchanged", "conflict"])
async def test_draft_output_identity(monkeypatch, case):
    from uuid import uuid4

    from empireo_api.brains.reader import gateway

    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "service")
    job = SimpleNamespace(id=uuid4(), upstream_id=uuid4(), manifest_digest="sha256:" + "ab" * 32)
    repo = "registry.example/a/book-draft"
    digest = "sha256:" + "12" * 32
    state = "partial" if case == "partial" else "completed"
    output = {"repository": repo, "tag": f"ingest-{job.upstream_id.hex}", "digest": digest, "publish": "secret"}
    if case == "other":
        output["repository"] = "registry.example/b/book-draft"
    if case in ("tag", "digest"):
        output[case] = "unexpected"

    async def fetch(url):
        result = {
            "input": {"manifest_digest": job.manifest_digest},
            "changed": case != "unchanged",
            "output": None if case in ("missing", "unchanged") else output,
        }
        error = {"code": "MANIFEST_CHANGED"} if case == "conflict" else None
        return {"job_id": job.upstream_id.hex, "status": state, "result": result, "error": error}

    monkeypatch.setattr(gateway, "_exchange", fetch)
    if case == "conflict":
        with pytest.raises(HTTPException) as conflict:
            await gateway.draft_status(job, repo)
        assert conflict.value.status_code == 409
    elif case in ("other", "tag", "digest", "missing"):
        with pytest.raises(HTTPException) as error:
            await gateway.draft_status(job, repo)
        assert error.value.status_code == 502
    else:
        expected = {"job_id": job.id, "status": state}
        if case == "valid":
            expected["draft_digest"] = digest
        assert await gateway.draft_status(job, repo) == expected
