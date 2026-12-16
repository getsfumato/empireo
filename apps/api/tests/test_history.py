"""The reader's windowed history: what it audits, what it keeps, and that it is still the runtime's answer."""

from __future__ import annotations

import asyncio

import pytest
from empireo_api.brains.reader import cache, history
from empireo_api.brains.reader.service import make_service

DIGEST = "sha256:" + "dd" * 32
CHAIN = [f"sha256:{n:064x}" for n in range(14)]


class Counted:
    """Stands in for `Audit`: a chain of fourteen, and a record of every turn it was asked to audit."""

    turns: list[list[str]] = []

    def __init__(self, service) -> None:
        pass

    def order(self):
        return list(CHAIN)

    def rows(self, digests, into):
        Counted.turns.append(list(digests))
        into.update({digest: {"digest": digest} for digest in digests})


@pytest.fixture
def counted(monkeypatch):
    monkeypatch.setattr(history, "Audit", Counted)
    monkeypatch.setattr(history, "_kept", {})
    monkeypatch.setattr(Counted, "turns", [])
    return Counted


def audited(counted) -> list[str]:
    return [digest for turn in counted.turns for digest in turn]


async def test_a_window_audits_only_its_rows_and_keeps_them(counted):
    first = await history.window(DIGEST, object(), offset=0, limit=3)
    assert [row["digest"] for row in first] == CHAIN[:3] and audited(counted) == CHAIN[:3]
    assert await history.window(DIGEST, object(), offset=0, limit=3) == first
    assert audited(counted) == CHAIN[:3]  # nothing is audited twice
    overlapping = await history.window(DIGEST, object(), offset=2, limit=3)
    assert [row["digest"] for row in overlapping] == CHAIN[2:5] and audited(counted) == CHAIN[:5]
    assert await history.window(DIGEST, object(), offset=14, limit=3) == []
    assert len(await history.window(DIGEST, object(), offset=12, limit=200)) == 2


async def test_requests_for_the_same_rows_audit_them_once(counted):
    answers = await asyncio.gather(*(history.window(DIGEST, object(), offset=0, limit=10) for _ in range(15)))
    assert all(answer == answers[0] for answer in answers)
    assert sorted(audited(counted)) == CHAIN[:10]
    assert all(len(turn) <= history.TURN for turn in counted.turns)


async def test_a_short_window_is_not_stuck_behind_a_long_one(counted):
    await asyncio.gather(
        history.window(DIGEST, object(), offset=0, limit=12), history.window(DIGEST, object(), offset=12, limit=2)
    )
    assert counted.turns.index(CHAIN[12:14]) < counted.turns.index(CHAIN[8:12])


async def test_an_evicted_install_forgets_its_rows(counted):
    await history.window(DIGEST, object(), offset=0, limit=2)
    cache.forget(DIGEST)
    await history.window(DIGEST, object(), offset=0, limit=2)
    assert audited(counted) == CHAIN[:2] * 2


# What `SnapshotOut` reads from a runtime row.
FIELDS = (
    "digest",
    "parents",
    "created_at",
    "labels",
    "trust_root",
    "block_count",
    "modules",
    "authenticity",
    "actors",
    "assisted_by",
    "integrity",
    "authorized",
    "head",
)


async def test_the_window_is_the_runtimes_own_history(tmp_path, monkeypatch):
    """`Audit` is a port of the runtime's row building. On a real brain the two must give the same rows."""
    from vitruvio.ingest.evidence import Evidence

    monkeypatch.setattr(history, "_kept", {})
    service = make_service(tmp_path, "localhost:5050/alice/notes", "latest", insecure=True)
    service.init(write_config=False)
    for n in range(3):
        service.register(
            Evidence(data=f"note {n}".encode(), media_type="text/plain", origin=f"notes/{n}.txt", normalize_with="none")
        )
    commits = service.history()["commits"]
    assert len(commits) >= 3 and commits[0]["head"] is True and commits[0]["actors"]

    rows = await history.window(DIGEST, service, offset=0, limit=200)
    assert [{k: row.get(k) for k in FIELDS} for row in rows] == [{k: c.get(k) for k in FIELDS} for c in commits]
    newest = await history.window(DIGEST, service, offset=1, limit=1)
    assert [row["digest"] for row in newest] == [commits[1]["digest"]]
