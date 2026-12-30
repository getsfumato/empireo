from __future__ import annotations

import logging

import pytest
from cryptography.fernet import Fernet
from empireo_api.registries.providers import DecryptedCredential, get, register
from empireo_api.registries.providers.base import NormalizedRef
from empireo_api.registries.providers.oci import OciProvider, parse_challenge
from empireo_api.settings import settings
from sqlalchemy import select

from tests.fake_registry import REGISTRY
from tests.test_projects import onboard


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "credential_keys", [])


def test_challenge_parser_reads_bearer_and_basic():
    scheme, params = parse_challenge(
        'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="repository:a/b:pull"'
    )
    assert scheme == "bearer" and params["realm"] == "https://ghcr.io/token" and params["service"] == "ghcr.io"
    scheme, params = parse_challenge('Basic realm="registry"')
    assert scheme == "basic" and params["realm"] == "registry"


def test_adding_a_provider_is_register_plus_module():
    class Toy(OciProvider):
        id = "toy"

    register(Toy())
    assert get("toy").id == "toy"
    ref = get("oci").normalize_ref("docker.io/library/brain")
    assert isinstance(ref, NormalizedRef)
    assert ref.host == "docker.io" and ref.connect_host == "registry-1.docker.io"


async def test_bearer_read_only_and_push_probe_cancels_upload(credential_key):
    provider = get("oci")
    cred = DecryptedCredential("alex", "secret-token")
    report = await provider.check_capabilities("ghcr.io", cred, "acme/brain")
    assert report.reachable and report.can_pull and not report.can_push
    assert report.auth_scheme == "bearer"
    REGISTRY.push_hosts.add("ghcr.io")
    report = await provider.check_capabilities("ghcr.io", cred, "acme/brain")
    assert report.can_pull and report.can_push
    assert REGISTRY.cancelled, "the empty upload session must be deleted"
    assert all(method != "PUT" for method, _url in REGISTRY.requests)


async def test_basic_registry_and_unreachable(credential_key):
    REGISTRY.auth_mode["ghcr.io"] = "basic"
    REGISTRY.push_hosts.add("ghcr.io")
    provider = get("oci")
    report = await provider.check_capabilities("ghcr.io", DecryptedCredential("alex", "secret-token"), "acme/brain")
    assert report.auth_scheme == "basic" and report.can_pull and report.can_push
    REGISTRY.unreachable.add("ghcr.io")
    report = await provider.check_capabilities("ghcr.io", DecryptedCredential("alex", "secret-token"), "acme/brain")
    assert report.status == "unreachable" and not report.can_pull


async def test_authenticate_does_not_let_a_challenge_widen_pull_scope(credential_key, monkeypatch):
    provider = get("oci")
    ref = provider.normalize_ref("ghcr.io/acme/brain")
    seen = {}

    async def ping(method, url, **kwargs):
        return type(
            "R",
            (),
            {
                "status_code": 401,
                "headers": {
                    "www-authenticate": (
                        'Bearer realm="https://ghcr.io/token",service="ghcr.io",scope="repository:acme/brain:pull,push"'
                    )
                },
            },
        )()

    async def exchange(realm, service, scope, cred, registry_host, config):
        seen["scope"] = scope
        return "header.payload.sig"

    monkeypatch.setattr(provider, "_request", ping)
    monkeypatch.setattr(provider, "_exchange", exchange)
    await provider.authenticate(ref, DecryptedCredential("alex", "secret-token"), ("pull",))
    assert seen["scope"] == "repository:acme/brain:pull"


async def test_head_manifest_uses_delegated_auth(credential_key):
    provider = get("oci")
    ref = provider.normalize_ref("ghcr.io/acme/brain")
    auth = await provider.authenticate(ref, DecryptedCredential("alex", "secret-token"), ("pull",))
    head = await provider.head_manifest(ref, "latest", auth)
    assert head.status == 200 and head.digest is not None


async def test_registry_options_follow_operator_flags(client, auth, monkeypatch):
    alice = await onboard(client, auth, "alice")
    body = (await client.get("/api/me/registry-credentials/options", headers=alice)).json()
    assert set(body) == {"providers", "allowed_hosts", "allow_custom_hosts", "external_runtime_enabled"}
    assert "token" not in body and "secret" not in str(body).lower()
    assert body["allow_custom_hosts"] is False
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    flagged = (await client.get("/api/me/registry-credentials/options", headers=alice)).json()
    assert flagged["allow_custom_hosts"] is True and flagged["external_runtime_enabled"] is True
    assert "harbor" in flagged["providers"] and "ecr" in flagged["providers"]


