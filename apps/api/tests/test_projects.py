from __future__ import annotations

from empireo_api.settings import settings


async def onboard(client, auth, name: str) -> dict[str, str]:
    h = auth(f"user_{name}")
    assert (await client.post("/api/me/onboarding", json={"handle": name}, headers=h)).status_code == 200
    return h


async def test_project_and_brain_lifecycle(client, auth):
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    r = await client.post("/api/projects", json={"slug": "Facultad", "description": "d"}, headers=alice)
    assert r.status_code == 201, r.text
    assert r.json()["slug"] == "facultad" and r.json()["role"] == "owner" and r.json()["owner"] == "alice"
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)).status_code == 409
    assert (await client.post("/api/projects", json={"slug": "bad slug"}, headers=alice)).status_code == 422

    r = await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    assert r.status_code == 201, r.text
    assert r.json()["repository"] == f"{settings.registry_host}/alice/facultad-simulacion" and r.json()["head"] is None
    r = await client.post("/api/projects/alice/facultad/brains", json={"slug": "secreto"}, headers=alice)
    assert r.status_code == 201 and r.json()["visibility"] == "private"
    assert (
        await client.post("/api/projects/alice/facultad/brains", json={"slug": "simulacion"}, headers=alice)
    ).status_code == 409
    # bob cannot create brains in alice's project
    assert (
        await client.post("/api/projects/alice/facultad/brains", json={"slug": "x"}, headers=bob)
    ).status_code == 403

    # listing: alice sees it; bob does not until he is a member
    assert [p["slug"] for p in (await client.get("/api/projects", headers=alice)).json()] == ["facultad"]
    assert (await client.get("/api/projects", headers=bob)).json() == []
    r = await client.post(
        "/api/projects/alice/facultad/members", json={"handle": "bob", "role": "reader"}, headers=alice
    )
    assert r.status_code == 201
    mine = (await client.get("/api/projects", headers=bob)).json()
    assert [p["slug"] for p in mine] == ["facultad"] and mine[0]["role"] == "reader"
    assert sorted(b["slug"] for b in mine[0]["brains"]) == ["secreto", "simulacion"]

    # a stranger (and an anonymous visitor) sees only the public brain
    anon = (await client.get("/api/projects/alice/facultad")).json()
    assert anon["role"] is None and [b["slug"] for b in anon["brains"]] == ["simulacion"]
    assert (await client.get("/api/b/alice/facultad/secreto")).status_code == 404
    assert (await client.get("/api/b/alice/facultad/secreto", headers=bob)).status_code == 200
    assert (
        (await client.get("/api/b/alice/facultad/simulacion"))
        .json()["pull_reference"]
        .endswith("alice/facultad-simulacion")
    )

    # visibility changes: owner yes, reader no, stranger 404
    assert (
        await client.patch("/api/b/alice/facultad/secreto", json={"visibility": "public"}, headers=bob)
    ).status_code == 403
    bad_tag = await client.patch("/api/b/alice/facultad/secreto", json={"default_tag": "v1 && x"}, headers=alice)
    assert bad_tag.status_code == 422
    # a blank default tag still means latest, and a padded one is trimmed, as before the pattern
    cleared = await client.patch("/api/b/alice/facultad/secreto", json={"default_tag": " "}, headers=alice)
    assert cleared.status_code == 200 and cleared.json()["default_tag"] == "latest"
    padded = await client.patch("/api/b/alice/facultad/secreto", json={"default_tag": " v1 "}, headers=alice)
    assert padded.status_code == 200 and padded.json()["default_tag"] == "v1"
    r = await client.patch("/api/b/alice/facultad/secreto", json={"visibility": "public"}, headers=alice)
    assert r.status_code == 200 and r.json()["visibility"] == "public"
    assert (await client.get("/api/b/alice/facultad/secreto")).status_code == 200

    # members: only the owner edits them
    assert (
        await client.post(
            "/api/projects/alice/facultad/members", json={"handle": "alice", "role": "reader"}, headers=bob
        )
    ).status_code == 403
    assert (await client.delete("/api/projects/alice/facultad/members/bob", headers=alice)).status_code == 204
    assert (await client.get("/api/projects", headers=bob)).json() == []


async def test_private_project_is_invisible_to_strangers(client, auth):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "hidden"}, headers=alice)
    await client.post("/api/projects/alice/hidden/brains", json={"slug": "b"}, headers=alice)
    assert (await client.get("/api/projects/alice/hidden")).status_code == 404
    assert (await client.get("/api/projects/alice/hidden", headers=alice)).status_code == 200
