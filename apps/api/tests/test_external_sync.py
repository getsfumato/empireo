"""Conditional-HEAD polling and Harbor/HMAC webhooks for linked external brains."""

from __future__ import annotations

import hashlib
import hmac
import json
import time

import pytest
from cryptography.fernet import Fernet
from empireo_api.brains import clients, indexer
from empireo_api.db import Brain, BrainHead
from empireo_api.locks import reset_client
from empireo_api.registries.sync import poll_brain, poll_due_brains
from empireo_api.registries.webhook_auth import hmac_sha256_hex
from empireo_api.settings import settings
from sqlalchemy import select

from tests.fake_registry import REGISTRY
from tests.test_index import result
from tests.test_projects import onboard

DIGEST_A = "sha256:" + "ab" * 32
DIGEST_B = "sha256:" + "cd" * 32


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "credential_keys", [])


@pytest.fixture
async def redis_ready(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/15")
    reset_client()
    from empireo_api.locks import redis_client

    client = await redis_client()
    await client.flushdb()
    yield client
    await client.flushdb()
    reset_client()


def _index_result(digest: str):
    data = result()
    head = data.heads["latest"]
    head.manifest_digest = digest
    return data


async def _link(client, auth, monkeypatch, digest: str = DIGEST_A):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "docker.io", "username": "alex", "token": "dckr_pat_secret"},
            headers=alice,
        )
    ).json()

    def fake_external_access(repository, username=None, token=None, config=None):
        return clients.RegistryAccess(
            client=object(),
            repository=repository,
            display=repository,
            host=clients.host_of(repository),
            insecure=False,
            anonymous=not token,
        )

    def fake_fetch(access, tags):
        return _index_result(REGISTRY.manifest_digest)

    monkeypatch.setattr(clients, "external_access", fake_external_access)
    monkeypatch.setattr(indexer, "fetch_index", fake_fetch)
    REGISTRY.manifest_digest = digest
    linked = await client.post(
        "/api/projects/alice/facultad/brains/link",
        json={"repository": "docker.io/alex/brain", "credential_id": cred["id"]},
        headers=alice,
    )
    assert linked.status_code == 201, linked.text
    return alice, linked.json()


def _hmac_headers(secret: str, body: bytes, *, delivery: str = "del-1") -> dict[str, str]:
    stamp = str(int(time.time()))
    signature = hmac_sha256_hex(secret, f"{stamp}.".encode() + body)
    return {
        "X-Empireo-Timestamp": stamp,
        "X-Empireo-Signature-256": f"sha256={signature}",
        "X-Empireo-Delivery": delivery,
        "Content-Type": "application/json",
    }


