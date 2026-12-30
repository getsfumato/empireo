from __future__ import annotations

import base64
import json
import logging
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from empireo_api.registries import http as registry_http
from empireo_api.registries.hosts import parse_ecr_host
from empireo_api.registries.providers import DecryptedCredential, get, registered
from empireo_api.registries.providers.ecr import reset_token_cache
from empireo_api.registries.providers.oci import ProviderError
from empireo_api.settings import settings

from tests.fake_registry import REGISTRY
from tests.test_projects import onboard

ECR_HOST = "123456789012.dkr.ecr.us-east-1.amazonaws.com"
IAM_KEY = "AKIAEXAMPLEKEYID01"
IAM_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY"
ECR_PASSWORD = "ecr-temporary-password"


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "credential_keys", [])


def _ecr_token(expires_at: datetime | None = None) -> dict:
    blob = base64.b64encode(f"AWS:{ECR_PASSWORD}".encode()).decode()
    return {
        "authorizationData": [
            {
                "authorizationToken": blob,
                "expiresAt": expires_at or (datetime.now(UTC) + timedelta(hours=12)),
                "proxyEndpoint": f"https://{ECR_HOST}",
            }
        ]
    }


def test_first_class_adapters_are_registered():
    assert set(registered()) >= {"oci", "harbor", "dockerhub", "ghcr", "ecr"}
    for alias in ("docker.io", "registry-1.docker.io", "index.docker.io", "hub.docker.com"):
        ref = get("dockerhub").normalize_ref(f"{alias}/acme/brain")
        assert ref.host == "docker.io" and ref.connect_host == "registry-1.docker.io"
        assert ref.repository == "docker.io/acme/brain"


def test_ecr_host_pattern_accepts_documented_endpoints_and_rejects_others():
    assert parse_ecr_host(ECR_HOST) is not None
    assert parse_ecr_host("123456789012.dkr.ecr.cn-north-1.amazonaws.com.cn") is not None
    assert parse_ecr_host("123456789012.dkr.ecr-fips.us-east-1.amazonaws.com") is not None
    assert parse_ecr_host("123456789012.dkr-ecr.us-west-2.on.aws") is not None
    assert parse_ecr_host("123456789012.dkr.ecr.us-gov-west-1.amazonaws.com") is not None
    assert parse_ecr_host("ghcr.io") is None
    assert parse_ecr_host("ecr.us-east-1.amazonaws.com") is None
    with pytest.raises(ProviderError):
        get("ecr").validate_config("ghcr.io", {})


async def test_harbor_custom_host_robot_and_capabilities(credential_key, monkeypatch):
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    REGISTRY.harbor_hosts.add("harbor.acme.test")
    provider = get("harbor")
    provider.validate_config("harbor.acme.test", {})
    cred = DecryptedCredential("robot$team+empireo", "robot-secret")
    report = await provider.check_capabilities("harbor.acme.test", cred, "team/brain")
    assert report.reachable and report.can_pull and not report.can_push
    assert report.auth_scheme == "bearer"
    assert any("/service/token" in url for _method, url in REGISTRY.requests)
    REGISTRY.push_hosts.add("harbor.acme.test")
    report = await provider.check_capabilities("harbor.acme.test", cred, "team/brain")
    assert report.can_pull and report.can_push
    assert REGISTRY.cancelled


