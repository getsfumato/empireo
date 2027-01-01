from __future__ import annotations

import asyncio
import threading
from datetime import UTC, datetime, timedelta
from functools import wraps
from pathlib import Path

import pytest
from boltzmann.identity.digest import OciDigest
from boltzmann.store.oci_layout import OciLayoutStore
from empireo_api.brains.indexer import apply_index
from empireo_api.brains.reader import cache
from empireo_api.brains.reader import router as reader_router
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, User, get_session
from empireo_api.settings import settings
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.conftest import TEST_URL
from tests.test_index import HEAD, result
from tests.test_projects import onboard

BLOCK = "sha256:" + "ab" * 32
BLOB = str(OciDigest.of(b"%PDF-1.4 fake"))
LARGE = str(OciDigest.of(b"x" * (600 * 1024)))


class FakeService:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def blocks(self, memory_type, *, limit=100, offset=0, contains=None):
        self.calls.append(("blocks", memory_type, limit, offset, contains))
        rows = [
            {
                "block_id": BLOCK,
                "memory_type": memory_type,
                "title": "Variables exógenas",
                "detail": "",
                "kind": "concept",
                "resolvable": True,
                "authorship": {"claims": []},
            }
        ]
        return {
            "memory_type": memory_type,
            "root": "sha256:" + "ee" * 32,
            "block_count": 1,
            "matched": 1,
            "offset": offset,
            "limit": limit,
            "rows": rows,
            "truncated": False,
        }

    def resolve(self, block_id):
        return {
            "block_id": block_id,
            "memory_type": "semantic",
            "schema_version": 3,
            "payload": {"kind": "concept", "label": "Variables exógenas"},
        }

    def related(self, block_id, *, limit=50):
        return {
            "block": block_id,
            "records": [
                {
                    "block_id": "sha256:" + "11" * 32,
                    "record": {
                        "record_type": "derivation",
                        "derived_from": [BLOB],
                        "actor": {"id": "a@b", "kind": "human"},
                    },
                }
            ],
            "count": 1,
        }

    def has_content(self, digest):
        return digest in (BLOB, LARGE)

    def content(self, digest):
        return b"%PDF-1.4 fake" if digest == BLOB else b"x" * (600 * 1024)

    def catalog_tree(self):
        return {
            "schema": 1,
            "schemes": [
                {
                    "name": "tipo",
                    "classes": [
                        {
                            "reference": "tipo/Ejercicios",
                            "class_id": "sha256:" + "22" * 32,
                            "label": "Ejercicios",
                            "sources": [BLOB],
                        }
                    ],
                }
            ],
            "unclassified": [],
            "source_count": 1,
        }

    def catalog_browse(self, classes):
        return {"classes": classes, "nodes": [], "sources": [BLOB], "source_rows": [{"block_id": BLOB, "title": "tp2"}]}

    def catalog_sources(self, reference=None, *, membership="effective", limit=80, offset=0):
        self.calls.append(("catalog_sources", reference, membership, limit, offset))
        return {
            "reference": reference,
            "class_id": "sha256:" + "22" * 32,
            "membership": membership,
            "rows": [{"block_id": BLOB, "title": "tp2"}],
            "matched": 1,
            "offset": offset,
            "limit": limit,
            "truncated": False,
        }

    def search(self, text, *, memory_types=None, limit=10):
        self.calls.append(("search", text, memory_types, limit))
        return {
            "matches": [{"block_id": BLOCK, "memory_type": "semantic", "score": "0.9", "verified": True}],
            "all_verified": True,
            "verified_against": {},
        }

    def history(self, *, limit=None, offset=0):
        self.calls.append(("history", limit))
        commits = [
            {
                "digest": HEAD,
                "parents": [],
                "created_at": "2026-10-13T12:32:08Z",
                "block_count": 988,
                "actors": [{"id": "a@b"}],
                "authenticity": "authorized",
                "authorized": True,
                "integrity": True,
                "head": True,
            },
            {
                "digest": "sha256:" + "11" * 32,
                "parents": [HEAD],
                "created_at": "2026-10-12T12:32:08Z",
                "block_count": 10,
                "actors": [],
                "authenticity": "unsigned",
                "authorized": False,
                "integrity": True,
                "head": False,
            },
        ]
        return {"commits": commits if limit is None else commits[offset : offset + limit]}


@pytest.fixture
async def installed(client, auth, session_factory, monkeypatch, tmp_path):
    """alice's public brain, indexed, with a ready install whose service is a fake."""
    store = OciLayoutStore(tmp_path / "brain")
    store.put_bytes(b"%PDF-1.4 fake")
    store.put_bytes(b"x" * (600 * 1024))
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    res = result()
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        await apply_index(session, brain, res)
        session.add(
            BrainInstall(
                manifest_digest=res.heads["latest"].manifest_digest,
                repository=brain.repository,
                signature_refs=[s.referrer_digest for s in res.heads["latest"].signatures],
                tag="latest",
                path=str(tmp_path),
                state="ready",
                snapshot_digest=HEAD,
                integrity=True,
                block_count=988,
                roots={},
                authenticity={"state": "authorized", "required_scopes": ["commit"]},
            )
        )
        await session.commit()
    fake = FakeService()

    async def fake_service_for(row):
        return fake

    monkeypatch.setattr(cache, "service_for", fake_service_for)
    return fake, alice