async def test_unchanged_head_does_not_reindex(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    fetches = {"n": 0}
    alice, brain = await _link(client, auth, monkeypatch)
    original = indexer.fetch_index

    def counting(access, tags):
        fetches["n"] += 1
        return original(access, tags)

    monkeypatch.setattr(indexer, "fetch_index", counting)
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        outcome = await poll_brain(session, row, None)
        assert outcome == "unchanged"
        await session.refresh(row)
        assert row.sync_error_code is None and row.last_synced_at is not None
    assert fetches["n"] == 0
    heads = [req for req in REGISTRY.requests if req[0] == "HEAD"]
    assert heads, "polling must HEAD through the provider transport"


async def test_changed_digest_reindexes(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    REGISTRY.manifest_digest = DIGEST_B
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        row.sync_etag = DIGEST_A
        await session.commit()
        outcome = await poll_brain(session, row, None)
        assert outcome == "indexed"
        head = await session.get(BrainHead, {"brain_id": row.id, "tag": "latest"})
        assert head is not None and head.manifest_digest == DIGEST_B
        await session.refresh(row)
        assert row.sync_pending is False and row.sync_error_code is None


async def test_poll_backs_off_on_401_and_429(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    REGISTRY.unauthorized_heads.add("registry-1.docker.io")
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        assert await poll_brain(session, row, None) == "auth_failed"
        await session.refresh(row)
        assert row.sync_error_code == "auth_failed" and row.poll_failures == 1
        first_next = row.next_poll_at
        assert first_next is not None
    REGISTRY.unauthorized_heads.clear()
    REGISTRY.rate_limited.add("registry-1.docker.io")
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        row.next_poll_at = None
        await session.commit()
        outcome = await poll_brain(session, row, None)
        assert outcome == "rate_limited"
        await session.refresh(row)
        assert row.sync_error_code == "rate_limited"
        from datetime import timedelta

        from empireo_api.db.base import utcnow

        assert row.next_poll_at is not None
        assert row.next_poll_at > utcnow() + timedelta(seconds=90)


async def test_revoked_credential_backs_off(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        from empireo_api.db import RegistryCredential

        cred = await session.get(RegistryCredential, row.external_credential_id)
        cred.status = "auth_failed"
        await session.commit()
        assert await poll_brain(session, row, None) == "auth_failed"
        await session.refresh(row)
        assert row.next_poll_at is not None


async def test_recovery_after_registry_returns(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    REGISTRY.unreachable.add("registry-1.docker.io")
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        assert await poll_brain(session, row, None) in {"unreachable", "auth_failed"}
    REGISTRY.unreachable.clear()
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        row.next_poll_at = None
        await session.commit()
        assert await poll_brain(session, row, None) == "unchanged"
        await session.refresh(row)
        assert row.sync_error_code is None


async def test_manual_sync_still_works(client, auth, credential_key, monkeypatch, redis_ready):
    alice, _brain = await _link(client, auth, monkeypatch)
    r = await client.post("/api/b/alice/facultad/brain/sync", headers=alice)
    assert r.status_code == 200, r.text


async def test_webhook_secret_rotation_and_hmac(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    alice, brain = await _link(client, auth, monkeypatch)
    created = await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)
    assert created.status_code == 200, created.text
    secret = created.json()["secret"]
    assert secret and secret not in (await client.get("/api/b/alice/facultad/brain/webhook", headers=alice)).text
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    body = b"{}"
    ok = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body, headers=_hmac_headers(secret, body))
    assert ok.status_code == 202 and ok.json()["accepted"] == 1
    assert queued == [brain["id"]]
    missing = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body)
    assert missing.status_code == 401
    forged = await client.post(
        f"/api/webhooks/registry/{brain['id']}", content=body, headers=_hmac_headers("other-secret", body, delivery="x")
    )
    assert forged.status_code == 401
    rotated = await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)
    new_secret = rotated.json()["secret"]
    stale = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers=_hmac_headers(secret, body, delivery="after-rotate"),
    )
    assert stale.status_code == 401
    fresh = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers=_hmac_headers(new_secret, body, delivery="after-rotate-ok"),
    )
    assert fresh.status_code == 202
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        assert row.webhook_secret_ciphertext is not None
        assert secret.encode() not in row.webhook_secret_ciphertext
        assert new_secret.encode() not in row.webhook_secret_ciphertext