async def test_custom_host_requires_the_setting(client, auth, credential_key, monkeypatch):
    alice = await onboard(client, auth, "alice")
    denied = await client.post(
        "/api/me/registry-credentials",
        json={"host": "harbor.acme.test", "username": "robot", "token": "s3cret"},
        headers=alice,
    )
    assert denied.status_code == 422
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    created = await client.post(
        "/api/me/registry-credentials",
        json={
            "host": "harbor.acme.test",
            "username": "robot",
            "token": "s3cret",
            "repository": "team/brain",
        },
        headers=alice,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["host"] == "harbor.acme.test" and body["provider"] == "oci"
    assert "token" not in body and "s3cret" not in created.text
    assert body["can_pull"] is True and body["can_push"] is False and body["status"] == "active"


async def test_repository_forms_and_capability_honesty(client, auth, credential_key):
    alice = await onboard(client, auth, "alice")
    short = await client.post(
        "/api/me/registry-credentials",
        json={"host": "ghcr.io", "username": "alex", "token": "tok", "repository": "acme/brain"},
        headers=alice,
    )
    assert short.status_code == 201, short.text
    assert short.json()["can_pull"] is True and short.json()["status"] == "active"
    assert any("/v2/acme/brain/tags/list" in url for _method, url in REGISTRY.requests)
    bare = await client.post(
        "/api/me/registry-credentials",
        json={"host": "ghcr.io", "username": "alex", "token": "tok"},
        headers=alice,
    )
    assert bare.status_code == 201
    assert bare.json()["status"] == "unverified" and bare.json()["can_pull"] is False
    checked = await client.post(f"/api/me/registry-credentials/{short.json()['id']}/check", headers=alice)
    assert checked.status_code == 200
    assert checked.json()["can_pull"] is True and checked.json()["status"] == "active"
    full = await client.post(
        f"/api/me/registry-credentials/{short.json()['id']}/check",
        json={"repository": "ghcr.io/acme/brain"},
        headers=alice,
    )
    assert full.status_code == 200 and full.json()["can_pull"] is True


async def test_foreign_realm_does_not_receive_the_credential(credential_key):
    REGISTRY.realm_hosts["ghcr.io"] = "tokens.elsewhere.example"
    provider = get("oci")
    report = await provider.check_capabilities("ghcr.io", DecryptedCredential("alex", "secret-token"), "acme/brain")
    assert report.error_code == "untrusted_realm"
    assert "tokens.elsewhere.example" not in REGISTRY.credential_hosts


async def test_docker_hub_realm_may_receive_the_credential(credential_key):
    REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
    provider = get("oci")
    report = await provider.check_capabilities("docker.io", DecryptedCredential("alex", "secret-token"), "acme/brain")
    assert report.can_pull is True
    assert "auth.docker.io" in REGISTRY.credential_hosts


async def test_explicit_port_bearer_and_basic_cancel(credential_key, monkeypatch):
    from empireo_api.settings import settings

    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    provider = get("oci")
    cred = DecryptedCredential("alex", "secret-token")
    REGISTRY.realm_hosts["harbor.example:5000"] = "harbor.example:5000"
    report = await provider.check_capabilities("harbor.example:5000", cred, "acme/brain")
    assert report.error_code != "untrusted_realm" and report.can_pull is True

    REGISTRY.auth_mode["harbor.example:5000"] = "basic"
    REGISTRY.push_hosts.add("harbor.example:5000")
    REGISTRY.cancelled.clear()
    report = await provider.check_capabilities("harbor.example:5000", cred, "acme/brain")
    assert report.can_push is True and report.error_code != "probe_cancel_failed"
    assert REGISTRY.cancelled, "the upload session on a host with a port must be cancelled"


async def test_upload_cancel_stays_on_the_registry_host(credential_key):
    REGISTRY.push_hosts.add("ghcr.io")
    REGISTRY.upload_location = "https://collector.example/steal"
    provider = get("oci")
    report = await provider.check_capabilities("ghcr.io", DecryptedCredential("alex", "secret-token"), "acme/brain")
    assert report.can_push is False and report.error_code == "probe_cancel_failed"
    assert REGISTRY.cancelled == []
    assert not any("collector.example" in url for _method, url in REGISTRY.requests)


async def test_rotation_check_and_cross_user(client, auth, credential_key, session_factory):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    created = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": "old-token", "repository": "acme/brain"},
            headers=alice,
        )
    ).json()
    rotated = await client.patch(
        f"/api/me/registry-credentials/{created['id']}",
        json={"token": "new-token", "repository": "acme/brain"},
        headers=alice,
    )
    assert rotated.status_code == 200, rotated.text
    assert rotated.json()["can_pull"] is True and "new-token" not in rotated.text
    checked = await client.post(f"/api/me/registry-credentials/{created['id']}/check", headers=alice)
    assert checked.status_code == 200 and checked.json()["status"] == "active"
    assert (
        await client.patch(f"/api/me/registry-credentials/{created['id']}", json={"token": "x"}, headers=bob)
    ).status_code == 404
    assert (await client.post(f"/api/me/registry-credentials/{created['id']}/check", headers=bob)).status_code == 404
    from empireo_api.db import RegistryCredential
    from empireo_api.registries.crypto import decrypt

    async with session_factory() as session:
        row = (await session.execute(select(RegistryCredential))).scalar_one()
        assert decrypt(row.token_ciphertext) == "new-token"


async def test_secrets_never_appear_in_logs(client, auth, credential_key, caplog):
    alice = await onboard(client, auth, "alice")
    secret = "super-secret-registry-token-xyz"
    with caplog.at_level(logging.DEBUG):
        created = await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": secret, "repository": "acme/brain"},
            headers=alice,
        )
        assert created.status_code == 201
        await client.post(f"/api/me/registry-credentials/{created.json()['id']}/check", headers=alice)
    blob = caplog.text
    assert secret not in blob
    assert "Authorization" not in blob
    assert "Bearer " not in blob


async def test_link_records_per_brain_push(client, auth, credential_key, session_factory, monkeypatch):
    from empireo_api.brains import clients, indexer
    from empireo_api.db import Brain

    from tests.test_index import result

    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": "tok"},
            headers=alice,
        )
    ).json()
    REGISTRY.push_hosts.add("ghcr.io")

    def fake_external_access(repository, username=None, token=None, config=None):
        return clients.RegistryAccess(
            client=object(),
            repository=repository,
            display=repository,
            host=clients.host_of(repository),
            insecure=False,
            anonymous=not token,
        )

    monkeypatch.setattr(clients, "external_access", fake_external_access)
    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: result())
    linked = await client.post(
        "/api/projects/alice/facultad/brains/link",
        json={"repository": "ghcr.io/acme/brain", "credential_id": cred["id"]},
        headers=alice,
    )
    assert linked.status_code == 201, linked.text
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        assert brain.external_can_push is True
