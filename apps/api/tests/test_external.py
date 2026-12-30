from __future__ import annotations

import pytest
from cryptography.fernet import Fernet
from empireo_api.brains import clients, indexer
from empireo_api.db import Brain, RegistryCredential
from empireo_api.db.models import Entitlement
from empireo_api.registries.crypto import decrypt
from empireo_api.settings import settings
from sqlalchemy import select

from tests.test_index import result
from tests.test_projects import onboard


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())


async def test_credentials_need_a_key(client, auth, monkeypatch):
    monkeypatch.setattr(settings, "credential_key", None)
    alice = await onboard(client, auth, "alice")
    r = await client.post(
        "/api/me/registry-credentials",
        json={"host": "docker.io", "username": "alex", "token": "dckr_pat_x"},
        headers=alice,
    )
    assert r.status_code == 503 and r.json()["detail"]["code"] == "credentials_unavailable"


async def test_credentials_lifecycle(client, auth, session_factory, credential_key):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    r = await client.post(
        "/api/me/registry-credentials",
        json={"host": "registry-1.docker.io", "username": "alex", "token": "dckr_pat_secret", "label": "hub"},
        headers=alice,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["host"] == "docker.io" and "token" not in body and body["brains"] == 0
    assert (
        await client.post(
            "/api/me/registry-credentials", json={"host": "evil.example", "username": "a", "token": "t"}, headers=alice
        )
    ).status_code == 422
    async with session_factory() as session:
        row = (await session.execute(select(RegistryCredential))).scalar_one()
        assert row.token_ciphertext != b"dckr_pat_secret" and decrypt(row.token_ciphertext) == "dckr_pat_secret"
    assert [c["id"] for c in (await client.get("/api/me/registry-credentials", headers=alice)).json()] == [body["id"]]
    assert (await client.get("/api/me/registry-credentials", headers=bob)).json() == []
    assert (await client.delete(f"/api/me/registry-credentials/{body['id']}", headers=bob)).status_code == 404
    assert (await client.delete(f"/api/me/registry-credentials/{body['id']}", headers=alice)).status_code == 204


async def test_link_external_brain(client, auth, session_factory, credential_key, monkeypatch):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "docker.io", "username": "alex", "token": "dckr_pat_secret"},
            headers=alice,
        )
    ).json()
    bobs = (
        await client.post(
            "/api/me/registry-credentials", json={"host": "ghcr.io", "username": "bob", "token": "ghp_x"}, headers=bob
        )
    ).json()
    seen: list[tuple] = []

    def fake_external_access(repository, username=None, token=None, config=None):
        seen.append((repository, username, token))
        return clients.RegistryAccess(
            client=object(),
            repository=repository,
            display=repository,
            host=clients.host_of(repository),
            insecure=False,
            anonymous=not token,
        )

    def fake_fetch(access, tags):
        return result()

    monkeypatch.setattr(clients, "external_access", fake_external_access)
    monkeypatch.setattr(indexer, "fetch_index", fake_fetch)
    link = "/api/projects/alice/facultad/brains/link"
    assert (
        await client.post(link, json={"repository": "docker.io/alexfiorenza/facultad-simulacion"}, headers=bob)
    ).status_code == 403
    assert (await client.post(link, json={"repository": "evil.example/x/y"}, headers=alice)).status_code == 422
    assert (
        await client.post(link, json={"repository": f"{settings.registry_host}/alice/facultad-x"}, headers=alice)
    ).status_code == 422
    assert (await client.post(link, json={"repository": "docker.io/onlytwo"}, headers=alice)).status_code == 422
    # the reference and the tag end up in a pull command the web offers to copy: nothing a shell would act on
    assert (await client.post(link, json={"repository": "docker.io/a/b&calc"}, headers=alice)).status_code == 422
    assert (await client.post(link, json={"repository": "docker.io/a/b\nc"}, headers=alice)).status_code == 422
    assert (
        await client.post(link, json={"repository": "docker.io/a/b", "default_tag": "x;rm -rf ~"}, headers=alice)
    ).status_code == 422
    assert (
        await client.post(link, json={"repository": "docker.io/a/b", "credential_id": bobs["id"]}, headers=alice)
    ).status_code == 404
    assert (
        await client.post(
            link, json={"repository": "docker.io/a/b", "credential_id": cred["id"], "slug": "x"}, headers=alice
        )
    ).status_code == 201
    r = await client.post(
        link,
        json={
            "repository": "https://Docker.io/alexfiorenza/facultad-simulacion/",
            "visibility": "public",
            "credential_id": cred["id"],
        },
        headers=alice,
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert (
        body["slug"] == "facultad-simulacion"
        and body["provider"] == "external"
        and body["repository"] == "docker.io/alexfiorenza/facultad-simulacion"
    )
    assert body["head"]["authenticity"] == "authorized" and body["index_errors"] == {}
    assert seen[-1] == ("docker.io/alexfiorenza/facultad-simulacion", "alex", "dckr_pat_secret")
    assert (
        await client.post(link, json={"repository": "docker.io/alexfiorenza/facultad-simulacion"}, headers=alice)
    ).status_code == 409
    # the credential now reports its use; deleting it is refused until force=true, then the brain reads anonymously
    assert (await client.get("/api/me/registry-credentials", headers=alice)).json()[0]["brains"] == 2
    assert (await client.delete(f"/api/me/registry-credentials/{cred['id']}", headers=alice)).status_code == 409
    assert (
        await client.delete(f"/api/me/registry-credentials/{cred['id']}?force=true", headers=alice)
    ).status_code == 204
    r = await client.post("/api/b/alice/facultad/facultad-simulacion/sync", headers=alice)
    assert r.status_code == 200 and seen[-1] == ("docker.io/alexfiorenza/facultad-simulacion", None, None)
    assert (await client.get("/api/b/alice/facultad/facultad-simulacion")).json()["brain"]["credential_id"] is None


async def test_access_policy(session_factory, credential_key, monkeypatch):
    """A credential is offered only to its own host, and never to a host off the allow-list."""
    from empireo_api.db import Project, User

    calls = []
    monkeypatch.setattr(
        clients,
        "external_access",
        lambda repo, username=None, token=None, config=None: calls.append((repo, username, token)) or None,
    )
    async with session_factory() as session:
        user = User(clerk_user_id="user_policy", handle="policy")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="p")
        session.add(project)
        await session.flush()
        from empireo_api.registries.crypto import encrypt

        cred = RegistryCredential(user_id=user.id, host="ghcr.io", username="u", token_ciphertext=encrypt("t"))
        session.add(cred)
        await session.flush()
        mismatched = Brain(
            project_id=project.id,
            slug="a",
            provider="external",
            repository="docker.io/x/a",
            external_credential_id=cred.id,
        )
        matched = Brain(
            project_id=project.id,
            slug="b",
            provider="external",
            repository="ghcr.io/x/b",
            external_credential_id=cred.id,
        )
        forbidden = Brain(project_id=project.id, slug="c", provider="external", repository="evil.example/x/c")
        session.add_all([mismatched, matched, forbidden])
        await session.commit()
        await clients.access_for(session, mismatched, None)
        await clients.access_for(session, matched, None)
        assert calls == [("docker.io/x/a", None, None), ("ghcr.io/x/b", "u", "t")]
        with pytest.raises(clients.RegistryRefused):
            await clients.access_for(session, forbidden, None)