async def test_harbor_webhook_and_cross_brain(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    monkeypatch.setattr(settings, "allow_custom_external_registries", True)
    REGISTRY.harbor_hosts.add("harbor.acme.test")
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    await client.post("/api/projects", json={"slug": "p"}, headers=bob)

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
    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: _index_result(REGISTRY.manifest_digest))
    cred_a = (
        await client.post(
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
    ).json()
    cred_b = (
        await client.post(
            "/api/me/registry-credentials",
            json={
                "host": "harbor.acme.test",
                "username": "robot$team+other",
                "token": "robot-secret-b",
                "provider": "harbor",
                "repository": "team/other",
            },
            headers=bob,
        )
    ).json()
    brain_a = (
        await client.post(
            "/api/projects/alice/p/brains/link",
            json={"repository": "harbor.acme.test/team/brain", "credential_id": cred_a["id"], "slug": "brain"},
            headers=alice,
        )
    ).json()
    brain_b = (
        await client.post(
            "/api/projects/bob/p/brains/link",
            json={"repository": "harbor.acme.test/team/other", "credential_id": cred_b["id"], "slug": "other"},
            headers=bob,
        )
    ).json()
    secret_a = (await client.post("/api/b/alice/p/brain/webhook", headers=alice)).json()["secret"]
    secret_b = (await client.post("/api/b/bob/p/other/webhook", headers=bob)).json()["secret"]
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    payload = {
        "type": "PUSH_ARTIFACT",
        "occur_at": 1680501893,
        "event_data": {
            "resources": [{"digest": DIGEST_B, "tag": "latest"}],
            "repository": {"repo_full_name": "team/brain", "namespace": "team", "name": "brain"},
        },
    }
    body = json.dumps(payload).encode()
    ok = await client.post(
        f"/api/webhooks/registry/{brain_a['id']}",
        content=body,
        headers={"Authorization": f"Bearer {secret_a}", "Content-Type": "application/json"},
    )
    assert ok.status_code == 202 and ok.json()["accepted"] == 1
    stolen = await client.post(
        f"/api/webhooks/registry/{brain_a['id']}",
        content=body,
        headers={"Authorization": f"Bearer {secret_b}"},
    )
    assert stolen.status_code == 401
    other = await client.post(
        f"/api/webhooks/registry/{brain_b['id']}",
        content=body,
        headers={"Authorization": f"Bearer {secret_a}"},
    )
    assert other.status_code == 401
    mismatch = {
        **payload,
        "event_data": {**payload["event_data"], "repository": {"repo_full_name": "team/other"}},
    }
    ignored = await client.post(
        f"/api/webhooks/registry/{brain_a['id']}",
        content=json.dumps(mismatch).encode(),
        headers={"Authorization": f"Bearer {secret_a}"},
    )
    assert ignored.status_code == 202 and ignored.json()["accepted"] == 0
    pull = await client.post(
        f"/api/webhooks/registry/{brain_a['id']}",
        content=json.dumps({"type": "PULL_ARTIFACT", "event_data": {}}).encode(),
        headers={"Authorization": f"Bearer {secret_a}"},
    )
    assert pull.status_code == 202 and pull.json()["accepted"] == 0
    huge = await client.post(
        f"/api/webhooks/registry/{brain_a['id']}",
        content=b"x" * (settings.external_webhook_max_bytes + 10),
        headers={"Authorization": f"Bearer {secret_a}"},
    )
    assert huge.status_code == 413
    assert queued == [brain_a["id"]]


async def test_duplicate_webhook_is_coalesced(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    alice, brain = await _link(client, auth, monkeypatch)
    secret = (await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)).json()["secret"]
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    body = b"{}"
    headers = _hmac_headers(secret, body, delivery="same")
    first = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body, headers=headers)
    second = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body, headers=headers)
    assert first.status_code == 202 and first.json()["accepted"] == 1
    # The worker has not cleared sync_pending yet, so a retry is coalesced rather than dropped.
    assert second.status_code == 202 and second.json()["status"] == "coalesced"
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        row.sync_pending = False
        await session.commit()
    third = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body, headers=headers)
    assert third.status_code == 202 and third.json()["accepted"] == 1
    assert queued[0] == brain["id"]


async def test_failed_enqueue_keeps_pending(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    alice, brain = await _link(client, auth, monkeypatch)
    secret = (await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)).json()["secret"]

    async def boom(brain_id: str) -> None:
        raise RuntimeError("queue down")

    # Production path: no test hook, enqueue raises.
    monkeypatch.setattr("empireo_api.jobs.queue_external_sync", boom)
    body = b"{}"
    failed = await client.post(
        f"/api/webhooks/registry/{brain['id']}", content=body, headers=_hmac_headers(secret, body, delivery="q1")
    )
    assert failed.status_code == 503
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        assert row.sync_pending is True
    # A later poll drains the pending trigger even if the digest did not change.
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        row.next_poll_at = None
        await session.commit()
        outcome = await poll_brain(session, row, None)
        assert outcome == "indexed"
        await session.refresh(row)
        assert row.sync_pending is False


