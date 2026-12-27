from __future__ import annotations

from empireo_api.settings import settings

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
    assert r.json()["accepted"] == 1 and app.state.reindex_calls == [(f"{settings.registry_host}/alice/p-b", ["v1"])]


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