async def test_install_state_and_deep_routes(client, installed):
    fake, alice = installed
    base = "/api/b/alice/facultad/simulacion"
    r = await client.get(f"{base}/install")
    assert r.status_code == 200 and r.json()["state"] == "ready" and r.json()["integrity"] is True
    overview = (await client.get(base)).json()
    assert overview["install"]["state"] == "ready" and overview["install"]["authenticity"]["state"] == "authorized"

    r = await client.get(f"{base}/modules/semantic/blocks?limit=5&offset=10&contains=var")
    assert r.status_code == 200 and r.json()["rows"][0]["block_id"] == BLOCK
    assert fake.calls[-1] == ("blocks", "semantic", 5, 10, "var")
    assert (await client.get(f"{base}/modules/nope/blocks")).status_code == 404

    r = await client.get(f"{base}/blocks/{BLOCK}")
    assert (
        r.status_code == 200 and r.json()["block"]["payload"]["kind"] == "concept" and r.json()["related"]["count"] == 1
    )
    assert (await client.get(f"{base}/blocks/not-a-digest")).status_code == 422

    r = await client.get(f"{base}/content/{BLOB}?media_type=application/pdf&name=tp2.pdf")
    assert (
        r.status_code == 200
        and r.headers["content-type"].startswith("application/pdf")
        and 'inline; filename="tp2.pdf"' in r.headers["content-disposition"]
        and r.headers["content-security-policy"] == "default-src 'none'"
        and "sandbox" not in r.headers["content-security-policy"]
    )
    r = await client.get(f"{base}/content/{LARGE}?media_type=application/octet-stream")
    assert r.headers["content-disposition"].startswith("attachment")
    r = await client.get(f"{base}/content/{BLOB}?media_type=text/html;x")
    assert r.headers["content-disposition"].startswith("attachment") and "text/html" not in r.headers["content-type"]
    html = await client.get(f"{base}/content/{BLOB}?media_type=text/html")
    assert (
        html.headers["content-type"].startswith("text/plain")
        and "text/html" not in html.headers["content-type"]
        and html.headers["content-disposition"].startswith("attachment")
        and "sandbox" in html.headers["content-security-policy"]
        and html.headers["x-content-type-options"] == "nosniff"
    )
    svg = await client.get(f"{base}/content/{BLOB}?media_type=image/svg+xml")
    assert (
        svg.headers["content-disposition"].startswith("attachment")
        and svg.headers["content-type"].startswith("application/octet-stream")
        and "image/svg" not in svg.headers["content-type"]
        and "sandbox" in svg.headers["content-security-policy"]
    )
    markdown = await client.get(f"{base}/content/{BLOB}?media_type=text/markdown;%20charset=utf-8")
    assert (
        markdown.headers["content-type"].startswith("text/plain")
        and "charset=utf-8" in markdown.headers["content-type"]
        and markdown.headers["content-disposition"].startswith("inline")
    )
    traversed = await client.get(f"{base}/content/../../me/tokens")
    encoded = await client.get(f"{base}/content/..%2F..%2Fme%2Ftokens")
    assert traversed.status_code != 200 and encoded.status_code in (404, 422)
    assert b"%PDF" not in traversed.content and b"%PDF" not in encoded.content
    png = await client.get(f"{base}/content/{BLOB}?media_type=image/png")
    assert png.headers["content-type"].startswith("image/png") and png.headers["content-disposition"].startswith(
        "inline"
    )

    assert (await client.get(f"{base}/catalog")).json()["schemes"][0]["name"] == "tipo"
    assert (await client.get(f"{base}/catalog/class?reference=tipo/Ejercicios")).json()["source_rows"][0][
        "title"
    ] == "tp2"
    sources = await client.get(f"{base}/catalog/sources?reference=tipo/Ejercicios&membership=direct&limit=1")
    assert sources.status_code == 200
    assert sources.json()["rows"][0]["title"] == "tp2"
    huge = "9223372036854775808"
    assert (await client.get(f"{base}/catalog/sources?reference=tipo/Ejercicios&offset={huge}")).status_code == 422
    assert (await client.get(f"{base}/catalog/sources?membership=unclassified&offset={huge}")).status_code == 422
    assert (await client.get(f"{base}/catalog/sources?membership=unclassified&reference=nope/nope")).status_code == 422

    r = await client.post(
        f"{base}/search", json={"text": "variables", "memory_types": ["semantic", "bogus"], "limit": 5}
    )
    assert r.status_code == 503
    assert r.json()["detail"]["code"] == "RUNTIME_UNAVAILABLE"

    history = (await client.get(f"{base}/history")).json()
    assert (await client.get(f"{base}/history?tag=unknown")).status_code == 404
    assert (await client.get(f"{base}/history?tag=latest")).json() == history
    assert history[0]["source"] == "sdk" and history[0]["integrity"] is True and history[0]["actors"] == [{"id": "a@b"}]
    later = (await client.get(f"{base}/history?limit=1&offset=1")).json()
    assert len(later) == 1 and later[0]["digest"] != HEAD
    seen = len(fake.calls)
    assert (await client.get(f"{base}/history?offset=2")).json() == []
    assert len(fake.calls) == seen  # history_count is 2, so the runtime is not asked
    assert (await client.get(f"{base}/history?offset=100001")).status_code == 422


async def test_deep_routes_need_an_install(client, auth, session_factory):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    base = "/api/b/alice/facultad/simulacion"
    assert (await client.get(f"{base}/install")).status_code == 404  # nothing published
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        await apply_index(session, brain, result())
    r = await client.get(f"{base}/install")
    assert r.status_code == 200 and r.json()["state"] == "absent"
    r = await client.get(f"{base}/modules/semantic/blocks")
    assert r.status_code == 409 and r.json()["detail"]["code"] == "not_installed"
    # starting an install needs a session; the state it reports is "installing"
    assert (await client.post(f"{base}/install")).status_code == 401
    queued: list[str] = []

    async def fake_queue(digest: str) -> None:
        queued.append(digest)

    from empireo_api import jobs

    real_queue = jobs.queue_install
    jobs.queue_install = fake_queue  # type: ignore[assignment]
    try:
        r = await client.post(f"{base}/install", headers=alice)
        assert r.status_code == 202 and r.json()["state"] == "installing"
    finally:
        jobs.queue_install = real_queue  # type: ignore[assignment]
    assert queued and queued[0] == r.json()["manifest_digest"]


def _digest(n: int) -> str:
    return "sha256:" + f"{n:02x}" * 32


def _plant(path: Path, n: int) -> None:
    path.mkdir(parents=True, exist_ok=True)
    (path / "blob").write_bytes(b"x" * n)


async def _hosted(session, *, slug: str, provider: str, digest: str) -> None:
    user = User(clerk_user_id=f"user-{slug}-{provider}", handle=f"{slug}{provider}"[:39])
    session.add(user)
    await session.flush()
    project = Project(owner_user_id=user.id, slug="p", name="P")
    session.add(project)
    await session.flush()
    brain = Brain(project_id=project.id, slug="b", repository=f"localhost/{slug}/{provider}", provider=provider)
    session.add(brain)
    await session.flush()
    session.add(
        BrainHead(
            brain_id=brain.id,
            tag="latest",
            manifest_digest=digest,
            snapshot_digest=_digest(9),
            module_summary={},
        )
    )


def _install(path: Path, digest: str, *, when: datetime, size: int | None, state: str = "ready") -> BrainInstall:
    return BrainInstall(
        manifest_digest=digest,
        repository="localhost/cache/p-b",
        tag="latest",
        path=str(path),
        state=state,
        disk_bytes=size,
        snapshot_digest=_digest(9),
        last_used_at=when,
    )


@pytest.mark.parametrize("read_now", [False, True])
async def test_evicts_the_oldest_even_if_it_is_a_hosted_head(session_factory, tmp_path, monkeypatch, read_now):
    """Protecting every hosted head let the cache outgrow its limit. Only one being read stays."""
    monkeypatch.setattr(settings, "cache_max_bytes", 100)
    old = datetime.now(UTC) if read_now else datetime(2020, 1, 1, tzinfo=UTC)
    newer = datetime(2020, 1, 2, tzinfo=UTC)
    head = _digest(1)
    other = _digest(2)
    head_dir = tmp_path / "head"
    other_dir = tmp_path / "other"
    _plant(head_dir, 80)
    _plant(other_dir, 80)
    async with session_factory() as session:
        await _hosted(session, slug="hosted", provider="hosted", digest=head)
        session.add(_install(head_dir, head, when=old, size=80))
        session.add(_install(other_dir, other, when=newer, size=80))
        await session.commit()
        evicted = await cache.evict_if_needed(session)
        dropped, left = (other, head) if read_now else (head, other)
        assert evicted == [dropped]
        assert head_dir.exists() is read_now and other_dir.exists() is not read_now
        kept = await session.get(BrainInstall, left)
        gone = await session.get(BrainInstall, dropped)
        assert kept is not None and kept.state == "ready"
        assert gone is not None and gone.state == "evicted"


