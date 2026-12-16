"""An installed brain's audited history, one window at a time, kept per install.

The runtime's `BrainService.history(limit=n)` audits every snapshot the brain can reach and only then keeps `n`
rows. A row is not cheap: authenticating a snapshot and rehashing the brain it describes take about a second
on a brain of 2,600 blocks, so three rows of a 338-snapshot history cost the same six minutes as all of them.
Until the runtime windows before it audits, this module does. It orders the snapshots as the runtime does, audits
only the rows a page asks for, and keeps each one: an install is addressed by its manifest digest and never
changes, so a row is computed once per process.

One install is audited by one thread at a time, a few rows per turn. A second request for the same rows waits
for them instead of repeating them, and a short window is not stuck behind a long one.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

# Rows audited per turn of an install's lock: a few seconds on a large brain, after which a waiting request runs.
TURN = 4


class Audit:
    """One request's reading of an install's history. Blocking: every method belongs in a thread.

    Port of the row building in `vitruvio.runtime.ops.lifecycle.LifecycleOps.history`, reduced to the fields
    `SnapshotOut` carries. `tests/test_history.py` holds the two to the same answer on a real brain.
    """

    def __init__(self, service: Any) -> None:
        from vitruvio.runtime.assembly import Capability
        from vitruvio.runtime.authorship import AuthorshipAudit

        self._brain = service.brain(Capability.INSPECT)
        self._audit = AuthorshipAudit(self._brain, policy=service.config.project.authenticity.build())

    def order(self) -> list[str]:
        """Every snapshot digest in the runtime's order: the head, then newest first, then the unreadable ones."""
        from vitruvio.runtime.mapping import translated

        with translated():
            head = str(self._brain.snapshot().digest)
            resolved = sorted(
                self._audit.snapshots().values(),
                key=lambda item: (str(item.digest) == head, str(item.created_at), str(item.digest)),
                reverse=True,
            )
            return [str(item.digest) for item in resolved] + self._audit.unresolved_history()

    def rows(self, digests: Sequence[str], into: dict[str, dict[str, Any]]) -> None:
        """Audit each digest and store its row in `into` as it is finished, so abandoned work is not lost."""
        from vitruvio.runtime import wire
        from vitruvio.runtime.mapping import translated

        with translated():
            head = str(self._brain.snapshot().digest)
            snapshots = self._audit.snapshots()
            for digest in digests:
                snapshot = snapshots.get(digest)
                if snapshot is None:
                    into[digest] = {
                        "digest": digest,
                        "head": digest == head,
                        "integrity": None,
                        "authenticity": "unknown",
                        "authorized": False,
                        "actors": [],
                        "assisted_by": [],
                    }
                    continue
                participants = self._audit.participants(snapshot)
                try:
                    state = self._audit.authenticate(snapshot).get("state", "unknown")
                except Exception:  # noqa: BLE001 - the runtime reports an unreadable verdict as unknown
                    state = "unknown"
                try:
                    integrity = self._audit.integrity(snapshot)
                except Exception:  # noqa: BLE001 - and an integrity it could not compute as absent
                    integrity = None
                into[digest] = {
                    **wire.snapshot(snapshot),
                    "actors": participants["actors"],
                    "assisted_by": participants["assisted_by"],
                    "head": digest == head,
                    "integrity": integrity,
                    "authenticity": state,
                    "authorized": state == "authorized",
                }


@dataclass
class _Kept:
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    order: list[str] | None = None
    rows: dict[str, dict[str, Any]] = field(default_factory=dict)


_kept: dict[str, _Kept] = {}


def forget(manifest_digest: str) -> None:
    _kept.pop(manifest_digest, None)


async def window(manifest_digest: str, service: Any, *, offset: int, limit: int) -> list[dict[str, Any]]:
    """Rows `offset` to `offset + limit` of the install's history, auditing only those not audited before."""
    kept = _kept.setdefault(manifest_digest, _Kept())
    audit: Audit | None = None
    if kept.order is None:
        async with kept.lock:
            if kept.order is None:
                audit = await asyncio.to_thread(Audit, service)
                kept.order = await asyncio.to_thread(audit.order)
    wanted = kept.order[offset : offset + limit]
    missing = [digest for digest in wanted if digest not in kept.rows]
    for start in range(0, len(missing), TURN):
        async with kept.lock:
            turn = [digest for digest in missing[start : start + TURN] if digest not in kept.rows]
            if not turn:
                continue
            if audit is None:
                audit = await asyncio.to_thread(Audit, service)
            await asyncio.to_thread(audit.rows, turn, kept.rows)
    return [kept.rows[digest] for digest in wanted]