async def test_github_hmac_and_expired_timestamp(client, auth, credential_key, monkeypatch, redis_ready):
    alice, brain = await _link(client, auth, monkeypatch)
    secret = (await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)).json()["secret"]
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    body = b'{"ref":"latest"}'
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    ok = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers={"X-Hub-Signature-256": signature, "X-GitHub-Delivery": "gh-1"},
    )
    assert ok.status_code == 202
    stale = _hmac_headers(secret, body, delivery="old")
    stale["X-Empireo-Timestamp"] = str(int(time.time()) - 3600)
    stale["X-Empireo-Signature-256"] = "sha256=" + hmac_sha256_hex(
        secret, f"{stale['X-Empireo-Timestamp']}.".encode() + body
    )
    expired = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body, headers=stale)
    assert expired.status_code == 409
    assert queued == [brain["id"]]


async def test_poll_due_skips_hosted(session_factory, redis_ready):
    from empireo_api.db import Project, User

    async with session_factory() as session:
        user = User(clerk_user_id="poll-user", handle="poller")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        session.add(Brain(project_id=project.id, slug="hosted", repository="localhost/p-hosted", provider="hosted"))
        await session.commit()
        assert await poll_due_brains(session, None) == 0


async def test_webhook_secret_not_logged(client, auth, credential_key, monkeypatch, redis_ready, caplog):
    alice, brain = await _link(client, auth, monkeypatch)
    created = await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)
    secret = created.json()["secret"]
    body = b"{}"
    await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers=_hmac_headers("wrong", body, delivery="log-1"),
    )
    assert secret not in caplog.text
    revoked = await client.delete("/api/b/alice/facultad/brain/webhook", headers=alice)
    assert revoked.status_code == 204
    gone = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers=_hmac_headers(secret, body, delivery="log-2"),
    )
    assert gone.status_code == 401
    unknown = await client.post("/api/webhooks/registry/00000000-0000-4000-8000-000000000099", content=body)
    unconfigured = await client.post(f"/api/webhooks/registry/{brain['id']}", content=body)
    assert unknown.status_code == unconfigured.status_code == 401
    assert (
        unknown.json()["detail"]
        == unconfigured.json()["detail"]
        == {
            "code": "webhook_unauthenticated",
            "message": "webhook authentication failed",
        }
    )


async def test_failed_index_is_retried(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    REGISTRY.manifest_digest = DIGEST_B

    def boom(access, tags):
        from empireo_api.brains.indexer import IndexResult

        failed = IndexResult()
        failed.errors["tags"] = "boom"
        return failed

    monkeypatch.setattr(indexer, "fetch_index", boom)
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        before = row.sync_etag
        assert await poll_brain(session, row, None) == "index_failed"
        await session.refresh(row)
        assert row.sync_error_code == "index_failed"
        assert row.sync_pending is True
        assert row.sync_etag == before
        row.next_poll_at = None
        await session.commit()

    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: _index_result(REGISTRY.manifest_digest))
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        assert await poll_brain(session, row, None) == "indexed"
        head = await session.get(BrainHead, {"brain_id": row.id, "tag": "latest"})
        assert head is not None and head.manifest_digest == DIGEST_B
        await session.refresh(row)
        assert row.sync_error_code is None and row.sync_pending is False


async def test_pending_sync_respects_backoff(client, auth, session_factory, credential_key, monkeypatch, redis_ready):
    await _link(client, auth, monkeypatch)
    REGISTRY.unauthorized_heads.add("registry-1.docker.io")
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        row.sync_pending = True
        row.next_poll_at = None
        await session.commit()
        assert await poll_brain(session, row, None) == "auth_failed"
        await session.refresh(row)
        assert row.sync_pending is True
        assert row.next_poll_at is not None
        due = await poll_due_brains(session, None)
        assert due == 0
        await session.refresh(row)
        assert row.poll_failures == 1