async def test_evicts_skips_an_open_install(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_max_bytes", 50)
    old = datetime(2020, 1, 1, tzinfo=UTC)
    busy = _digest(3)
    free = _digest(4)
    busy_dir = tmp_path / "busy"
    free_dir = tmp_path / "free"
    _plant(busy_dir, 40)
    _plant(free_dir, 40)
    cache._services[busy] = object()
    try:
        async with session_factory() as session:
            session.add(_install(busy_dir, busy, when=old, size=40))
            session.add(_install(free_dir, free, when=old + timedelta(days=1), size=40))
            await session.commit()
            evicted = await cache.evict_if_needed(session)
        assert evicted == [free]
        assert busy_dir.exists() and not free_dir.exists()
        assert busy in cache._services
    finally:
        cache._services.pop(busy, None)


async def test_missing_directory_is_not_deleted_blindly(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_max_bytes", 10)
    missing = tmp_path / "gone"
    known = tmp_path / "known"
    _plant(known, 40)
    async with session_factory() as session:
        session.add(_install(missing, _digest(5), when=datetime(2020, 1, 1, tzinfo=UTC), size=None))
        session.add(_install(known, _digest(6), when=datetime(2020, 1, 2, tzinfo=UTC), size=40))
        await session.commit()
        evicted = await cache.evict_if_needed(session)
        assert evicted == [_digest(6)]
        row = await session.get(BrainInstall, _digest(5))
        assert row is not None and row.state == "ready"


async def test_null_disk_bytes_uses_the_directory_size(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_max_bytes", 10)
    path = tmp_path / "measured"
    _plant(path, 40)
    digest = _digest(7)
    async with session_factory() as session:
        session.add(_install(path, digest, when=datetime(2020, 1, 1, tzinfo=UTC), size=None))
        await session.commit()
        evicted = await cache.evict_if_needed(session)
        assert evicted == [digest]
        assert not path.exists()


async def test_installing_and_locked_rows_are_kept(session_factory, tmp_path, monkeypatch):
    from empireo_api.locks import JobLock, reset_client

    monkeypatch.setattr(settings, "cache_max_bytes", 10)
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/15")
    reset_client()
    old = datetime(2020, 1, 1, tzinfo=UTC)
    installing, locked, free = _digest(11), _digest(12), _digest(13)
    installing_dir, locked_dir, free_dir = tmp_path / "installing", tmp_path / "locked", tmp_path / "free"
    for path in (installing_dir, locked_dir, free_dir):
        _plant(path, 40)
    held = JobLock("install", locked)
    assert await held.acquire()
    try:
        async with session_factory() as session:
            session.add(_install(free_dir, free, when=old, size=40))
            session.add(_install(installing_dir, installing, when=old + timedelta(days=1), size=40, state="installing"))
            session.add(_install(locked_dir, locked, when=old + timedelta(days=2), size=40))
            await session.commit()
            assert await cache.evict_if_needed(session) == [free]
            assert installing_dir.exists() and locked_dir.exists() and not free_dir.exists()
    finally:
        await held.release()
        reset_client()


async def test_external_head_is_not_protected(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_max_bytes", 10)
    path = tmp_path / "external"
    _plant(path, 40)
    digest = _digest(8)
    async with session_factory() as session:
        await _hosted(session, slug="ext", provider="external", digest=digest)
        session.add(_install(path, digest, when=datetime(2020, 1, 1, tzinfo=UTC), size=40))
        await session.commit()
        assert await cache.evict_if_needed(session) == [digest]


async def test_finish_sweeps_the_cache(session_factory, monkeypatch):
    calls: list[str] = []

    async def spy(session=None):
        calls.append("sweep")
        return []

    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    monkeypatch.setattr(cache, "evict_if_needed", spy)
    await cache._finish("sha256:" + "00" * 32, error={"code": "x", "message": "y"})
    assert calls == ["sweep"]


async def test_startup_sweeps_the_cache(monkeypatch):
    from empireo_api.jobs import startup

    calls: list[str] = []

    async def recover():
        calls.append("recover")
        return []

    async def sweep(session=None):
        calls.append("sweep")
        return []

    monkeypatch.setattr("empireo_api.jobs.recover_stranded", recover)
    monkeypatch.setattr("empireo_api.jobs.evict_if_needed", sweep)
    await startup({})
    assert calls == ["recover", "sweep"]


async def test_seeking(client, installed, session_factory, auth, tmp_path):
    url = f"/api/b/alice/facultad/simulacion/content/{BLOB}"
    for spec, expected in [("0-3", b"%PDF"), ("9-", b"fake"), ("-4", b"fake"), ("9-999", b"fake")]:
        r = await client.get(url, headers={"Range": "bytes=" + spec})
        assert r.status_code == 206 and r.content == expected
        assert r.headers["etag"] == f'"{BLOB}"'
        assert r.headers["content-range"].endswith("/13")
    for spec in ("0-1,3-4", "13-", "-0", "2-1"):
        r = await client.get(url, headers={"Range": "bytes=" + spec})
        assert r.status_code == 416 and r.headers["content-range"] == "bytes */13"
    assert (await client.get(url, headers={"Range": "bytes=0-1", "If-Range": "old"})).status_code == 200
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        brain.visibility = "private"
        await session.commit()
    _, alice = installed
    bob = await onboard(client, auth, "bob")
    assert (await client.get(url, headers=bob)).status_code == 404
    assert (await client.get(url, headers=alice)).status_code == 200
    (tmp_path / "brain" / "blobs" / "sha256" / BLOB[7:]).write_bytes(b"corrupt")
    assert (await client.get(url, headers=alice)).status_code == 502


async def test_content_304_authorizes_and_releases_the_reader_lease(client, installed, auth, session_factory):
    from empireo_api.locks import leased_digests

    _, alice = installed
    manifest = result().heads["latest"].manifest_digest
    url = f"/api/b/alice/facultad/simulacion/content/{BLOB}"
    matched = {"If-None-Match": f'"{BLOB}"'}
    public = await client.get(url, headers=matched)
    assert public.status_code == 304 and public.headers["etag"] == f'"{BLOB}"'
    assert manifest not in await leased_digests()
    missing = await client.get(url.replace(BLOB, "sha256:" + "00" * 32), headers=matched)
    assert missing.status_code == 404
    assert manifest not in await leased_digests()
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        brain.visibility = "private"
        await session.commit()
    bob = await onboard(client, auth, "bob")
    denied = await client.get(url, headers={**bob, **matched})
    assert denied.status_code == 404
    assert manifest not in await leased_digests()
    allowed = await client.get(url, headers={**alice, **matched})
    assert allowed.status_code == 200
    assert manifest not in await leased_digests()


async def test_media_search_is_opt_in(client, installed, monkeypatch):
    fake, _ = installed
    path = "/api/b/alice/facultad/simulacion/search"
    row = {"memory_type": "semantic", "block_id": BLOCK, "sources": [{"block_id": BLOB, "locator": "page=4"}]}

    async def gateway(resource, head, key, **params):
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": False},
            "matches": [{**row, "media": [{"fragment": "#page=4"}]} if "media" in params["include"] else row],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", gateway)
    original = await client.post(path, json={"text": "example"})
    assert "media" not in original.json()["matches"][0]
    response = await client.post(path, json={"text": "example", "include": ["media"]})
    assert response.json()["matches"][0]["media"][0]["fragment"] == "#page=4"


async def test_private_membership_revocation_on_shared_install(client, installed, auth, session_factory):
    import asyncio

    _, owner = installed
    other = await onboard(client, auth, "other")
    base = "/api/b/alice/facultad/simulacion"
    members = "/api/projects/alice/facultad/members"
    assert (await client.patch(base, headers=owner, json={"visibility": "private"})).status_code == 200
    await client.post("/api/projects", headers=other, json={"slug": "mine"})
    await client.post("/api/projects/other/mine/brains", headers=other, json={"slug": "copy"})
    async with session_factory() as session:
        copy = (await session.execute(select(Brain).where(Brain.slug == "copy"))).scalar_one()
        await apply_index(session, copy, result())
        await session.commit()

    shared = (await client.get("/api/b/other/mine/copy/install", headers=other)).json()
    assert shared["attribution"] is None
    assert "required_scopes" not in shared["authenticity"]

    async def read(path, user):
        return await client.get(path + "/content/" + BLOB, headers={**user, "Range": "bytes=0-3"})

    own, foreign, copy_result = await asyncio.gather(
        read(base, owner), read(base, other), read("/api/b/other/mine/copy", other)
    )
    assert [r.status_code for r in [own, foreign, copy_result]] == [206, 404, 206]
    assert own.headers["cache-control"] == "private, no-store"
    for role in ("reader", "maintainer"):
        granted = await client.post(members, headers=owner, json={"handle": "other", "role": role})
        assert granted.is_success
        assert (await read(base, other)).status_code == 206
        assert (await client.patch(base, headers=other, json={"visibility": "public"})).status_code == 403
        assert (
            await client.post(members, headers=other, json={"handle": "alice", "role": "reader"})
        ).status_code == 403
        created = await client.post("/api/projects/alice/facultad/brains", headers=other, json={"slug": "another"})
        assert created.status_code == (403 if role == "reader" else 201)
        public = await client.post(
            "/api/projects/alice/facultad/brains", headers=other, json={"slug": "pub", "visibility": "public"}
        )
        assert public.status_code == 403
    assert (await client.delete(members + "/other", headers=owner)).status_code == 204
    for suffix in (
        "",
        "/install",
        "/catalog",
        "/catalog/sources?reference=tipo/Ejercicios",
        "/history",
        "/blocks/" + BLOCK,
        "/modules/canonical/blocks",
    ):
        assert (await client.get(base + suffix, headers=other)).status_code == 404
    assert (await client.post(base + "/search", headers=other, json={"text": "synthetic"})).status_code == 404
    assert (await read(base, other)).status_code == 404
    assert (await read("/api/b/other/mine/copy", other)).status_code == 206


async def test_runtime_drafts(client, installed, auth, monkeypatch, session_factory):
    from uuid import uuid4

    from empireo_api.brains.reader import gateway

    _, owner = installed
    other = await onboard(client, auth, "other")
    base = "/api/runtime/v1/ingestions"
    members = "/api/projects/alice/facultad/members"
    target = dict(owner="alice", project="facultad", brain="simulacion", tag="latest")
    payload = dict(**target, source_id=str(uuid4()), media_type="text/plain")
    response = await client.post(base, headers=owner, json=payload)
    assert response.status_code == 503
    assert (
        await client.post("/api/runtime/v1/search", headers=owner, json={**target, "text": "test"})
    ).status_code == 503
    assert (await client.post(base, headers=other, json=payload)).status_code == 403
    for forbidden in ("uri", "config", "sign_with", "repository", "assisted_by"):
        assert (await client.post(base, headers=owner, json={**payload, forbidden: "unexpected"})).status_code == 422
    grant = await client.post(members, headers=owner, json={"handle": "other", "role": "maintainer"})
    assert grant.is_success
    monkeypatch.setattr(settings, "draft_source_bucket", "test-input")
    monkeypatch.setattr(settings, "draft_idempotency_enabled", True)
    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "service")
    upstream = uuid4().hex
    digest = result().heads["latest"].manifest_digest
    calls = []

    async def exchange(url, body=None, token=None, *, output_token=None, submission_id=None):
        calls.append(url)
        if body:
            assert token and output_token
            assert body["publish"] == "draft"
            assert body["output"] == {"repository": body["brain"]["repository"] + "-draft"}
            assert body["brain"]["expected_manifest_digest"] == digest
            assert body["items"][0]["uri"].startswith("s3://test-input/drafts/")
            assert body["sign_with"] == []
            assert body["config"]["actor"]["id"].startswith("empireo/")
            return dict(job_id=upstream, status="queued")
        assert url.endswith("/" + upstream)
        return dict(
            job_id=upstream, status="completed", result={"input": {"manifest_digest": digest}, "secret": "hidden"}
        )

    monkeypatch.setattr(gateway, "_exchange", exchange)
    response = await client.post(base, headers=other, json=payload)
    assert response.status_code == 202
    local = response.json()["job_id"]
    assert local.replace("-", "") != upstream
    path = f"{base}/{local}"
    assert (await client.get(path, headers=owner)).status_code == 404
    assert (await client.get(path, headers=other)).json() == {"job_id": local, "status": "completed"}
    async with session_factory() as db:
        head = (await db.execute(select(BrainHead))).scalar_one()
        head.manifest_digest = "sha256:" + "de" * 32
        await db.commit()
    assert (await client.get(path, headers=other)).status_code == 409
    assert (await client.delete(members + "/other", headers=owner)).status_code == 204
    assert (await client.get(path, headers=other)).status_code == 404
    assert len(calls) == 2


@pytest.mark.parametrize("change,expected", [("revoke", 404), ("token", 401), ("move", 409), ("relink", 409)])
@pytest.mark.parametrize("operation", ["search", "explain"])
async def test_search_rechecks_delayed_results(
    client, installed, auth, session_factory, monkeypatch, change, expected, operation
):
    import asyncio

    _, owner = installed
    reader = await onboard(client, auth, "reader1")
    base = "/api/b/alice/facultad/simulacion"
    members = "/api/projects/alice/facultad/members"
    assert (await client.patch(base, headers=owner, json={"visibility": "private"})).is_success
    assert (await client.post(members, headers=owner, json={"handle": "reader1", "role": "reader"})).is_success
    started = asyncio.Event()
    release = asyncio.Event()

    async def delayed(*args, **kwargs):
        started.set()
        await release.wait()
        return {"matches": ["private evidence"]}

    if change == "token":
        from empireo_api.db import PersonalAccessToken
        from empireo_api.tokens.service import mint

        token = mint()
        async with session_factory() as db:
            uid = await db.scalar(select(User.id).where(User.handle == "reader1"))
            db.add(
                PersonalAccessToken(
                    user_id=uid,
                    name="test",
                    client="cli",
                    prefix=token.prefix,
                    token_hash=token.token_hash,
                    scopes=["api:write"],
                )
            )
            await db.commit()
        reader = {"Authorization": "Bearer " + token.plain}

    method = "ranked_search" if operation == "search" else "explain"
    monkeypatch.setattr(f"empireo_api.brains.reader.gateway.{method}", delayed)
    pending = asyncio.create_task(client.post(base + "/" + operation, headers=reader, json={"text": "example"}))
    try:
        await asyncio.wait_for(started.wait(), timeout=5)
        if change == "revoke":
            assert (await client.delete(members + "/reader1", headers=owner)).is_success
        elif change == "token":
            assert (await client.delete("/api/cli/tokens/current", headers=reader)).status_code == 204
        elif change == "relink":
            # the address now names another repository: the brain changed, it did not go away
            async with session_factory() as db:
                row = (await db.execute(select(Brain))).scalar_one()
                row.repository = row.repository + "-relinked"
                await db.commit()
        else:
            async with session_factory() as db:
                head = (await db.execute(select(BrainHead))).scalar_one()
                head.manifest_digest = "sha256:" + "cd" * 32
                await db.commit()
    finally:
        release.set()
    response = await pending
    assert response.status_code == expected
    assert "private evidence" not in response.text


@pytest.mark.parametrize("failure", ["timeout", "commit", "cleanup"])
async def test_draft_retry_recovers_lost_ack(client, installed, session_factory, monkeypatch, failure):
    import hashlib
    from uuid import UUID, uuid4

    import httpx
    from empireo_api.brains.reader import runtime
    from empireo_api.db.models import DraftSource, RuntimeJob
    from sqlalchemy.exc import OperationalError
    from sqlalchemy.ext.asyncio import AsyncSession

    _, owner = installed
    path = "/api/runtime/v1/ingestions"
    payload = dict(
        owner="alice", project="facultad", brain="simulacion", source_id=str(uuid4()), media_type="text/plain"
    )
    monkeypatch.setattr(settings, "draft_source_bucket", "input")
    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "test")
    assert (await client.post(path, headers=owner, json=payload)).status_code == 503
    monkeypatch.setattr(settings, "draft_idempotency_enabled", True)
    if failure == "cleanup":
        monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
        monkeypatch.setattr(settings, "draft_upload_access_key", "test")
        monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
        monkeypatch.setattr(runtime, "put_draft", lambda *args: None)
        response = await client.post(
            "/api/runtime/v1/sources",
            params={k: payload[k] for k in ("owner", "project", "brain")},
            headers={
                **owner,
                "Content-Type": "text/plain",
                "X-Content-SHA256": "sha256:" + hashlib.sha256(b"a").hexdigest(),
            },
            content=b"a",
        )
        payload["source_id"] = response.json()["source_id"]
    accepted = {}
    keys = []

    async def send(self, request):
        if request.method == "GET":
            return httpx.Response(
                200, json={"ok": True, "data": {"job_id": request.url.path.split("/")[-1], "status": "running"}}
            )
        key = request.headers["Idempotency-Key"]
        keys.append(key)
        async with session_factory() as db:
            reservation = await db.get(RuntimeJob, UUID(key))
            assert reservation is not None and reservation.upstream_id is None
        remote = accepted.setdefault(key, uuid4().hex)
        if len(keys) == 1 and failure != "commit":
            raise httpx.ReadTimeout("accepted but disconnected")
        return httpx.Response(202, json={"ok": True, "data": {"job_id": remote, "status": "queued"}})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)
    if failure == "commit":
        commit = AsyncSession.commit

        async def lose_commit(self):
            if len(keys) == 1:
                monkeypatch.setattr(AsyncSession, "commit", commit)
                raise OperationalError("simulated", {}, Exception("lost database connection"))
            await commit(self)

        monkeypatch.setattr(AsyncSession, "commit", lose_commit)
    initial = await client.post(path, headers=owner, json=payload)
    assert initial.status_code == (504 if failure != "commit" else 503)
    assert initial.json()["detail"]["job_id"] == keys[0]
    assert (await client.get(path + "/" + keys[0], headers=owner)).json()["status"] == "pending"
    if failure == "cleanup":
        async with session_factory() as db:
            await db.delete(await db.get(DraftSource, UUID(payload["source_id"])))
            await db.commit()
    if failure == "cleanup":
        with monkeypatch.context() as later:
            later.setattr(runtime, "utcnow", lambda: datetime.now(UTC) + timedelta(days=2))
            assert (await client.get(path + "/" + keys[0], headers=owner)).status_code == 410
            assert (await client.post(path, headers=owner, json=payload)).status_code == 410
    retry = await client.post(path, headers=owner, json=payload)
    assert retry.status_code == 202
    if failure == "cleanup":
        monkeypatch.setattr(runtime, "utcnow", lambda: datetime.now(UTC) + timedelta(days=2))
    assert retry.json()["job_id"] == keys[0] == keys[1]
    assert (await client.post(path, headers=owner, json=payload)).json()["status"] == "running"
    assert len(keys) == 2 and len(accepted) == 1
    changed = {**payload, "media_type": "application/pdf"}
    assert (await client.post(path, headers=owner, json=changed)).status_code == 409


async def _expired_draft(client, monkeypatch, owner):
    """A draft whose upstream job lost its tokens. Returns how to submit it and what was sent."""
    from uuid import uuid4

    import httpx

    path = "/api/runtime/v1/ingestions"
    payload = dict(
        owner="alice", project="facultad", brain="simulacion", source_id=str(uuid4()), media_type="text/plain"
    )
    monkeypatch.setattr(settings, "draft_source_bucket", "input")
    monkeypatch.setattr(settings, "draft_idempotency_enabled", True)
    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "test")
    remote, sent = {"job_id": uuid4().hex, "status": "queued"}, []

    async def send(self, request):
        if request.method == "POST":
            sent.append(request)
            remote.update(status="queued", error=None)
            return httpx.Response(202, json={"ok": True, "data": {"job_id": remote["job_id"], "status": "queued"}})
        return httpx.Response(200, json={"ok": True, "data": remote})

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", send)

    async def submit():
        return await client.post(path, headers=owner, json=payload)

    return submit, sent, remote