DIGEST = "sha256:" + "ab" * 32
SECRET = "dckr_pat_query_secret"
ECR_HOST = "123456789012.dkr.ecr.us-east-1.amazonaws.com"
IAM_KEY = "AKIAEXAMPLEKEYID01"
IAM_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
ECR_PASSWORD = "ecr-temporary-password"


def _runtime(monkeypatch):
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "pinned_explain_url", "https://runtime.example/v1/explain")
    monkeypatch.setattr(settings, "runtime_token", "service")


async def _project(client, auth, handle="alice"):
    headers = await onboard(client, auth, handle)
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=headers)).status_code == 201
    return headers


async def _seed(
    session_factory,
    *,
    repository: str,
    visibility: str = "public",
    credential_id=None,
    slug: str = "book",
    handle: str = "alice",
):
    from empireo_api.db import BrainHead, Project, User

    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == handle))).scalar_one()
        project = (
            await session.execute(select(Project).where(Project.owner_user_id == user.id, Project.slug == "facultad"))
        ).scalar_one()
        brain = Brain(
            project_id=project.id,
            slug=slug,
            provider="external",
            repository=repository,
            visibility=visibility,
            external_credential_id=credential_id,
        )
        session.add(brain)
        await session.flush()
        session.add(
            BrainHead(
                brain_id=brain.id,
                tag="latest",
                manifest_digest=DIGEST,
                snapshot_digest=DIGEST,
                module_summary={},
            )
        )
        await session.merge(Entitlement(user_id=user.id, plan="runtime", source="manual", capabilities={}))
        await session.commit()
        return brain.id