async def test_webhook_during_index_stays_pending(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    await _link(client, auth, monkeypatch)
    REGISTRY.manifest_digest = DIGEST_B
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        brain_id = row.id

        from empireo_api.registries import sync as sync_mod
        from empireo_api.registries.sync import mark_pending

        original = sync_mod.index_brain

        async def wrapped(index_session, brain, key, tags=None):
            async with session_factory() as other:
                pending = await other.get(Brain, brain_id)
                await mark_pending(other, pending)
            return await original(index_session, brain, key, tags)

        monkeypatch.setattr(sync_mod, "index_brain", wrapped)
        monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: _index_result(REGISTRY.manifest_digest))
        assert await poll_brain(session, row, None) == "indexed"
        await session.refresh(row)
        assert row.sync_pending is True


async def test_github_replay_ignores_unsigned_delivery_id(client, auth, credential_key, monkeypatch, redis_ready):
    alice, brain = await _link(client, auth, monkeypatch)
    secret = (await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)).json()["secret"]
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    body = b'{"ref":"latest"}'
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    first = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers={"X-Hub-Signature-256": signature, "X-GitHub-Delivery": "replay-1"},
    )
    second = await client.post(
        f"/api/webhooks/registry/{brain['id']}",
        content=body,
        headers={"X-Hub-Signature-256": signature, "X-GitHub-Delivery": "replay-2"},
    )
    assert first.status_code == 202 and first.json()["accepted"] == 1
    assert second.status_code == 202 and second.json()["accepted"] == 1
    assert queued[0] == brain["id"]