async def test_a_draft_is_sent_with_a_token_for_each_repository(app, client, installed, monkeypatch, session_factory):
    import json

    from empireo_api.db import RepositoryName
    from empireo_api.registry_token.keys import verify

    _, owner = installed
    submit, sent, _ = await _expired_draft(client, monkeypatch, owner)
    async with session_factory() as db:
        changed_at = await db.scalar(select(Brain.updated_at))
    assert (await submit()).status_code == 202
    key = app.state.token_signing_key

    def access(header):
        token = sent[0].headers[header].removeprefix("Bearer ")
        claims = verify(token, key, issuer=settings.token_issuer, audience=settings.token_service)
        assert claims["sub"] == "empireo/drafts"
        assert claims["exp"] - claims["iat"] == settings.draft_token_ttl_seconds
        return claims["access"]

    source = "alice/facultad-simulacion"
    assert access("X-Registry-Authorization") == [{"type": "repository", "name": source, "actions": ["pull"]}]
    assert access("X-Registry-Output-Authorization") == [
        {"type": "repository", "name": source + "-draft", "actions": ["pull", "push"]}
    ]
    body = json.loads(sent[0].content)
    draft = f"{settings.registry_host}/{source}-draft"
    assert body["output"] == {"repository": draft} and body["publish"] == "draft" and body["sign_with"] == []
    async with session_factory() as db:
        assert (await db.execute(select(Brain.draft_repository, Brain.updated_at))).one() == (draft, changed_at)
        assert await db.get(RepositoryName, draft) is not None
    # nobody else gets the name, nor a token for it
    taken = await client.post(
        "/api/projects/alice/facultad/brains", headers=owner, json={"slug": "simulacion-draft", "visibility": "public"}
    )
    assert taken.status_code == 409 and taken.json()["detail"]["code"] == "repository_taken"