def _ok_runtime(monkeypatch, captured):
    from empireo_api.brains.reader import gateway

    async def exchange(url, payload=None, token=None, *, output_token=None, submission_id=None):
        captured.append({"url": url, "json": payload, "token": token})
        explain = str(url).endswith("/explain")
        data = {"manifest_digest": payload["brain"]["expected_manifest_digest"]}
        if explain:
            data["explanation"] = {"chosen": {"operators": [{"op": "Resolve"}]}, "degradations": []}
        else:
            data["evidence"] = {"matches": []}
            data["embedding"] = {"declared": [], "effective": [], "semantic": True}
        return data

    monkeypatch.setattr(gateway, "_exchange", exchange)


@pytest.mark.parametrize(
    "repository,provider,host,username,secret,scheme,runtime_repo",
    [
        ("docker.io/acme/brain", "dockerhub", "docker.io", "alex", SECRET, "Bearer", "registry-1.docker.io/acme/brain"),
        ("ghcr.io/acme/brain", "ghcr", "ghcr.io", "alex", SECRET, "Bearer", "ghcr.io/acme/brain"),
        (
            "harbor.acme.test/team/brain",
            "harbor",
            "harbor.acme.test",
            "robot$team+empireo",
            SECRET,
            "Bearer",
            "harbor.acme.test/team/brain",
        ),
        (
            "registry.example.test/acme/brain",
            "oci",
            "registry.example.test",
            "alex",
            SECRET,
            "Bearer",
            "registry.example.test/acme/brain",
        ),
    ],
)
async def test_external_search_across_bearer_adapters(
    client,
    auth,
    session_factory,
    credential_key,
    monkeypatch,
    repository,
    provider,
    host,
    username,
    secret,
    scheme,
    runtime_repo,
):
    from tests.fake_registry import REGISTRY

    _runtime(monkeypatch)
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    if host == "docker.io":
        REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
        REGISTRY.expected_basic["auth.docker.io"] = (username, secret)
        REGISTRY.expected_basic["registry-1.docker.io"] = (username, secret)
    elif host == "harbor.acme.test":
        REGISTRY.harbor_hosts.add(host)
        REGISTRY.expected_basic[host] = (username, secret)
    else:
        REGISTRY.expected_basic[host] = (username, secret)
    alice = await _project(client, auth)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": host, "username": username, "token": secret, "provider": provider},
            headers=alice,
        )
    ).json()
    await _seed(session_factory, repository=repository, visibility="private", credential_id=cred["id"])
    captured = []
    _ok_runtime(monkeypatch, captured)
    for path in ("/api/b/alice/facultad/book/search", "/api/runtime/v1/search"):
        body = {"text": "platform", "limit": 5}
        if path.startswith("/api/runtime"):
            body.update(owner="alice", project="facultad", brain="book")
        response = await client.post(path, headers=alice, json=body)
        assert response.status_code == 200, response.text
        assert response.json()["manifest_digest"] == DIGEST
        assert secret not in response.text
    assert captured[0]["token"].scheme == scheme and captured[0]["token"].value
    assert SECRET not in captured[0]["token"].value
    assert captured[0]["json"]["brain"] == {
        "repository": runtime_repo,
        "tag": "latest",
        "expected_manifest_digest": DIGEST,
    }
    explain = await client.post("/api/b/alice/facultad/book/explain", headers=alice, json={"text": "platform"})
    assert explain.status_code == 200, explain.text
    runtime_explain = await client.post(
        "/api/runtime/v1/explain",
        headers=alice,
        json={"owner": "alice", "project": "facultad", "brain": "book", "text": "platform"},
    )
    assert runtime_explain.status_code == 200, runtime_explain.text
    assert all(secret not in str(item["token"].value) for item in captured)


