"""The reader's windowed history: what it audits, what it keeps, and that it is still the runtime's answer."""

from __future__ import annotations

import pytest
from empireo_api.brains.reader import history
from empireo_api.brains.reader.service import make_service


async def test_failure_does_not_poison_the_next_request():
    class Runtime:
        calls = 0

        def history(self, *, limit, offset, include_snapshots):
            self.calls += 1
            assert (limit, offset, include_snapshots) == (1, 2, False)
            if self.calls == 1:
                raise OSError("temporary")
            return {"commits": [{"digest": "ok"}]}

    service = Runtime()
    with pytest.raises(OSError):
        await history.window(service, offset=2, limit=1)
    assert await history.window(service, offset=2, limit=1) == [{"digest": "ok"}]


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


async def test_the_window_is_the_runtimes_own_history(tmp_path):
    """The adapter preserves runtime rows on both supported APIs."""
    from vitruvio.ingest.evidence import Evidence

    service = make_service(tmp_path, "localhost:5050/alice/notes", "latest", insecure=True)
    service.init(write_config=False)
    for n in range(3):
        service.register(
            Evidence(data=f"note {n}".encode(), media_type="text/plain", origin=f"notes/{n}.txt", normalize_with="none")
        )
    commits = service.history()["commits"]
    assert len(commits) >= 3 and commits[0]["head"] is True and commits[0]["actors"]

    rows = await history.window(service, offset=0, limit=200)
    assert [{k: row.get(k) for k in FIELDS} for row in rows] == [{k: c.get(k) for k in FIELDS} for c in commits]
    newest = await history.window(service, offset=1, limit=1)
    assert [row["digest"] for row in newest] == [commits[1]["digest"]]