async def test_harbor_custom_host_requires_the_operator_setting(client, auth, credential_key, monkeypatch):
    alice = await onboard(client, auth, "alice")
    REGISTRY.harbor_hosts.add("harbor.acme.test")
    denied = await client.post(
        "/api/me/registry-credentials",
        json={
            "host": "harbor.acme.test",
            "username": "robot$team+empireo",
            "token": "robot-secret",
            "provider": "harbor",
            "repository": "team/brain",
        },
        headers=alice,
    )
    assert denied.status_code == 422 and denied.json()["detail"]["code"] == "host_not_allowed"
    labelled = await client.post(
        "/api/me/registry-credentials",
        json={
            "host": "registry.example.test",
            "username": "robot$team+empireo",
            "token": "robot-secret",
            "provider": "harbor",
        },
        headers=alice,
    )
    assert labelled.status_code == 422 and labelled.json()["detail"]["code"] == "host_not_allowed"
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    created = await client.post(
        "/api/me/registry-credentials",
        json={
            "host": "harbor.acme.test",
            "username": "robot$team+empireo",
            "token": "robot-secret",
            "provider": "harbor",
            "repository": "team/brain",
        },
        headers=alice,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["provider"] == "harbor" and body["can_pull"] is True
    assert "robot-secret" not in created.text and "token" not in body


def test_harbor_webhook_verification():
    provider = get("harbor")
    payload = {
        "type": "PUSH_ARTIFACT",
        "event_data": {
            "resources": [{"digest": "sha256:" + "ab" * 32, "tag": "latest"}],
            "repository": {"repo_full_name": "team/brain", "namespace": "team", "name": "brain"},
        },
    }
    body = json.dumps(payload).encode()
    events = provider.verify_webhook({"Authorization": "Bearer hook-secret"}, body, "hook-secret")
    assert events[0].repository == "team/brain" and events[0].tag == "latest"
    cloud = {
        "type": "harbor.artifact.pushed",
        "data": payload["event_data"],
    }
    events = provider.verify_webhook({"authorization": "hook-secret"}, json.dumps(cloud).encode(), "hook-secret")
    assert events[0].digest.startswith("sha256:")
    with pytest.raises(ProviderError) as missing:
        provider.verify_webhook({}, body, "hook-secret")
    assert missing.value.code == "webhook_unauthenticated"
    with pytest.raises(ProviderError) as bad:
        provider.verify_webhook({"Authorization": "Bearer other"}, body, "hook-secret")
    assert bad.value.code == "webhook_unauthenticated"
    with pytest.raises(ProviderError) as invalid:
        provider.verify_webhook({"Authorization": "hook-secret"}, b"not-json", "hook-secret")
    assert invalid.value.code == "webhook_invalid"
    ignored = provider.verify_webhook(
        {"Authorization": "hook-secret"},
        json.dumps({"type": "PULL_ARTIFACT", "event_data": {}}).encode(),
        "hook-secret",
    )
    assert ignored == []


async def test_ghcr_and_dockerhub_capabilities(credential_key):
    REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
    dockerhub = await get("dockerhub").check_capabilities(
        "docker.io", DecryptedCredential("alex", "dckr_pat"), "acme/brain"
    )
    assert dockerhub.can_pull and dockerhub.auth_scheme == "bearer"
    assert "auth.docker.io" in REGISTRY.credential_hosts
    ghcr = await get("ghcr").check_capabilities("ghcr.io", DecryptedCredential("alex", "ghp_x"), "acme/brain")
    assert ghcr.can_pull and not ghcr.can_push
    REGISTRY.push_hosts.update({"ghcr.io", "registry-1.docker.io"})
    pushed = await get("ghcr").check_capabilities("ghcr.io", DecryptedCredential("alex", "ghp_x"), "acme/brain")
    assert pushed.can_push
    with pytest.raises(ProviderError):
        get("ghcr").validate_config("docker.io", {})
    with pytest.raises(ProviderError):
        get("dockerhub").validate_config("ghcr.io", {})


async def test_dockerhub_rate_limit_is_distinct(credential_key):
    REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
    REGISTRY.rate_limited.add("registry-1.docker.io")
    report = await get("dockerhub").check_capabilities(
        "registry-1.docker.io", DecryptedCredential("alex", "dckr_pat"), "acme/brain"
    )
    assert report.error_code == "rate_limited"
    assert report.can_pull is False
    provider = get("dockerhub")
    ref = provider.normalize_ref("docker.io/acme/brain")
    with pytest.raises(ProviderError) as raised:
        await provider.authenticate(ref, DecryptedCredential("alex", "dckr_pat"), ("pull",))
    assert raised.value.code == "rate_limited"
    assert raised.value.retry_after == 120
    assert "Docker Hub" in raised.value.message


async def test_invalid_credentials_fail_closed(credential_key):
    REGISTRY.harbor_hosts.add("harbor.acme.test")
    report = await get("harbor").check_capabilities("harbor.acme.test", DecryptedCredential("", ""), "team/brain")
    assert report.can_pull is False


async def test_ecr_refresh_missing_repo_and_immutable(credential_key, monkeypatch):
    calls = {"n": 0}

    def fake_token(self, parsed, cred):
        calls["n"] += 1
        assert cred.secret == IAM_SECRET
        expiry = datetime.now(UTC) + (timedelta(minutes=10) if calls["n"] == 1 else timedelta(hours=12))
        return _ecr_token(expiry)

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", fake_token)
    REGISTRY.auth_mode[ECR_HOST] = "basic"
    REGISTRY.expected_basic[ECR_HOST] = ("AWS", ECR_PASSWORD)
    provider = get("ecr")
    cred = DecryptedCredential(IAM_KEY, IAM_SECRET, credential_id="cred-a", owner_id="user-a")
    first = await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), cred, ("pull",))
    assert first.scheme == "Basic"
    decoded = base64.b64decode(first.value.encode()).decode()
    assert decoded == f"AWS:{ECR_PASSWORD}"
    second = await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), cred, ("pull",))
    assert calls["n"] == 2, "a token inside the refresh window must be renewed"
    assert second.value == first.value or calls["n"] == 2

    report = await provider.check_capabilities(ECR_HOST, cred, "team/brain")
    assert report.can_pull and report.auth_scheme == "basic"
    REGISTRY.missing_repos.add("team/brain")
    missing = await provider.check_capabilities(ECR_HOST, cred, "team/brain")
    assert missing.error_code == "EXTERNAL_REPO_NOT_FOUND"
    REGISTRY.missing_repos.clear()
    REGISTRY.immutable_tags.add("team/brain:latest")
    put = await registry_http.request(
        "PUT",
        f"https://{ECR_HOST}/v2/team/brain/manifests/latest",
        headers={"Authorization": "Basic " + base64.b64encode(f"AWS:{ECR_PASSWORD}".encode()).decode()},
    )
    assert put.status_code == 400
    assert provider.classify_write(put.status_code, put.content) == "EXTERNAL_TAG_IMMUTABLE"
    head = await provider.head_manifest(
        provider.normalize_ref(f"{ECR_HOST}/team/brain"),
        "latest",
        first,
    )
    assert head.status == 200
    reset_token_cache()
    calls["n"] = 0

    def long_token(self, parsed, cred):
        calls["n"] += 1
        return _ecr_token(datetime.now(UTC) + timedelta(hours=12))

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", long_token)
    await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), cred, ("pull",))
    await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), cred, ("pull",))
    assert calls["n"] == 1, "a fresh 12-hour token must be reused"


