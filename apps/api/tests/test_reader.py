from __future__ import annotations

import pytest
from boltzmann.identity.digest import OciDigest
from boltzmann.store.oci_layout import OciLayoutStore
from empireo_api.brains.indexer import apply_index
from empireo_api.brains.reader import cache
from empireo_api.brains.reader import router as reader_router
from empireo_api.db import Brain, BrainInstall
from sqlalchemy import select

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

    def search(self, text, *, memory_types=None, limit=10):
        self.calls.append(("search", text, memory_types, limit))
        return {
            "matches": [{"block_id": BLOCK, "memory_type": "semantic", "score": "0.9", "verified": True}],
            "all_verified": True,
            "verified_against": {},
        }

    def history(self, *, limit=None):
        return {
            "commits": [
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
                }
            ]
        }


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

    monkeypatch.setattr(reader_router, "service_for", fake_service_for)
    monkeypatch.setattr("empireo_api.brains.router.service_for", fake_service_for)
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
    )
    r = await client.get(f"{base}/content/{LARGE}?media_type=application/octet-stream")
    assert r.headers["content-disposition"].startswith("attachment")
    r = await client.get(f"{base}/content/{BLOB}?media_type=text/html;x")
    assert r.headers["content-type"].startswith(
        "application/octet-stream"
    )  # a malformed media type never reaches the header

    assert (await client.get(f"{base}/catalog")).json()["schemes"][0]["name"] == "tipo"
    assert (await client.get(f"{base}/catalog/class?reference=tipo/Ejercicios")).json()["source_rows"][0][
        "title"
    ] == "tp2"

    r = await client.post(
        f"{base}/search", json={"text": "variables", "memory_types": ["semantic", "bogus"], "limit": 5}
    )
    assert (
        r.status_code == 200
        and r.json()["all_verified"] is True
        and fake.calls[-1] == ("search", "variables", ["semantic"], 5)
    )

    history = (await client.get(f"{base}/history")).json()
    assert (
        history[0]["source"] == "runtime"
        and history[0]["integrity"] is True
        and history[0]["actors"] == [{"id": "a@b"}]
    )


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
    calls = []

    async def fake_run(access, tag, digest):
        calls.append((access.display, tag, digest))

    cache_run = cache._run
    cache._run = fake_run  # type: ignore[assignment]
    try:
        r = await client.post(f"{base}/install", headers=alice)
        assert r.status_code == 202 and r.json()["state"] == "installing"
        for task in list(cache._tasks.values()):
            await task
    finally:
        cache._run = cache_run  # type: ignore[assignment]
    assert calls and calls[0][1] == "latest"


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


async def test_media_search_is_opt_in(client, installed, monkeypatch):
    fake, _ = installed
    path = "/api/b/alice/facultad/simulacion/search"
    row = {"memory_type": "semantic", "block_id": BLOCK, "sources": [{"block_id": BLOB, "locator": "page=4"}]}
    monkeypatch.setattr(fake, "search", lambda *a, **kw: {"matches": [row]})
    monkeypatch.setattr(
        fake,
        "resolve",
        lambda _: {"memory_type": "canonical", "payload": {"blob": BLOB, "media_type": "application/pdf"}},
    )
    original = await client.post(path, json={"text": "example"})
    assert "media" not in original.json()["matches"][0]
    response = await client.post(path, json={"text": "example", "include": ["media"]})
    assert response.json()["matches"][0]["media"][0]["fragment"] == "#page=4"
