from __future__ import annotations

import asyncio

from empireo_api.db import RegistryEvent
from empireo_api.settings import settings
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.test_projects import onboard

HOOK = {"Authorization": f"Bearer {settings.registry_hook_secret}"}
MANIFEST = "application/vnd.oci.image.manifest.v1+json"


def event(eid: str, repo: str, tag: str | None, media_type: str = MANIFEST, action: str = "push") -> dict:
    target = {"mediaType": media_type, "digest": "sha256:" + "ab" * 32, "repository": repo, "size": 10}
    if tag:
        target["tag"] = tag
    return {
        "id": eid,
        "timestamp": "2026-10-22T00:00:00Z",
        "action": action,
        "target": target,
        "actor": {"name": "alice"},
    }


async def test_hook_requires_secret(client):
    assert (await client.post("/hooks/registry", json={"events": []})).status_code == 401
    assert (await client.post("/hooks/registry", json={"nope": 1}, headers=HOOK)).status_code == 400


async def test_manifest_push_schedules_reindex(client, app, auth):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    await client.post("/api/projects/alice/p/brains", json={"slug": "b"}, headers=alice)
    events = [
        event("e1", "alice/p-b", "latest"),
        event("e2", "alice/p-b", None, media_type="application/octet-stream"),  # a blob: ignored
        event("e3", "alice/p-b", "latest", action="pull"),  # not a push: ignored
        event("e4", "alice/p-b", None),  # a referrer: every tag
    ]
    r = await client.post("/hooks/registry", json={"events": events}, headers=HOOK)
    assert r.status_code == 202 and r.json()["accepted"] == 2
    assert app.state.reindex_calls == [(f"{settings.registry_host}/alice/p-b", None)]
    # the same event again is not re-accepted
    r = await client.post("/hooks/registry", json={"events": [event("e1", "alice/p-b", "latest")]}, headers=HOOK)
    assert r.json()["accepted"] == 0
    app.state.reindex_calls.clear()
    r = await client.post("/hooks/registry", json={"events": [event("e5", "alice/p-b", "v1")]}, headers=HOOK)
    # the first dispatch is still claimed, so the new tag coalesces into that job
    assert r.json()["accepted"] == 1 and app.state.reindex_calls == []


async def test_one_push_with_referrer_notifications_runs_at_most_one_index(client, app, auth):
    """A dist push notifies once per manifest. Those deliveries must share one index job."""
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    await client.post("/api/projects/alice/p/brains", json={"slug": "b"}, headers=alice)
    repository = f"{settings.registry_host}/alice/p-b"
    deliveries = [
        event("push-latest", "alice/p-b", "latest"),
        event("push-sig-1", "alice/p-b", None),
        event("push-sig-2", "alice/p-b", None),
        event("push-sig-3", "alice/p-b", None),
        event("push-sig-4", "alice/p-b", None),
    ]
    for payload in deliveries:
        response = await client.post("/hooks/registry", json={"events": [payload]}, headers=HOOK)
        assert response.status_code == 202
        assert response.json()["accepted"] == 1
    jobs = [call for call in app.state.reindex_calls if call[0] == repository]
    assert len(jobs) <= 1


async def test_authorized_bytes_per_owner(client, auth, session_factory):
    from empireo_api.db.models import UsageEvent, User
    from sqlalchemy import select

    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "p"}, headers=alice)
    for slug, visibility in [("pub", "public"), ("priv", "private")]:
        await client.post("/api/projects/alice/p/brains", json={"slug": slug, "visibility": visibility}, headers=alice)
        original = event(slug, "alice/p-" + slug, None, "application/octet-stream", "pull")
        original["actor"] = {"name": "bob"}
        retry = {**original, "id": slug + "retry"}
        r = await client.post("/hooks/registry", json={"events": [original, original, retry]}, headers=HOOK)
        assert r.json()["accepted"] == 1
    async with session_factory() as session:
        rows = (await session.scalars(select(UsageEvent))).all()
        owner = await session.scalar(select(User.id).where(User.handle == "alice"))
        assert len(rows) == 2
        assert all(row.user_id == owner and row.quantity == 10 and row.sent_at is None for row in rows)
        assert {row.details["billable"] for row in rows} == {True, False}