async def test_a_draft_whose_tokens_ran_out_starts_again(client, installed, monkeypatch):
    _, owner = installed
    submit, sent, remote = await _expired_draft(client, monkeypatch, owner)
    first = (await submit()).json()
    status = "/api/runtime/v1/ingestions/" + first["job_id"]
    remote.update(status="running")
    assert (await submit()).json()["status"] == "running" and len(sent) == 1

    remote.update(status="failed", error={"code": "CREDENTIAL_EXPIRED", "message": "secret"})
    expired = {
        "job_id": first["job_id"],
        "status": "failed",
        "error": {"code": "CREDENTIAL_EXPIRED", "retryable": True},
    }
    assert (await client.get(status, headers=owner)).json() == expired
    again = await submit()
    assert again.status_code == 202 and again.json() == first
    assert sent[0].headers["Idempotency-Key"] == sent[1].headers["Idempotency-Key"]
    assert sent[0].content == sent[1].content
    for header in ("X-Registry-Authorization", "X-Registry-Output-Authorization"):
        assert sent[0].headers[header] != sent[1].headers[header]
    assert (await client.get(status, headers=owner)).json() == {"job_id": first["job_id"], "status": "queued"}

    remote.update(status="failed", error={"code": "USAGE", "message": "secret"})
    assert (await submit()).json() == {"job_id": first["job_id"], "status": "failed"} and len(sent) == 2