async def test_external_basic_and_ecr_forward_temporary_credentials(
    client, auth, session_factory, credential_key, monkeypatch
):
    import base64
    from datetime import UTC, datetime, timedelta

    from tests.fake_registry import REGISTRY

    _runtime(monkeypatch)
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    REGISTRY.auth_mode["basic.example.test"] = "basic"
    REGISTRY.expected_basic["basic.example.test"] = ("alex", SECRET)
    alice = await _project(client, auth)
    basic = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "basic.example.test", "username": "alex", "token": SECRET, "provider": "oci"},
            headers=alice,
        )
    ).json()
    await _seed(
        session_factory,
        repository="basic.example.test/acme/brain",
        visibility="private",
        credential_id=basic["id"],
        slug="basic",
    )
    captured = []
    _ok_runtime(monkeypatch, captured)
    response = await client.post("/api/b/alice/facultad/basic/search", headers=alice, json={"text": "platform"})
    assert response.status_code == 200, response.text
    token = captured[0]["token"]
    assert token.scheme == "Basic"
    decoded = base64.b64decode(token.value).decode()
    assert decoded == f"alex:{SECRET}"

    def fake_token(self, parsed, cred):
        assert cred.secret == IAM_SECRET
        blob = base64.b64encode(f"AWS:{ECR_PASSWORD}".encode()).decode()
        return {
            "authorizationData": [
                {
                    "authorizationToken": blob,
                    "expiresAt": datetime.now(UTC) + timedelta(hours=12),
                    "proxyEndpoint": f"https://{ECR_HOST}",
                }
            ]
        }

    monkeypatch.setattr(
        "empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token",
        fake_token,
    )
    REGISTRY.auth_mode[ECR_HOST] = "basic"
    REGISTRY.expected_basic[ECR_HOST] = ("AWS", ECR_PASSWORD)
    ecr = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": ECR_HOST, "username": IAM_KEY, "token": IAM_SECRET, "provider": "ecr"},
            headers=alice,
        )
    ).json()
    await _seed(
        session_factory,
        repository=f"{ECR_HOST}/acme/brain",
        visibility="private",
        credential_id=ecr["id"],
        slug="ecr",
    )
    captured.clear()
    response = await client.post("/api/b/alice/facultad/ecr/search", headers=alice, json={"text": "platform"})
    assert response.status_code == 200, response.text
    token = captured[0]["token"]
    assert token.scheme == "Basic"
    decoded = base64.b64decode(token.value).decode()
    assert decoded == f"AWS:{ECR_PASSWORD}"
    assert IAM_SECRET not in token.value and IAM_KEY not in response.text and IAM_SECRET not in response.text


async def test_public_external_search_without_stored_credential(
    client, auth, session_factory, credential_key, monkeypatch
):
    from tests.fake_registry import REGISTRY

    _runtime(monkeypatch)
    REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
    await _project(client, auth)
    await _seed(session_factory, repository="docker.io/acme/public", visibility="public")
    captured = []
    _ok_runtime(monkeypatch, captured)
    response = await client.post("/api/b/alice/facultad/book/search", json={"text": "platform"})
    assert response.status_code == 200, response.text
    assert captured[0]["token"].scheme == "Bearer" and captured[0]["token"].value
    assert captured[0]["json"]["brain"]["expected_manifest_digest"] == DIGEST


