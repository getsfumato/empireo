from __future__ import annotations

import base64
import struct
from datetime import UTC, datetime

from empireo_api.brains.indexer import (
    HeadData,
    IndexResult,
    SignatureData,
    SnapshotData,
    TrustedKeyData,
    apply_index,
    head_verdict,
)
from empireo_api.db import Brain, BrainHead, IndexedSnapshot, Signature, SshKey, TrustRootKey
from empireo_api.db.base import utcnow
from sqlalchemy import event, select, update

from tests.test_projects import onboard

FP = "SHA256:9VoUJ2t4JR7Uuyc9cxmZYRTeXjQdosKgyyXCqOBCjPE"
HEAD = "sha256:" + "6f" * 32
OLD = "sha256:" + "31" * 32


def key_line(seed: bytes) -> str:
    blob = struct.pack(">I", 11) + b"ssh-ed25519" + struct.pack(">I", 32) + seed
    return "ssh-ed25519 " + base64.b64encode(blob).decode()


def result(outcome: str = "valid", in_root: bool = True) -> IndexResult:
    head = HeadData(
        tag="latest",
        manifest_digest="sha256:" + "dd" * 32,
        snapshot_digest=HEAD,
        protocol_version=2,
        schema_versions={"semantic": [1, 2, 3]},
        trust_root_digest="sha256:" + "c2" * 32,
        module_summary={"canonical": {"block_count": 53, "size": 107212399, "root": "sha256:" + "aa" * 32}},
        history_count=2,
        signatures=[
            SignatureData("sha256:" + "e5" * 32, HEAD, FP, ["commit"], "sha256:" + "01" * 32, outcome),
            SignatureData(
                "sha256:" + "2d" * 32, "sha256:" + "93" * 32, FP, ["govern"], "sha256:" + "02" * 32, "other_snapshot"
            ),
        ],
        trust_root_keys=[
            TrustedKeyData(
                FP if in_root else "SHA256:other",
                key_line(b"\x07" * 32),
                "afiorenza@frba.utn.edu.ar",
                ["commit", "govern"],
                1,
                None,
                None,
                True,
            )
        ],
    )
    return IndexResult(
        heads={"latest": head},
        snapshots={
            OLD: SnapshotData(OLD, [], datetime(2026, 10, 8, tzinfo=UTC), None, None, 892, {}),
            HEAD: SnapshotData(
                HEAD,
                [OLD],
                datetime(2026, 10, 13, tzinfo=UTC),
                {"k": "v"},
                "sha256:" + "c2" * 32,
                988,
                {"semantic": {"block_count": 264}},
            ),
        },
        tags=["latest"],
    )


def test_head_verdict():
    assert head_verdict(result().heads["latest"])[0] == "authorized"
    assert head_verdict(result(outcome="invalid").heads["latest"])[0] == "unauthorized"
    assert head_verdict(result(in_root=False).heads["latest"])[0] == "unauthorized"
    unsigned = result()
    unsigned.heads["latest"].signatures = []
    assert head_verdict(unsigned.heads["latest"])[0] == "unsigned"


async def test_apply_index_and_read_back(client, auth, session_factory):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    # alice registers the signing key: the fingerprint of key_line(b"\x07"*32) is what the trust root names
    from empireo_api.ssh_keys.fingerprint import parse_public_key

    line = key_line(b"\x07" * 32)
    fp = parse_public_key(line).fingerprint
    assert (await client.post("/api/me/ssh-keys", json={"public_key": line}, headers=alice)).status_code == 201
    res = result()
    for s in res.heads["latest"].signatures:
        s.fingerprint = fp
    res.heads["latest"].trust_root_keys[0].fingerprint = fp
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        heads = await apply_index(session, brain, res)
        assert len(heads) == 1 and heads[0].authenticity == "authorized" and heads[0].branch == "main"
    # listed is not proved: the signature is nobody's until alice signs for the key
    body = (await client.get("/api/b/alice/facultad/simulacion")).json()
    assert body["signatures"][0]["handle"] is None and body["trust_root"][0]["handle"] is None
    async with session_factory() as session:
        await session.execute(update(SshKey).values(verified_at=utcnow()))
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        await apply_index(session, brain, res)
        # idempotent
        await apply_index(session, brain, res)

    r = await client.get("/api/b/alice/facultad/simulacion")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["head"]["tag"] == "latest" and body["head"]["module_summary"]["canonical"]["block_count"] == 53
    assert (
        body["snapshot"]["digest"] == HEAD
        and body["snapshot"]["parents"] == [OLD]
        and body["snapshot"]["authenticity"] == "authorized"
    )
    assert [s["outcome"] for s in body["signatures"]] == ["valid", "other_snapshot"]
    assert body["signatures"][0]["handle"] == "alice"
    assert body["trust_root"][0]["handle"] == "alice" and body["trust_root"][0]["active"] is True
    assert body["head"]["signers"][0]["in_trust_root"] is True
    assert [t["tag"] for t in body["tags"]] == ["latest"]
    history = (await client.get("/api/b/alice/facultad/simulacion/history")).json()
    assert [h["digest"] for h in history] == [HEAD, OLD]
    first = (await client.get("/api/b/alice/facultad/simulacion/history?limit=1")).json()
    assert first[0]["digest"] == HEAD
    later = (await client.get("/api/b/alice/facultad/simulacion/history?limit=1&offset=1")).json()
    assert [h["digest"] for h in later] == [OLD]
    for place, digest in enumerate((HEAD, OLD)):
        found = await client.get(f"/api/b/alice/facultad/simulacion/history/{digest}/place")
        assert found.json() == {"offset": place}
    assert (await client.get("/api/b/alice/facultad/simulacion/history/sha256:none/place")).status_code == 404
    assert (await client.get("/api/b/alice/facultad/simulacion/history?limit=201")).status_code == 422
    assert (await client.get("/api/b/alice/facultad/simulacion/history?offset=-1")).status_code == 422
    assert (await client.get("/api/b/alice/facultad/simulacion/history?offset=100001")).status_code == 422
    assert (await client.get("/api/b/alice/facultad/simulacion/history?offset=2")).json() == []
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        snaps = (await session.execute(select(IndexedSnapshot).where(IndexedSnapshot.brain_id == brain.id))).scalars()
        when = datetime(2026, 10, 13, tzinfo=UTC)
        for snap in snaps:
            snap.created_at = when
        await session.commit()
    tied = [h["digest"] for h in (await client.get("/api/b/alice/facultad/simulacion/history")).json()]
    assert tied == sorted([HEAD, OLD])
    page = [h["digest"] for h in (await client.get("/api/b/alice/facultad/simulacion/history?limit=1&offset=1")).json()]
    assert page == [tied[1]] and page[0] != tied[0]
    summary = (await client.get("/api/projects/alice/facultad")).json()["brains"][0]
    assert summary["head"]["authenticity"] == "authorized"

    # A newer, unrelated release must not displace the selected head.
    from dataclasses import replace

    other = "sha256:" + "99" * 32
    res.tags.append("release")
    res.heads["release"] = replace(
        res.heads["latest"],
        tag="release",
        snapshot_digest=other,
        manifest_digest="sha256:" + "77" * 32,
        history_count=1,
        signatures=[],
    )
    res.snapshots[other] = SnapshotData(other, [], datetime(2026, 11, 1, tzinfo=UTC), None, None, 1, {})
    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()
        await apply_index(session, brain, res)
    for suffix, expected in [("", HEAD), ("&tag=latest", HEAD), ("&tag=release", other)]:
        response = await client.get("/api/b/alice/facultad/simulacion/history?limit=1" + suffix)
        assert [item["digest"] for item in response.json()] == [expected]