async def test_dockerhub_head_429_honours_retry_after(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    await _link(client, auth, monkeypatch)
    REGISTRY.head_status["registry-1.docker.io"] = 429
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        assert await poll_brain(session, row, None) == "rate_limited"
        await session.refresh(row)
        assert row.sync_error_code == "rate_limited"
        assert row.next_poll_at is not None
        from datetime import timedelta

        from empireo_api.db.base import utcnow

        assert row.next_poll_at > utcnow() + timedelta(seconds=90)


async def test_ghcr_head_429_returns_retry_after(credential_key):
    from empireo_api.registries.providers import DecryptedCredential, get

    REGISTRY.head_status["ghcr.io"] = 429
    provider = get("ghcr")
    ref = provider.normalize_ref("ghcr.io/acme/brain")
    auth = await provider.authenticate(ref, DecryptedCredential("alex", "ghp_x"), ("pull",))
    head = await provider.head_manifest(ref, "latest", auth)
    assert head.status == 429
    assert head.retry_after == 120


async def test_webhook_reindex_honours_retry_after(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    from datetime import timedelta

    from empireo_api.db.base import utcnow
    from empireo_api.registries.sync import reindex_brain

    await _link(client, auth, monkeypatch)
    REGISTRY.head_status["registry-1.docker.io"] = 429
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        assert await reindex_brain(session, row, None) == "rate_limited"
        await session.refresh(row)
        assert row.sync_error_code == "rate_limited"
        assert row.next_poll_at is not None
        assert row.next_poll_at > utcnow() + timedelta(seconds=90)


async def test_ecr_head_quotes_if_none_match(credential_key, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from empireo_api.registries.providers import DecryptedCredential, get
    from empireo_api.registries.providers.ecr import reset_token_cache

    host = "123456789012.dkr.ecr.us-east-1.amazonaws.com"

    def fake_token(self, parsed, cred):
        import base64

        blob = base64.b64encode(b"AWS:ecr-temporary-password").decode()
        return {
            "authorizationData": [
                {
                    "authorizationToken": blob,
                    "expiresAt": datetime.now(UTC) + timedelta(hours=12),
                    "proxyEndpoint": f"https://{host}",
                }
            ]
        }

    monkeypatch.setattr("empireo_api.registries.providers.ecr.EcrProvider._call_get_authorization_token", fake_token)
    REGISTRY.auth_mode[host] = "basic"
    REGISTRY.expected_basic[host] = ("AWS", "ecr-temporary-password")
    provider = get("ecr")
    cred = DecryptedCredential("AKIAEXAMPLEKEYID01", "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY")
    auth = await provider.authenticate(provider.normalize_ref(f"{host}/team/brain"), cred, ("pull",))
    await provider.head_manifest(provider.normalize_ref(f"{host}/team/brain"), "latest", auth, DIGEST_A)
    assert REGISTRY.if_none_match[-1] == f'"{DIGEST_A}"'
    reset_token_cache()


async def test_partial_default_tag_failure_does_not_advance_validator(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    await _link(client, auth, monkeypatch)
    REGISTRY.manifest_digest = DIGEST_B

    def partial(access, tags):
        data = _index_result(DIGEST_B)
        other = data.heads.pop("latest")
        other.tag = "v2"
        data.heads["v2"] = other
        data.errors["latest"] = "boom"
        return data

    monkeypatch.setattr(indexer, "fetch_index", partial)
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        before = row.sync_etag
        assert await poll_brain(session, row, None) == "index_failed"
        await session.refresh(row)
        assert row.sync_error_code == "index_failed"
        assert row.sync_pending is True
        assert row.sync_etag == before
        head = await session.get(BrainHead, {"brain_id": row.id, "tag": "latest"})
        assert head is not None and head.manifest_digest == DIGEST_A


async def test_webhook_job_does_not_requeue_after_failure(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    from empireo_api import jobs
    from empireo_api.registries.sync import mark_pending

    await _link(client, auth, monkeypatch)
    REGISTRY.unauthorized_heads.add("registry-1.docker.io")
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "queue_external_sync", capture)
    async with session_factory() as session:
        row = (await session.execute(select(Brain).where(Brain.slug == "brain"))).scalar_one()
        await mark_pending(session, row)
        brain_id = str(row.id)
    await jobs.job_sync_external({}, brain_id)
    await jobs.job_sync_external({}, brain_id)
    assert queued == []
    async with session_factory() as session:
        row = await session.get(Brain, brain_id)
        assert row.sync_pending is True
        assert row.sync_error_code == "auth_failed"
        assert row.next_poll_at is not None


async def test_repeated_identical_body_is_accepted_after_sync(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    alice, brain = await _link(client, auth, monkeypatch)
    secret = (await client.post("/api/b/alice/facultad/brain/webhook", headers=alice)).json()["secret"]
    queued: list[str] = []

    async def capture(brain_id: str) -> None:
        queued.append(brain_id)

    client._transport.app.state.external_sync = capture  # type: ignore[attr-defined]
    body = b"{}"
    first = await client.post(
        f"/api/webhooks/registry/{brain['id']}", content=body, headers=_hmac_headers(secret, body, delivery="a")
    )
    assert first.status_code == 202 and first.json()["accepted"] == 1
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        row.sync_pending = False
        await session.commit()
    second = await client.post(
        f"/api/webhooks/registry/{brain['id']}", content=body, headers=_hmac_headers(secret, body, delivery="b")
    )
    assert second.status_code == 202 and second.json()["accepted"] == 1
    async with session_factory() as session:
        row = await session.get(Brain, brain["id"])
        assert row.sync_pending is True
    assert queued == [brain["id"], brain["id"]]


async def test_polling_off_does_not_starve_pending(
    client, auth, session_factory, credential_key, monkeypatch, redis_ready
):
    monkeypatch.setattr(settings, "external_poll_interval_seconds", 0)
    monkeypatch.setattr(settings, "external_poll_batch", 1)
    await _link(client, auth, monkeypatch)
    alice_headers = await onboard(client, auth, "alice")
    # A second linked brain that is older and not pending must not fill the only batch slot.
    from empireo_api.db import Brain as BrainRow

    async with session_factory() as session:
        first = (await session.execute(select(BrainRow).where(BrainRow.slug == "brain"))).scalar_one()
        first.next_poll_at = None
        first.sync_pending = False
        pending = BrainRow(
            project_id=first.project_id,
            slug="later",
            provider="external",
            repository="docker.io/alex/later",
            external_credential_id=first.external_credential_id,
            sync_pending=True,
            next_poll_at=None,
        )
        session.add(pending)
        await session.commit()
        pending_id = pending.id
    async with session_factory() as session:
        checked = await poll_due_brains(session, None)
        assert checked == 1
        row = await session.get(BrainRow, pending_id)
        assert row.sync_pending is False or row.last_synced_at is not None or row.sync_error_code is not None
    del alice_headers