async def test_the_hook_refuses_a_wrong_or_empty_secret(client, monkeypatch):
    for given in ("", "Bearer", "Bearer ", "Bearer wrong", HOOK["Authorization"] + "x"):
        r = await client.post("/hooks/registry", json={"events": []}, headers={"Authorization": given})
        assert r.status_code == 401, given
    r = await client.post("/hooks/registry", json={"events": []}, headers={"Authorization": "Bearer ñ".encode()})
    assert r.status_code == 401
    # an unset secret is not a password
    monkeypatch.setattr(settings, "registry_hook_secret", "")
    r = await client.post("/hooks/registry", json={"events": []}, headers={"Authorization": "Bearer "})
    assert r.status_code == 401


async def test_a_failed_queue_does_not_drop_the_index(app, session_factory):
    """Marking the event processed before the job is queued loses the push when enqueue fails."""

    async def boom(repository, tags, key):
        raise RuntimeError("redis down")

    app.state.reindex = boom
    payload = {"events": [event("lost-index", "alice/p-b", "latest")]}
    async with AsyncClient(transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as raw:
        failed = await raw.post("/hooks/registry", json=payload, headers=HOOK)
        assert failed.status_code == 500
        async with session_factory() as session:
            row = await session.get(RegistryEvent, "lost-index")
            assert row is not None
            assert row.processed_at is None

        queued: list[tuple[str, list[str] | None]] = []

        async def capture(repository, tags, key):
            queued.append((repository, tags))

        app.state.reindex = capture
        retry = await raw.post("/hooks/registry", json=payload, headers=HOOK)
        assert retry.status_code == 202
        assert queued == [(f"{settings.registry_host}/alice/p-b", ["latest"])]


async def test_concurrent_duplicate_deliveries_do_not_fail(client, app, session_factory, monkeypatch):
    """Two overlapping deliveries of the same event store one row and enqueue one job."""
    barrier = asyncio.Barrier(2)
    seen: set[int] = set()
    inserted: set[int] = set()
    original_get = AsyncSession.get
    original_scalar = AsyncSession.scalar

    async def arrive(session) -> None:
        ident = id(session)
        if ident in seen:
            return
        seen.add(ident)
        await barrier.wait()

    async def gated_get(self, entity, ident, *args, **kwargs):
        row = await original_get(self, entity, ident, *args, **kwargs)
        # Old code reads first. Wait after the lookup so both sessions have seen the same table.
        if entity is RegistryEvent and id(self) not in inserted:
            await arrive(self)
        return row

    async def gated_scalar(self, statement, *args, **kwargs):
        # New code inserts first. Wait before the insert so both writes overlap, without holding the row lock.
        await arrive(self)
        inserted.add(id(self))
        return await original_scalar(self, statement, *args, **kwargs)

    monkeypatch.setattr(AsyncSession, "get", gated_get)
    monkeypatch.setattr(AsyncSession, "scalar", gated_scalar)
    payload = {"events": [event("dup-race", "alice/p-b", "latest")]}
    first, second = await asyncio.gather(
        client.post("/hooks/registry", json=payload, headers=HOOK),
        client.post("/hooks/registry", json=payload, headers=HOOK),
        return_exceptions=True,
    )
    assert not isinstance(first, BaseException) and not isinstance(second, BaseException)
    assert first.status_code == 202 and second.status_code == 202
    assert sorted([first.json()["accepted"], second.json()["accepted"]]) == [0, 1]
    async with session_factory() as session:
        row = await original_get(session, RegistryEvent, "dup-race")
        assert row is not None
    assert app.state.reindex_calls == [(f"{settings.registry_host}/alice/p-b", ["latest"])]