def _digest(byte: str) -> str:
    return "sha256:" + byte * 32


def _many_item_result(count: int) -> IndexResult:
    signatures = [
        SignatureData(_digest(f"{i:02x}"), HEAD, FP, ["commit"], _digest(f"{i + 40:02x}"), "valid")
        for i in range(count)
    ]
    keys = [
        TrustedKeyData(
            f"SHA256:key{i}",
            key_line(bytes([i + 1]) * 32),
            f"signer-{i}",
            ["commit"],
            1,
            None,
            None,
            True,
        )
        for i in range(count)
    ]
    head = HeadData(
        tag="latest",
        manifest_digest=_digest("dd"),
        snapshot_digest=HEAD,
        protocol_version=2,
        schema_versions=None,
        trust_root_digest=_digest("c2"),
        module_summary={},
        history_count=1,
        signatures=signatures,
        trust_root_keys=keys,
    )
    return IndexResult(
        heads={"latest": head},
        snapshots={HEAD: SnapshotData(HEAD, [], datetime(2026, 10, 13, tzinfo=UTC), None, None, 1, {})},
        tags=["latest"],
    )


async def _brain(client, auth, session_factory) -> Brain:
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    async with session_factory() as session:
        return (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalar_one()


async def test_apply_index_signature_and_key_queries_stay_constant(client, auth, session_factory, engine):
    brain = await _brain(client, auth, session_factory)
    counts: list[int] = []
    for n in (2, 8):
        statements: list[str] = []

        def observe(_conn, _cursor, statement, *_args, statements=statements):
            lowered = statement.lower()
            if lowered.lstrip().startswith("select") and ("signatures" in lowered or "trust_root_keys" in lowered):
                statements.append(statement)

        event.listen(engine.sync_engine, "before_cursor_execute", observe)
        try:
            async with session_factory() as session:
                row = await session.get(Brain, brain.id)
                assert row is not None
                await apply_index(session, row, _many_item_result(n))
        finally:
            event.remove(engine.sync_engine, "before_cursor_execute", observe)
        counts.append(len(statements))
        async with session_factory() as session:
            signatures = (
                (await session.execute(select(Signature).where(Signature.brain_id == brain.id))).scalars().all()
            )
            keys = (
                (await session.execute(select(TrustRootKey).where(TrustRootKey.brain_id == brain.id))).scalars().all()
            )
            assert len(signatures) == n
            assert len(keys) == n
    assert counts[0] == counts[1]


async def test_full_reindex_prunes_heads_for_deleted_tags(client, auth, session_factory):
    brain = await _brain(client, auth, session_factory)
    first = result()
    first.tags.append("release")
    first.heads["release"] = HeadData(
        tag="release",
        manifest_digest=_digest("77"),
        snapshot_digest=HEAD,
        protocol_version=2,
        schema_versions=None,
        trust_root_digest=_digest("c2"),
        module_summary={},
        history_count=1,
    )
    async with session_factory() as session:
        row = await session.get(Brain, brain.id)
        assert row is not None
        await apply_index(session, row, first)
        tags = {
            head.tag
            for head in (await session.execute(select(BrainHead).where(BrainHead.brain_id == brain.id))).scalars()
        }
        assert tags == {"latest", "release"}

    remaining = result()
    remaining.tags = ["latest"]
    async with session_factory() as session:
        row = await session.get(Brain, brain.id)
        assert row is not None
        await apply_index(session, row, remaining)
        tags = {
            head.tag
            for head in (await session.execute(select(BrainHead).where(BrainHead.brain_id == brain.id))).scalars()
        }
        assert tags == {"latest"}
