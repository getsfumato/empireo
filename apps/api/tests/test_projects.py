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


async def test_single_lookup_does_not_hydrate_siblings(client, auth, session_factory, engine):
    from empireo_api.db import Brain, Project
    from empireo_api.projects.service import require_brain
    from sqlalchemy import event, select

    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", headers=headers, json={"slug": "one"})).is_success
    counts = []
    for start, end in [(0, 1), (1, 100)]:
        async with session_factory() as session:
            project_id = await session.scalar(select(Project.id))
            session.add_all(
                Brain(project_id=project_id, slug=f"b{i}", repository=f"example.org/alice/b{i}", visibility="public")
                for i in range(start, end)
            )
            await session.commit()
        statements = []

        def observe(_conn, _cursor, statement, *_args, statements=statements):
            statements.append(statement)

        loaded = []

        def on_load(brain, _context, loaded=loaded):
            loaded.append(brain.slug)

        event.listen(engine.sync_engine, "before_cursor_execute", observe)
        event.listen(Brain, "load", on_load)
        try:
            async with session_factory() as session:
                await require_brain(session, "alice", "one", "b0", None)
        finally:
            event.remove(Brain, "load", on_load)
            event.remove(engine.sync_engine, "before_cursor_execute", observe)
        assert loaded == ["b0"]
        counts.append(len(statements))
    assert counts[0] == counts[1] <= 5


async def test_selected_tag_and_usage_hydration(client, auth, session_factory):
    from empireo_api.db import Brain, BrainHead, Project
    from empireo_api.projects.service import require_brain
    from empireo_api.usage import record_pull
    from sqlalchemy import event, select

    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", headers=headers, json={"slug": "one"})).is_success
    ref = "example.org/alice/book"
    async with session_factory() as session:
        book = Brain(
            project_id=await session.scalar(select(Project.id)), slug="book", repository=ref, visibility="public"
        )
        book.heads = [BrainHead(tag=f"v{i}", manifest_digest="a", snapshot_digest="b") for i in range(100)]
        session.add(book)
        await session.commit()
    async with session_factory() as session:
        loaded = []
        event.listen(session.sync_session, "loaded_as_persistent", lambda _, obj: loaded.append(obj))
        await require_brain(session, "alice", "one", "book", None, single_head=True, tag="v5")
        assert [obj.tag for obj in loaded if isinstance(obj, BrainHead)] == ["v5"]
    async with session_factory() as session:
        events = []
        event.listen(session.sync_session, "loaded_as_persistent", lambda _, obj: events.append(obj))
        await record_pull(
            session, ref, {"timestamp": "2026-01-01T10:00:00Z", "id": "a", "target": {"size": 1, "digest": "a"}}
        )
        assert not events


async def test_a_repository_name_is_given_out_once(client, auth, session_factory):
    from empireo_api.db import Brain
    from sqlalchemy import delete

    alice = await onboard(client, auth, "alice")
    for slug in ("a", "a-b"):
        assert (await client.post("/api/projects", json={"slug": slug}, headers=alice)).status_code == 201

    async def create(project: str, slug: str):
        r = await client.post(f"/api/projects/alice/{project}/brains", json={"slug": slug}, headers=alice)
        return r.status_code, r.json().get("detail", {}).get("code")

    assert await create("a-b", "c") == (201, None)
    assert await create("a-b", "c") == (409, "brain_exists")
    # a + b-c spells alice/a-b-c too
    assert await create("a", "b-c") == (409, "repository_taken")
    # the brain goes, its tags stay in the registry: nobody inherits them, not even under the same slugs
    async with session_factory() as session:
        await session.execute(delete(Brain))
        await session.commit()
    assert await create("a", "b-c") == (409, "repository_taken")
    assert await create("a-b", "c") == (409, "repository_taken")
    assert await create("a", "c") == (201, None)