async def test_ecr_secrets_stay_out_of_logs_and_api(client, auth, credential_key, monkeypatch, caplog):
    def fake_token(self, parsed, cred):
        return _ecr_token()

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", fake_token)
    REGISTRY.auth_mode[ECR_HOST] = "basic"
    REGISTRY.expected_basic[ECR_HOST] = ("AWS", ECR_PASSWORD)
    alice = await onboard(client, auth, "alice")
    with caplog.at_level(logging.DEBUG):
        created = await client.post(
            "/api/me/registry-credentials",
            json={
                "host": ECR_HOST,
                "username": IAM_KEY,
                "token": IAM_SECRET,
                "provider": "ecr",
                "repository": "team/brain",
            },
            headers=alice,
        )
        assert created.status_code == 201, created.text
        await client.post(f"/api/me/registry-credentials/{created.json()['id']}/check", headers=alice)
    blob = caplog.text + created.text
    assert IAM_SECRET not in blob
    assert ECR_PASSWORD not in blob
    assert "authorizationToken" not in blob
    assert created.json()["can_pull"] is True
    assert "token" not in created.json()
    basic = base64.b64encode(f"{IAM_KEY}:{IAM_SECRET}".encode()).decode()
    assert all(IAM_SECRET not in header and basic not in header for header in REGISTRY.auth_headers)