async def test_a_reservation_made_before_drafts_had_a_repository_still_matches(client, installed, monkeypatch):
    import hashlib

    from empireo_api.brains.reader import runtime

    _, owner = installed
    submit, _, _ = await _expired_draft(client, monkeypatch, owner)
    hashed = []

    class Spy:
        @staticmethod
        def sha256(data):
            hashed.append(data.decode())
            return hashlib.sha256(data)

    monkeypatch.setattr(runtime, "hashlib", Spy)
    assert (await submit()).status_code == 202
    assert len(hashed) == 2 and not any("-draft" in text or "publish" in text for text in hashed)


async def test_the_first_drafts_of_a_brain_may_come_together(client, installed, monkeypatch, session_factory):
    from uuid import uuid4

    from empireo_api.brains.reader import gateway

    _, owner = installed
    await _expired_draft(client, monkeypatch, owner)

    async def submit(*_, output, **__):
        return {"job_id": uuid4().hex, "output": output}

    monkeypatch.setattr(gateway, "submit", submit)
    target = dict(owner="alice", project="facultad", brain="simulacion", media_type="text/plain")
    for _ in range(5):
        async with session_factory() as db:
            await db.execute(text("update brains set draft_repository = null"))
            await db.execute(text("delete from repository_names where name like '%-draft'"))
            await db.commit()
        answers = await asyncio.gather(
            *(
                client.post("/api/runtime/v1/ingestions", headers=owner, json={**target, "source_id": str(uuid4())})
                for _ in range(4)
            )
        )
        assert [r.status_code for r in answers] == [202] * 4


async def test_a_draft_needs_its_name_and_room(client, installed, monkeypatch, session_factory):
    from empireo_api.brains.reader import runtime
    from empireo_api.db import RepositoryName

    _, owner = installed
    submit, sent, _ = await _expired_draft(client, monkeypatch, owner)

    async def full(*_):
        return True

    with monkeypatch.context() as patch:
        patch.setattr(runtime, "storage_full", full)
        refused = await submit()
        assert refused.status_code == 402 and refused.json()["detail"]["code"] == "storage_limit"
    async with session_factory() as db:
        brain = (await db.execute(select(Brain))).scalar_one()
        assert await db.get(RepositoryName, brain.draft_repository) is not None
        brain.draft_repository = None  # as if another brain had been given that name first
        await db.commit()
    refused = await submit()
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "repository_taken"
    assert sent == []


def _gated(call, entered: threading.Event, leave: threading.Event):
    """`call`, held inside the SDK until the test lets it go."""

    @wraps(call)
    def slow(*args, **kwargs):
        entered.set()
        assert leave.wait(10), "SDK gate timed out"
        return call(*args, **kwargs)

    return slow


@pytest.mark.parametrize(
    ("method", "path", "body", "slow"),
    [
        ("GET", "/modules/semantic/blocks", None, "blocks"),
        ("GET", f"/blocks/{BLOCK}", None, "resolve"),
        ("GET", "/catalog", None, "catalog_tree"),
        ("GET", "/catalog/class?reference=tipo/Ejercicios", None, "catalog_browse"),
        ("GET", "/catalog/sources?reference=tipo/Ejercicios", None, "catalog_sources"),
        ("GET", "/history", None, "audit"),
        ("GET", f"/content/{BLOB}", None, "stream"),
    ],
)
async def test_a_slow_read_holds_no_database_connection(app, client, installed, monkeypatch, method, path, body, slow):
    """A pool of one connection: while a reader waits on the SDK, another request still gets it."""
    fake, alice = installed
    narrow = create_async_engine(TEST_URL, pool_size=1, max_overflow=0, pool_timeout=2)
    sessions = async_sessionmaker(narrow, expire_on_commit=False)

    async def the_only_connection():
        async with sessions() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, the_only_connection)
    entered, leave = threading.Event(), threading.Event()
    if slow == "audit":
        monkeypatch.setattr(FakeService, "history", _gated(FakeService.history, entered, leave))
    elif slow == "stream":
        monkeypatch.setattr(reader_router, "stream_content", _gated(reader_router.stream_content, entered, leave))
    else:
        monkeypatch.setattr(fake, slow, _gated(getattr(fake, slow), entered, leave))
    base = "/api/b/alice/facultad/simulacion"
    reading = asyncio.create_task(client.request(method, base + path, json=body, headers=alice))
    try:
        while not entered.is_set() and not reading.done():
            await asyncio.sleep(0.01)
        assert entered.is_set(), "the read ended before it reached the SDK"
        assert narrow.pool.checkedout() == 0
        # the brain page reads the database; with the connection held it would wait two seconds and fail
        assert (await client.get(base, headers=alice)).status_code == 200
        assert not reading.done(), "the SDK read completed before the second request"
    finally:
        leave.set()
        assert (await reading).status_code == 200
        await narrow.dispose()