async def test_external_query_authorization_revocation_ssrf_and_gate(
    client, auth, session_factory, credential_key, monkeypatch, caplog
):
    import logging

    from tests.fake_registry import REGISTRY

    alice = await _project(client, auth)
    bob = await onboard(client, auth, "bob")
    REGISTRY.expected_basic["ghcr.io"] = ("alex", SECRET)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": SECRET, "provider": "ghcr"},
            headers=alice,
        )
    ).json()
    await _seed(
        session_factory, repository="ghcr.io/acme/secret", visibility="private", credential_id=cred["id"], slug="secret"
    )
    captured = []
    _ok_runtime(monkeypatch, captured)
    denied = await client.post("/api/b/alice/facultad/secret/search", headers=bob, json={"text": "platform"})
    assert denied.status_code == 404
    assert captured == []
    gated = await client.post("/api/b/alice/facultad/secret/search", headers=alice, json={"text": "platform"})
    assert gated.status_code == 503 and gated.json()["detail"]["code"] == "RUNTIME_UNAVAILABLE"
    _runtime(monkeypatch)
    with caplog.at_level(logging.DEBUG):
        ok = await client.post("/api/b/alice/facultad/secret/search", headers=alice, json={"text": "platform"})
    assert ok.status_code == 200, ok.text
    assert SECRET not in caplog.text and SECRET not in ok.text
    moved = []
    from empireo_api.brains.reader import gateway

    async def stale_exchange(url, payload=None, token=None, *, output_token=None, submission_id=None):
        moved.append(payload)
        return {
            "manifest_digest": "sha256:" + "cd" * 32,
            "evidence": {"matches": ["leaked"]},
            "embedding": {"declared": [], "effective": [], "semantic": True},
        }

    monkeypatch.setattr(gateway, "_exchange", stale_exchange)
    mismatch = await client.post("/api/b/alice/facultad/secret/search", headers=alice, json={"text": "platform"})
    assert mismatch.status_code == 409 and mismatch.json()["detail"] == {"code": "MANIFEST_CHANGED"}
    assert "leaked" not in mismatch.text
    deleted = await client.delete(f"/api/me/registry-credentials/{cred['id']}?force=true", headers=alice)
    assert deleted.status_code == 204
    revoked = await client.post("/api/b/alice/facultad/secret/search", headers=alice, json={"text": "platform"})
    assert revoked.status_code == 502
    assert revoked.json()["detail"]["code"] == "EXTERNAL_AUTH_FAILED"
    assert SECRET not in revoked.text

    async def private_dns(host, port):
        return ["127.0.0.1"]

    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    monkeypatch.setattr("empireo_api.registries.ssrf.resolve_host", private_dns)
    await _seed(session_factory, repository="ssrf.example.test/acme/brain", visibility="public", slug="ssrf")
    blocked = await client.post("/api/b/alice/facultad/ssrf/search", json={"text": "platform"})
    assert blocked.status_code == 503
    assert blocked.json()["detail"] == {"code": "RUNTIME_UNAVAILABLE"}
    ingest = await client.post(
        "/api/runtime/v1/ingestions",
        headers=alice,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "secret",
            "source_id": "00000000-0000-0000-0000-000000000001",
            "media_type": "text/plain",
        },
    )
    assert ingest.status_code == 403
    assert ingest.json()["detail"]["code"] == "EXTERNAL_WRITE_NOT_GRANTED"


async def test_external_search_maps_registry_down_and_rate_limits(
    client, auth, session_factory, credential_key, monkeypatch
):
    from tests.fake_registry import REGISTRY

    _runtime(monkeypatch)
    alice = await _project(client, auth)
    REGISTRY.expected_basic["ghcr.io"] = ("alex", SECRET)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": SECRET, "provider": "ghcr"},
            headers=alice,
        )
    ).json()
    await _seed(
        session_factory, repository="ghcr.io/acme/secret", visibility="private", credential_id=cred["id"], slug="secret"
    )
    captured = []
    _ok_runtime(monkeypatch, captured)
    REGISTRY.unreachable.add("ghcr.io")
    down = await client.post("/api/b/alice/facultad/secret/search", headers=alice, json={"text": "platform"})
    assert down.status_code == 502
    assert down.json()["detail"] == {"code": "REGISTRY_FAILED"}
    assert SECRET not in down.text
    assert captured == []
    REGISTRY.unreachable.clear()
    REGISTRY.rate_limited.add("ghcr.io")
    limited = await client.post("/api/b/alice/facultad/secret/explain", headers=alice, json={"text": "platform"})
    assert limited.status_code == 502
    assert limited.json()["detail"] == {"code": "EXTERNAL_RATE_LIMITED"}
    assert captured == []