async def test_existing_docker_hub_and_ghcr_links_still_work(client, auth, credential_key):
    alice = await onboard(client, auth, "alice")
    hub = await client.post(
        "/api/me/registry-credentials",
        json={"host": "registry-1.docker.io", "username": "alex", "token": "dckr_pat_secret"},
        headers=alice,
    )
    ghcr = await client.post(
        "/api/me/registry-credentials",
        json={"host": "ghcr.io", "username": "alex", "token": "ghp_x"},
        headers=alice,
    )
    assert hub.status_code == 201 and hub.json()["host"] == "docker.io"
    assert ghcr.status_code == 201 and ghcr.json()["host"] == "ghcr.io"
    assert "dckr_pat_secret" not in hub.text and "ghp_x" not in ghcr.text


async def test_ecr_cache_rejects_a_wrong_secret_and_rotation(client, auth, credential_key, monkeypatch):
    calls: list[str] = []

    def fake_token(self, parsed, cred):
        calls.append(cred.secret)
        if cred.secret != IAM_SECRET and cred.secret != "rotated-secret":
            raise ProviderError("auth_failed", "Amazon ECR refused the IAM credential")
        return _ecr_token()

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", fake_token)
    REGISTRY.auth_mode[ECR_HOST] = "basic"
    REGISTRY.expected_basic[ECR_HOST] = ("AWS", ECR_PASSWORD)
    provider = get("ecr")
    owner = DecryptedCredential(IAM_KEY, IAM_SECRET, credential_id="cred-a", owner_id="user-a")
    await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), owner, ("pull",))
    assert calls == [IAM_SECRET]
    with pytest.raises(ProviderError) as wrong:
        await provider.authenticate(
            provider.normalize_ref(f"{ECR_HOST}/team/brain"),
            DecryptedCredential(IAM_KEY, "WRONG-SECRET", credential_id="cred-a", owner_id="user-a"),
            ("pull",),
        )
    assert wrong.value.code == "auth_failed"
    assert calls == [IAM_SECRET, "WRONG-SECRET"]
    other = DecryptedCredential(IAM_KEY, IAM_SECRET, credential_id="cred-b", owner_id="user-b")
    await provider.authenticate(provider.normalize_ref(f"{ECR_HOST}/team/brain"), other, ("pull",))
    assert calls[-1] == IAM_SECRET and len(calls) == 3

    alice = await onboard(client, auth, "alice")
    created = await client.post(
        "/api/me/registry-credentials",
        json={
            "host": ECR_HOST,
            "username": IAM_KEY,
            "token": IAM_SECRET,
            "provider": "ecr",
            "repository": "team/brain",
        },
        headers=alice,
    )
    assert created.status_code == 201, created.text
    rotated = await client.patch(
        f"/api/me/registry-credentials/{created.json()['id']}",
        json={"token": "rotated-secret", "repository": "team/brain"},
        headers=alice,
    )
    assert rotated.status_code == 200, rotated.text
    assert "rotated-secret" in calls
    assert IAM_SECRET not in rotated.text


async def test_ecr_missing_expires_at_is_short_lived(credential_key, monkeypatch):
    def fake_token(self, parsed, cred):
        payload = _ecr_token()
        payload["authorizationData"][0].pop("expiresAt")
        return payload

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", fake_token)
    provider = get("ecr")
    auth = await provider.authenticate(
        provider.normalize_ref(f"{ECR_HOST}/team/brain"),
        DecryptedCredential(IAM_KEY, IAM_SECRET, credential_id="cred-a", owner_id="user-a"),
        ("pull",),
    )
    assert auth.expires_at is not None
    remaining = auth.expires_at - datetime.now(UTC)
    assert remaining <= timedelta(hours=1, minutes=1)
    assert remaining > timedelta(minutes=50)