async def test_staged_text_is_bound_to_the_authorized_brain(client, installed, monkeypatch, session_factory):
    import hashlib

    from empireo_api.brains.reader import runtime
    from empireo_api.db.models import DraftSource

    _, owner = installed
    await _expired_draft(client, monkeypatch, owner)
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    sent = []
    monkeypatch.setattr(runtime, "put_draft", lambda *args: sent.append(args))
    target = {"owner": "alice", "project": "facultad", "brain": "simulacion"}
    content = b"# Notes"
    digest = "sha256:" + hashlib.sha256(content).hexdigest()
    headers = {**owner, "Content-Type": "text/markdown", "X-Content-SHA256": digest}

    async def upload(data):
        return await client.post("/api/runtime/v1/sources", params=target, content=data, headers=headers)

    assert (await upload(b"")).status_code == 422
    assert (await upload(b"x" * (1024 * 1024 + 1))).status_code == 413
    assert (await upload(b"changed")).status_code == 422
    assert not sent
    monkeypatch.setattr(settings, "draft_upload_endpoint", "http://s3.example")
    assert (await upload(content)).status_code == 503
    assert not sent
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    monkeypatch.setattr(settings, "draft_staging_bytes", len(content))
    for key in ("draft_upload_access_key", "draft_upload_secret_key"):
        with monkeypatch.context() as missing:
            missing.setattr(settings, key, "")
            assert (await upload(content)).status_code == 503
    assert not sent
    response = await upload(content)
    assert (await upload(content)).status_code == 429
    assert response.status_code == 201, response.text
    assert response.json()["digest"] == digest
    assert len(sent) == 1 and sent[0][1] == content
    payload = {**target, "source_id": response.json()["source_id"], "media_type": "text/plain"}
    path = "/api/runtime/v1/ingestions"
    assert (await client.post(path, headers=owner, json=payload)).status_code == 404
    payload["media_type"] = "text/markdown"
    async with session_factory() as session:
        staged = (await session.execute(select(DraftSource))).scalar_one()
        assert staged.digest == digest
        assert sent[0][0] == f"drafts/{staged.user_id.hex}/{staged.id.hex}"
        await session.delete(staged)
        await session.commit()
    assert (await client.post(path, headers=owner, json=payload)).status_code == 404


async def test_a_pdf_and_a_word_file_are_staged_and_submitted(client, installed, monkeypatch, session_factory):
    import hashlib
    import io
    import zipfile

    from empireo_api.brains.reader import gateway, runtime
    from empireo_api.db.models import DraftSource

    _, owner = installed
    await _expired_draft(client, monkeypatch, owner)
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    sent, items = [], []
    monkeypatch.setattr(runtime, "put_draft", lambda *args: sent.append(args))

    async def submit(url, resource, head, key, payload, **_):
        items.extend(payload["items"])
        raise gateway.unavailable()

    monkeypatch.setattr(gateway, "submit", submit)
    target = {"owner": "alice", "project": "facultad", "brain": "simulacion"}

    def archive(name):
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as built:
            built.writestr(name, "<w:document/>")
        return out.getvalue()

    async def upload(media, data):
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        headers = {**owner, "Content-Type": media, "X-Content-SHA256": digest}
        return await client.post("/api/runtime/v1/sources", params=target, content=data, headers=headers)

    pdf, word = b"%PDF-1.7\n\x00\xff" + b"x" * runtime.MIB, archive("word/document.xml")
    wrong = [
        (runtime.PDF, word),
        (runtime.WORD, pdf),
        (runtime.WORD, archive("xl/workbook.xml")),
        ("text/plain", pdf[:99]),
    ]
    for media, data in wrong:
        refused = await upload(media, data)
        assert (refused.status_code, refused.json()["detail"]["code"]) == (422, "invalid_document")
    assert (await upload("application/msword", b"\xd0\xcf\x11\xe0")).status_code == 415
    with monkeypatch.context() as small:
        small.setitem(runtime.UPLOAD_LIMITS, runtime.PDF, len(pdf) - 1)
        assert (await upload(runtime.PDF, pdf)).status_code == 413
    assert not sent

    for media, data in [(runtime.PDF, pdf), (runtime.WORD, word)]:
        staged = await upload(media, data)
        assert staged.status_code == 201, staged.text
        assert staged.json()["media_type"] == media
        assert sent[-1][1] == data and sent[-1][3] == media
        body = {**target, "source_id": staged.json()["source_id"], "media_type": media}
        assert (await client.post("/api/runtime/v1/ingestions", headers=owner, json=body)).status_code == 503
        assert items[-1]["media_type"] == media and items[-1]["kind"] == "document"
    async with session_factory() as session:
        assert set(await session.scalars(select(DraftSource.media_type))) == {runtime.PDF, runtime.WORD}


async def test_scanned_pages_go_only_to_whom_the_owner_agreed(client, installed, monkeypatch, session_factory, auth):
    from empireo_api.brains.reader import gateway, runtime

    _, owner = installed
    await _expired_draft(client, monkeypatch, owner)
    for key in ("draft_upload_access_key", "draft_upload_secret_key"):
        monkeypatch.setattr(settings, key, "test")
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(runtime, "put_draft", lambda *_: None)
    sent = []

    async def submit(url, resource, head, key, payload, **_):
        sent.append(payload["config"].get("ingest"))
        raise gateway.unavailable()

    monkeypatch.setattr(gateway, "submit", submit)
    base = "/api/b/alice/facultad/simulacion"
    target = {"owner": "alice", "project": "facultad", "brain": "simulacion"}

    async def stage(media, data):
        import hashlib

        headers = {**owner, "Content-Type": media, "X-Content-SHA256": "sha256:" + hashlib.sha256(data).hexdigest()}
        staged = await client.post("/api/runtime/v1/sources", params=target, content=data, headers=headers)
        return {**target, "source_id": staged.json()["source_id"], "media_type": media}

    async def ingest(body):
        assert (await client.post("/api/runtime/v1/ingestions", headers=owner, json=body)).status_code == 503
        return sent[-1]

    async def agree(recipient, who=owner):
        return (await client.patch(base, headers=who, json={"ocr_recipient": recipient})).status_code

    scan = (runtime.PDF, b"%PDF-1.7 scan")
    assert (await client.get(base, headers=owner)).json()["ocr"] is None
    assert await agree("openrouter") == 409
    monkeypatch.setattr(settings, "ocr_provider", "openrouter")
    monkeypatch.setattr(settings, "ocr_model", "some/model")
    assert (await client.get(base, headers=owner)).json()["ocr"] == {"recipient": "openrouter", "enabled": False}
    before = await stage(*scan)
    assert await ingest(before) is None

    await onboard(client, auth, "other")
    grant = {"handle": "other", "role": "maintainer"}
    assert (await client.post("/api/projects/alice/facultad/members", headers=owner, json=grant)).is_success
    assert await agree("openrouter", auth("user_other")) == 403
    assert await agree("openrouter") == 200
    spec = {"enabled": True, "provider": "openrouter", "model": "some/model", "max_pages": 100}
    assert await ingest(before) is None, "a job goes on as it was first sent"
    after = await stage(*scan)
    assert await ingest(after) == {"ocr": spec}
    assert await ingest(await stage("text/plain", b"notes")) is None

    monkeypatch.setattr(settings, "ocr_provider", "openai-compatible")
    monkeypatch.setattr(settings, "ocr_base_url", "https://pages.example/v1")
    assert (await client.get(base, headers=owner)).json()["ocr"] == {"recipient": "pages.example", "enabled": False}
    assert await ingest(await stage(*scan)) is None, "nobody agreed to this one"
    assert await agree("") == 200
    assert await ingest(after) == {"ocr": spec}

    # withdrawn while a submission is on its way
    assert await agree("pages.example") == 200
    late, reserve = await stage(*scan), runtime._draft_repository

    async def withdrawn(session, brain, project):
        assert await agree("") == 200
        return await reserve(session, brain, project)

    monkeypatch.setattr(runtime, "_draft_repository", withdrawn)
    assert await ingest(late) is None