async def test_open_registry_uses_documented_anonymous_placeholder(
    client, auth, session_factory, credential_key, monkeypatch
):
    from tests.fake_registry import REGISTRY

    _runtime(monkeypatch)
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    REGISTRY.open_hosts.add("open.example.test")
    await _project(client, auth)
    await _seed(session_factory, repository="open.example.test/acme/brain", visibility="public")
    captured = []
    _ok_runtime(monkeypatch, captured)
    response = await client.post("/api/b/alice/facultad/book/search", json={"text": "platform"})
    assert response.status_code == 200, response.text
    assert captured[0]["token"].scheme == "Bearer"
    assert captured[0]["token"].value == "anonymous"


async def test_external_install_reads_without_runtime(client, auth, session_factory, credential_key, monkeypatch):
    from empireo_api.brains import clients, indexer

    from tests.test_index import result

    alice = await _project(client, auth)

    def fake_external_access(repository, username=None, token=None, config=None):
        return clients.RegistryAccess(
            client=object(),
            repository=repository,
            display=repository,
            host=clients.host_of(repository),
            insecure=False,
            anonymous=True,
        )

    monkeypatch.setattr(clients, "external_access", fake_external_access)
    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: result())
    linked = await client.post(
        "/api/projects/alice/facultad/brains/link",
        json={"repository": "docker.io/acme/offline", "visibility": "public"},
        headers=alice,
    )
    assert linked.status_code == 201, linked.text
    page = await client.get("/api/b/alice/facultad/offline")
    assert page.status_code == 200
    search = await client.post("/api/b/alice/facultad/offline/search", json={"text": "platform"})
    assert search.status_code == 503
    assert search.json()["detail"]["code"] == "RUNTIME_UNAVAILABLE"


async def test_public_byo_sync_fields_are_members_only(client, auth, session_factory, credential_key):
    from datetime import UTC, datetime

    alice = await _project(client, auth)
    bob = await onboard(client, auth, "bob")
    brain_id = await _seed(session_factory, repository="docker.io/acme/public", visibility="public", slug="pub")
    synced = datetime(2026, 12, 30, 12, 0, tzinfo=UTC)
    async with session_factory() as session:
        brain = await session.get(Brain, brain_id)
        brain.external_can_push = True
        brain.last_synced_at = synced
        brain.sync_error_code = "auth_failed"
        await session.commit()

    def hidden(payload):
        brain = payload.get("brain", payload)
        assert brain["external_can_push"] is False
        assert brain["last_synced_at"] is None
        assert brain["sync_error_code"] is None

    def shown(payload):
        brain = payload.get("brain", payload)
        assert brain["external_can_push"] is True
        assert brain["sync_error_code"] == "auth_failed"
        assert brain["last_synced_at"] is not None

    hidden((await client.get("/api/b/alice/facultad/pub")).json())
    hidden((await client.get("/api/b/alice/facultad/pub", headers=bob)).json())
    hidden((await client.get("/api/projects/alice/facultad")).json()["brains"][0])
    hidden((await client.get("/api/projects/alice/facultad", headers=bob)).json()["brains"][0])
    hidden((await client.get("/api/b/alice/facultad/pub/selection", headers=bob)).json()["brain"])
    shown((await client.get("/api/b/alice/facultad/pub", headers=alice)).json())
    shown((await client.get("/api/projects/alice/facultad", headers=alice)).json()["brains"][0])
    shown((await client.get("/api/b/alice/facultad/pub/selection", headers=alice)).json()["brain"])