@pytest.mark.parametrize(
    ("pages", "told"),
    [
        ({"total": 5, "unread": 1, "sent": 3, "read": 2}, {"pages": {"total": 5, "unread": 1, "read": 2}}),
        ({"total": 0, "unread": 0, "sent": 0, "read": 0}, {}),
        (None, {}),
    ],
)
async def test_the_status_says_how_many_pages_were_read(monkeypatch, pages, told):
    from types import SimpleNamespace
    from uuid import uuid4

    from empireo_api.brains.reader import gateway

    job = SimpleNamespace(id=uuid4(), upstream_id=uuid4(), manifest_digest="sha256:a")
    result = {"input": {"manifest_digest": "sha256:a"}, "changed": False, "output": None, "pages": pages}

    async def answer(_url):
        return {"job_id": job.upstream_id.hex, "status": "completed", "result": result}

    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "test")
    monkeypatch.setattr(gateway, "_exchange", answer)
    assert await gateway.draft_status(job, None) == {"job_id": job.id, "status": "completed", **told}


async def test_staging_rechecks_write_access_after_reading(client, installed, monkeypatch):
    import hashlib

    from empireo_api.brains.reader import runtime
    from fastapi import HTTPException

    _, owner = installed
    await _expired_draft(client, monkeypatch, owner)
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    authorized = True
    check = runtime.require_brain

    async def guard(*args, **kwargs):
        if not authorized:
            raise HTTPException(403)
        return await check(*args, **kwargs)

    async def stream():
        nonlocal authorized
        yield b"x"
        authorized = False

    monkeypatch.setattr(runtime, "require_brain", guard)
    monkeypatch.setattr(runtime, "put_draft", lambda *args: pytest.fail("revoked during upload"))
    response = await client.post(
        "/api/runtime/v1/sources",
        params={"owner": "alice", "project": "facultad", "brain": "simulacion"},
        headers={
            **owner,
            "Content-Type": "text/plain",
            "X-Content-SHA256": "sha256:" + hashlib.sha256(b"x").hexdigest(),
        },
        content=stream(),
    )
    assert response.status_code == 403


async def test_device_review_is_pull_only_and_revocable(client, installed, app, session_factory, auth):
    from uuid import uuid4

    from empireo_api.db import PersonalAccessToken
    from empireo_api.db.models import RuntimeJob, SigningRequest
    from empireo_api.registry_token.keys import verify
    from empireo_api.tokens.service import mint

    _, owner = installed
    await onboard(client, auth, "other")
    members = "/api/projects/alice/facultad/members"
    grant = {"handle": "other", "role": "maintainer"}
    assert (await client.post(members, headers=owner, json=grant)).is_success
    device, agent = mint(), mint()
    async with session_factory() as session:
        uid = await session.scalar(select(User.id).where(User.handle == "other"))
        brain = await session.scalar(select(Brain))
        head = await session.scalar(select(BrainHead))
        brain.draft_repository = brain.repository + "-draft"
        job = RuntimeJob(
            user_id=uid, brain_id=brain.id, tag=head.tag, manifest_digest=head.manifest_digest, upstream_id=uuid4()
        )
        session.add(job)
        await session.flush()
        item = SigningRequest(
            code="1234567890ABCDEF",
            repository=brain.repository,
            job_id=job.id,
            summary={},
            draft_digest="draft",
            snapshot="head",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        session.add(item)
        for token, kind in [(device, "cli"), (agent, "agent")]:
            session.add(
                PersonalAccessToken(
                    user_id=uid,
                    name=kind,
                    client=kind,
                    prefix=token.prefix,
                    token_hash=token.token_hash,
                    scopes=["api:write", "registry:write"],
                )
            )
        await session.commit()

    path = "/api/signing-requests/" + item.code
    access = path + "/review-access"
    cli = {"Authorization": "Bearer " + device.plain}
    other = {"Authorization": "Bearer " + agent.plain}
    assert (await client.post(access, headers=owner)).status_code == 401
    assert (await client.post(access, headers=other)).status_code == 401
    assert (await client.post(path + "/reject", headers=other)).status_code == 401
    for scopes in (["registry:write"], ["api:write"], ["registry:write", "api:write"]):
        async with session_factory() as session:
            row = await session.scalar(
                select(PersonalAccessToken).where(PersonalAccessToken.token_hash == device.token_hash)
            )
            row.scopes = scopes
            await session.commit()
        if len(scopes) == 1:
            assert (await client.post(access, headers=cli)).status_code == 401
    assert (await client.delete(members + "/other", headers=owner)).status_code == 204
    assert (await client.post(access, headers=cli)).status_code == 404
    assert (await client.post(members, headers=owner, json=grant)).is_success
    assert (await client.get(path, headers=cli)).status_code == 200
    response = await client.post(access, headers=cli)
    assert response.status_code == 200, response.text
    assert "no-store" in response.headers["cache-control"]
    data = response.json()
    assert data["draft_tag"] == "ingest-" + job.upstream_id.hex
    for field, repo in [("base_token", brain.repository), ("draft_token", brain.draft_repository)]:
        claims = verify(
            data[field], app.state.token_signing_key, issuer=settings.token_issuer, audience=settings.token_service
        )
        assert claims["access"] == [{"type": "repository", "name": repo.split("/", 1)[1], "actions": ["pull"]}]
    assert (await client.post(path + "/reject", headers=cli)).status_code == 200
    assert (await client.post(access, headers=cli)).status_code == 409
    async with session_factory() as session:
        row = await session.scalar(
            select(PersonalAccessToken).where(PersonalAccessToken.token_hash == device.token_hash)
        )
        row.revoked_at = datetime.now(UTC)
        await session.commit()
    assert (await client.get(path, headers=cli)).status_code == 401
