"""Per-snapshot browse projection stored next to an immutable install.

The file holds digest-derived rows, the casefolded JSON used by `contains`, reverse
references, and the catalog tree as ids. Signature verdicts stay on the trusted reader.
A format-version or snapshot mismatch rebuilds the file. Writes go to a temporary
file and are renamed into place; existing install files are never opened for write.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import threading
from collections import defaultdict
from pathlib import Path
from typing import Any

from boltzmann.blocks.memory_type import MemoryType
from boltzmann.catalog import Catalog
from boltzmann.identity.digest import OciDigest

FORMAT_VERSION = 5
FILENAME = "projection.sqlite"
SIDECAR = "projection.sqlite.sha256"
TEMP_PREFIX = ".projection-"
_verified: dict[tuple, str] = {}
_verified_lock = threading.Lock()
_rebuilding: set[str] = set()
_rebuilding_lock = threading.Lock()
_error_rebuilds: set[tuple] = set()
_error_rebuilds_lock = threading.Lock()


def projection_path(root: Path) -> Path:
    return Path(root) / FILENAME


def is_projection_temp(name: str) -> bool:
    return name.startswith(TEMP_PREFIX)


class SnapshotProjection:
    """Read-only handle on one built projection. Queries stay on disk."""

    def __init__(self, connection: sqlite3.Connection, *, path: Path | None, owned_dir: Path | None = None):
        self._connection = connection
        self._connection.row_factory = sqlite3.Row
        self.path = path
        self._owned_dir = owned_dir
        self._lock = threading.Lock()

    def close(self) -> None:
        with self._lock:
            self._connection.close()
        if self._owned_dir is not None:
            for child in self._owned_dir.glob("*"):
                child.unlink(missing_ok=True)
            self._owned_dir.rmdir()
            self._owned_dir = None

    def match(self, memory_type: str, needle: str) -> list[str]:
        """Live block ids whose stored search text contains `needle`, in module order."""
        found: list[str] = []
        with self._lock:
            cursor = self._connection.execute(
                "SELECT block_id, search_text FROM blocks WHERE memory_type = ? AND live = 1 ORDER BY position",
                (memory_type,),
            )
            for block_id, text in cursor:
                if text is not None and needle in text:
                    found.append(block_id)
        return found

    def stored_row(self, block_id: str) -> dict[str, Any] | None:
        with self._lock:
            row = self._connection.execute(
                "SELECT row_json FROM rows WHERE block_id = ?", (block_id,)
            ).fetchone()
        return json.loads(row["row_json"]) if row else None

    def module_ids(self, memory_type: str) -> list[str]:
        with self._lock:
            rows = self._connection.execute(
                "SELECT block_id FROM blocks WHERE memory_type = ? ORDER BY position",
                (memory_type,),
            ).fetchall()
        return [row["block_id"] for row in rows]

    def records(self) -> dict[str, list[dict[str, Any]]]:
        index: dict[str, list[dict[str, Any]]] = defaultdict(list)
        with self._lock:
            cursor = self._connection.execute(
                "SELECT target, block_id, record_json FROM records ORDER BY target, position"
            )
            for target, block_id, record_json in cursor:
                index[target].append(dict(block_id=block_id, record=json.loads(record_json)))
        return dict(index)

    def canonical_blobs(self) -> frozenset[str]:
        with self._lock:
            rows = self._connection.execute("SELECT digest FROM canonical_blobs").fetchall()
        return frozenset(row["digest"] for row in rows)

    def catalog(self) -> dict[str, Any]:
        with self._lock:
            meta = {
                row["key"]: row["value"]
                for row in self._connection.execute(
                    "SELECT key, value FROM meta WHERE key LIKE 'catalog.%'"
                )
            }
            schemes = []
            for scheme in self._connection.execute(
                "SELECT name, exclusive FROM schemes ORDER BY position"
            ):
                classes = []
                for item in self._connection.execute(
                    "SELECT class_id, scheme, label, reference, broader_json, narrower_json, "
                    "direct_count, effective_count FROM classes WHERE scheme = ? ORDER BY position",
                    (scheme["name"],),
                ):
                    classes.append(
                        dict(
                            class_id=item["class_id"],
                            scheme=item["scheme"],
                            label=item["label"],
                            reference=item["reference"],
                            broader=json.loads(item["broader_json"]),
                            narrower=json.loads(item["narrower_json"]),
                            direct_source_count=int(item["direct_count"]),
                            effective_source_count=int(item["effective_count"]),
                        )
                    )
                schemes.append(dict(name=scheme["name"], exclusive=bool(scheme["exclusive"]), classes=classes))
            unclassified = [
                row["block_id"]
                for row in self._connection.execute(
                    "SELECT block_id FROM unclassified ORDER BY position"
                )
            ]
        return dict(
            snapshot=meta.get("catalog.snapshot"),
            source_count=int(meta.get("catalog.source_count", "0")),
            schemes=schemes,
            unclassified_ids=unclassified,
        )

    def class_by_reference(self, reference: str) -> dict[str, Any] | None:
        with self._lock:
            item = self._connection.execute(
                "SELECT class_id, scheme, label, reference, broader_json, narrower_json, "
                "direct_count, effective_count FROM classes WHERE reference = ?",
                (reference,),
            ).fetchone()
        if item is None:
            return None
        return dict(
            class_id=item["class_id"],
            scheme=item["scheme"],
            label=item["label"],
            reference=item["reference"],
            broader=json.loads(item["broader_json"]),
            narrower=json.loads(item["narrower_json"]),
            direct_source_count=int(item["direct_count"]),
            effective_source_count=int(item["effective_count"]),
        )

    def class_source_ids(
        self, class_id: str, membership: str, *, limit: int, offset: int
    ) -> tuple[list[str], int]:
        """Paged source ids for one class, in the same order the tree used to embed."""
        if membership not in {"direct", "effective"}:
            raise ValueError("membership must be direct or effective")
        with self._lock:
            matched = self._connection.execute(
                "SELECT COUNT(*) FROM class_sources WHERE class_id = ? AND membership = ?",
                (class_id, membership),
            ).fetchone()[0]
            rows = self._connection.execute(
                "SELECT block_id FROM class_sources WHERE class_id = ? AND membership = ? "
                "ORDER BY position LIMIT ? OFFSET ?",
                (class_id, membership, limit, offset),
            ).fetchall()
        return [row["block_id"] for row in rows], int(matched)

    def unclassified_ids(self, *, limit: int, offset: int) -> tuple[list[str], int]:
        with self._lock:
            matched = self._connection.execute("SELECT COUNT(*) FROM unclassified").fetchone()[0]
            rows = self._connection.execute(
                "SELECT block_id FROM unclassified ORDER BY position LIMIT ? OFFSET ?",
                (limit, offset),
            ).fetchall()
        return [row["block_id"] for row in rows], int(matched)

    def all_class_source_ids(self, class_id: str, membership: str) -> list[str]:
        if membership not in {"direct", "effective"}:
            raise ValueError("membership must be direct or effective")
        with self._lock:
            rows = self._connection.execute(
                "SELECT block_id FROM class_sources WHERE class_id = ? AND membership = ? ORDER BY position",
                (class_id, membership),
            ).fetchall()
        return [row["block_id"] for row in rows]


def ensure_projection(reader: Any, root: Path | None, *, force: bool = False) -> tuple[SnapshotProjection, bool]:
    """Open a valid projection, building one when the install has none or the format changed.

    Returns the handle and whether this call wrote a new file.
    """
    snapshot = str(reader.brain.snapshot().digest)
    if root is None:
        return _memory_projection(reader), False
    root = Path(root)
    destination = projection_path(root)
    if not force:
        opened = _open_if_valid(destination, snapshot)
        if opened is not None:
            return opened, False
    fd = os.open(root, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        if not force:
            opened = _open_if_valid(destination, snapshot)
            if opened is not None:
                return opened, False
        _rebuild(reader, root, destination, snapshot)
        opened = _open_if_valid(destination, snapshot)
        if opened is None:
            raise OSError("projection rebuild did not produce a readable file")
        return opened, True
    finally:
        fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def write_projection(reader: Any, root: Path) -> Path:
    """Build the projection into `root` during install, before the layout is published."""
    snapshot = str(reader.brain.snapshot().digest)
    destination = projection_path(root)
    _rebuild(reader, Path(root), destination, snapshot)
    return destination


def sweep_projection_temps(root: Path) -> list[str]:
    """Remove leftover temporary projection files inside one install directory.

    A lazy rebuild holds an exclusive flock on the install directory. If that lock is
    busy the sweep skips the directory rather than unlinking a temp that is still being
    written.
    """
    removed: list[str] = []
    if root.is_symlink() or not root.is_dir():
        return removed
    key = str(root.resolve())
    with _rebuilding_lock:
        if key in _rebuilding:
            return removed
    fd = os.open(root, os.O_RDONLY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno in {errno.EAGAIN, errno.EACCES, errno.EWOULDBLOCK}:
                return removed
            raise
        with _rebuilding_lock:
            if key in _rebuilding:
                return removed
        for child in root.iterdir():
            if child.is_symlink() or not child.is_file() or not is_projection_temp(child.name):
                continue
            try:
                child.unlink()
            except OSError:
                continue
            removed.append(str(child))
        return removed
    finally:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        os.close(fd)


def _memory_projection(reader: Any) -> SnapshotProjection:
    connection = sqlite3.connect(":memory:", check_same_thread=False)
    _build_into(connection, reader, str(reader.brain.snapshot().digest))
    return SnapshotProjection(connection, path=None)


def _file_identity(path: Path) -> tuple:
    status = path.stat()
    return (str(path), status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns)


def _open_if_valid(path: Path, snapshot: str) -> SnapshotProjection | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        identity = _file_identity(path)
    except OSError:
        return None
    try:
        connection = sqlite3.connect(f"file:{path}?mode=ro", uri=True, check_same_thread=False)
    except sqlite3.Error:
        return None
    try:
        meta = dict(connection.execute("SELECT key, value FROM meta"))
        if meta.get("format_version") != str(FORMAT_VERSION) or meta.get("snapshot") != snapshot:
            connection.close()
            return None
        expected = _read_sidecar(path)
        if not expected:
            connection.close()
            return None
        with _verified_lock:
            cached = _verified.get(identity)
        if cached != expected:
            observed = _file_digest(path)
            if observed != expected:
                connection.close()
                return None
            with _verified_lock:
                _verified[identity] = expected
                while len(_verified) > 256:
                    _verified.pop(next(iter(_verified)))
        # The connection, sidecar and hash are separate path lookups. A replacement
        # published while this open ran must not leave us holding the previous inode.
        try:
            current = _file_identity(path)
        except OSError:
            connection.close()
            return None
        if current != identity or _read_sidecar(path) != expected:
            connection.close()
            return None
    except (sqlite3.Error, json.JSONDecodeError, KeyError, TypeError, ValueError):
        connection.close()
        return None
    return SnapshotProjection(connection, path=path)


def _clear_blocking_destination(destination: Path) -> None:
    """A directory or other non-file at the projection path cannot be replaced by rename."""
    if destination.is_symlink() or not destination.exists():
        return
    if destination.is_dir():
        shutil.rmtree(destination)


def _fsync_directory(root: Path) -> None:
    fd = os.open(root, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _rebuild(reader: Any, root: Path, destination: Path, snapshot: str) -> None:
    key = str(Path(root).resolve())
    with _rebuilding_lock:
        _rebuilding.add(key)
    last_error: BaseException | None = None
    try:
        for _attempt in range(2):
            tmp = root / f"{TEMP_PREFIX}{os.urandom(8).hex()}"
            try:
                connection = sqlite3.connect(tmp)
                try:
                    _build_into(connection, reader, snapshot)
                finally:
                    connection.close()
                _clear_blocking_destination(destination)
                os.replace(tmp, destination)
                _write_sidecar(root, destination)
                _fsync_directory(root)
                return
            except FileNotFoundError as exc:
                last_error = exc
            finally:
                if tmp.exists():
                    tmp.unlink(missing_ok=True)
        if last_error is not None:
            raise last_error
    finally:
        with _rebuilding_lock:
            _rebuilding.discard(key)


def _build_into(connection: sqlite3.Connection, reader: Any, snapshot: str) -> None:
    connection.execute("PRAGMA journal_mode = DELETE")
    connection.execute("PRAGMA synchronous = FULL")
    connection.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE blocks (
            memory_type TEXT NOT NULL,
            position INTEGER NOT NULL,
            block_id TEXT NOT NULL,
            live INTEGER NOT NULL,
            search_text TEXT,
            PRIMARY KEY (memory_type, position)
        );
        CREATE TABLE rows (block_id TEXT PRIMARY KEY, memory_type TEXT NOT NULL, row_json TEXT NOT NULL);
        CREATE TABLE records (
            target TEXT NOT NULL,
            position INTEGER NOT NULL,
            block_id TEXT NOT NULL,
            record_json TEXT NOT NULL,
            PRIMARY KEY (target, position)
        );
        CREATE TABLE canonical_blobs (digest TEXT PRIMARY KEY);
        CREATE TABLE schemes (name TEXT PRIMARY KEY, exclusive INTEGER NOT NULL, position INTEGER NOT NULL);
        CREATE TABLE classes (
            class_id TEXT PRIMARY KEY,
            scheme TEXT NOT NULL,
            label TEXT NOT NULL,
            reference TEXT NOT NULL,
            broader_json TEXT NOT NULL,
            narrower_json TEXT NOT NULL,
            direct_count INTEGER NOT NULL,
            effective_count INTEGER NOT NULL,
            position INTEGER NOT NULL
        );
        CREATE UNIQUE INDEX classes_reference ON classes(reference);
        CREATE TABLE class_sources (
            class_id TEXT NOT NULL,
            membership TEXT NOT NULL,
            position INTEGER NOT NULL,
            block_id TEXT NOT NULL,
            PRIMARY KEY (class_id, membership, position)
        );
        CREATE TABLE unclassified (position INTEGER PRIMARY KEY, block_id TEXT NOT NULL);
        """
    )
    records = _scan_records(reader)
    blobs = _scan_canonical_blobs(reader)
    _store_records(connection, records)
    connection.executemany("INSERT INTO canonical_blobs(digest) VALUES (?)", [(digest,) for digest in sorted(blobs)])
    canonical_ids = _store_modules(connection, reader, records, blobs)
    _store_catalog(connection, reader, canonical_ids)
    connection.executemany(
        "INSERT INTO meta(key, value) VALUES (?, ?)",
        (("format_version", str(FORMAT_VERSION)), ("snapshot", snapshot)),
    )
    connection.commit()


def sidecar_path(root: Path) -> Path:
    return Path(root) / SIDECAR


def _file_digest(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def _read_sidecar(projection: Path) -> str | None:
    sidecar = projection.with_name(SIDECAR)
    if sidecar.is_symlink() or not sidecar.is_file():
        return None
    try:
        value = sidecar.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def _write_sidecar(root: Path, projection: Path) -> None:
    digest = _file_digest(projection)
    destination = sidecar_path(root)
    tmp = Path(root) / f"{TEMP_PREFIX}sha-{os.urandom(8).hex()}"
    try:
        with tmp.open("w", encoding="utf-8") as handle:
            handle.write(digest + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        if destination.is_dir() and not destination.is_symlink():
            shutil.rmtree(destination)
        os.replace(tmp, destination)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)


def projection_identity(root: Path | None) -> tuple | None:
    if root is None:
        return None
    path = projection_path(root)
    try:
        return _file_identity(path)
    except OSError:
        return (str(path),)


def claim_error_rebuild(identity: tuple | None) -> bool:
    """Allow one query-error rebuild per projection file identity in this process."""
    if identity is None:
        return False
    with _error_rebuilds_lock:
        if identity in _error_rebuilds:
            return False
        _error_rebuilds.add(identity)
        while len(_error_rebuilds) > 256:
            _error_rebuilds.pop()
        return True


def _scan_records(reader: Any) -> dict[str, list[dict[str, Any]]]:
    index: dict[str, list[dict[str, Any]]] = defaultdict(list)
    if MemoryType.PROVENANCE not in reader.brain.snapshot().modules:
        return {}
    for identity in reader.live_ids(MemoryType.PROVENANCE):
        record = reader.brain.resolve(identity).payload()["record"]
        targets = {
            record.get("block"),
            record.get("supersedes"),
            record.get("cascaded_from"),
            *record.get("blocks", []),
            *record.get("derived_from", []),
        }
        for target in targets:
            if target:
                index[target].append(dict(block_id=str(identity), record=record))
    return dict(index)


def _scan_canonical_blobs(reader: Any) -> frozenset[str]:
    if MemoryType.CANONICAL not in reader.brain.snapshot().modules:
        return frozenset()
    found = []
    for identity in reader.live_ids(MemoryType.CANONICAL):
        blob = reader.brain.resolve(identity).payload()["blob"]
        if reader.brain.store.is_resolvable(OciDigest.parse(blob)):
            found.append(blob)
    return frozenset(found)


def _store_records(connection: sqlite3.Connection, records: dict[str, list[dict[str, Any]]]) -> None:
    rows = []
    for target, entries in records.items():
        for position, entry in enumerate(entries):
            rows.append((target, position, entry["block_id"], json.dumps(entry["record"], ensure_ascii=False)))
    connection.executemany(
        "INSERT INTO records(target, position, block_id, record_json) VALUES (?, ?, ?, ?)",
        rows,
    )


def _store_modules(
    connection: sqlite3.Connection,
    reader: Any,
    records: dict[str, list[dict[str, Any]]],
    blobs: frozenset[str],
) -> list[str]:
    snapshot = reader.brain.snapshot()
    canonical_ids: list[str] = []
    for kind in MemoryType:
        ref = snapshot.modules.get(kind)
        if not ref:
            continue
        for position, identity in enumerate(reader.brain.module(kind).block_ids):
            block_id = str(identity)
            live = reader.available(kind, identity)
            search_text = None
            if live:
                resolved = reader.resolve(block_id)
                search_text = json.dumps(resolved, ensure_ascii=False).casefold()
            stored = _digest_row(reader, identity, kind, records, blobs)
            connection.execute(
                "INSERT INTO blocks(memory_type, position, block_id, live, search_text) VALUES (?, ?, ?, ?, ?)",
                (kind.value, position, block_id, int(live), search_text),
            )
            connection.execute(
                "INSERT OR REPLACE INTO rows(block_id, memory_type, row_json) VALUES (?, ?, ?)",
                (block_id, kind.value, json.dumps(stored, ensure_ascii=False)),
            )
            if kind == MemoryType.CANONICAL:
                canonical_ids.append(block_id)
    return canonical_ids


def _digest_row(
    reader: Any,
    identity: Any,
    memory_type: MemoryType,
    records: dict[str, list[dict[str, Any]]],
    blobs: frozenset[str],
) -> dict[str, Any]:
    """The browse row without signature-derived `actor_verified` flags."""
    if not reader.available(memory_type, identity):
        return dict(block_id=str(identity), memory_type=memory_type.value, title=str(identity), resolvable=False)
    item = reader.resolve(str(identity))
    payload = item.pop("payload")
    if memory_type == MemoryType.CANONICAL and payload["blob"] not in blobs:
        payload.pop("blob")
    fields = payload.get("record", payload)
    claims = []
    origin = fields.get("origin")
    for entry in records.get(str(identity), []):
        record = entry["record"]
        if record.get("block") != str(identity):
            continue
        if record.get("record_type") == "registration":
            origin = origin or record.get("origin")
        if actor := record.get("actor"):
            claims.append(
                dict(
                    actor=actor,
                    assisted_by=record.get("assisted_by", []),
                    record_id=entry["block_id"],
                )
            )
    title = next(
        (
            fields[key]
            for key in ("label", "title", "name", "statement", "record_type", "media_type")
            if isinstance(fields.get(key), str)
        ),
        str(identity),
    )
    return dict(
        **item,
        title=title,
        origin=origin,
        authorship={"claims": claims},
        detail=fields.get("statement", ""),
        kind=fields.get("kind", fields.get("record_type")),
        resolvable=True,
        **{k: payload[k] for k in ("blob", "media_type", "size", "evidence") if k in payload},
    )


def _store_catalog(connection: sqlite3.Connection, reader: Any, canonical_ids: list[str]) -> None:
    catalog = Catalog(reader.brain.modules())
    exclusive: dict[str, bool] = {}
    if catalog.schemes and MemoryType.SEMANTIC in reader.brain.snapshot().modules:
        for identity in reader.live_ids(MemoryType.SEMANTIC):
            payload = reader.brain.resolve(identity).payload()
            if payload.get("kind") == "scheme":
                exclusive[payload["scheme"]] = bool(payload.get("exclusive"))
    placed: set[str] = set()
    class_position = 0
    for scheme_position, scheme in enumerate(catalog.schemes):
        connection.execute(
            "INSERT INTO schemes(name, exclusive, position) VALUES (?, ?, ?)",
            (scheme, int(exclusive.get(scheme, False)), scheme_position),
        )
        for label, identity in catalog.classes_in(scheme):
            node = catalog.browse(identity).nodes[0]
            direct = list(map(str, node.direct_sources))
            effective = list(map(str, node.sources))
            placed.update(direct)
            connection.execute(
                "INSERT INTO classes(class_id, scheme, label, reference, broader_json, narrower_json, "
                "direct_count, effective_count, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(identity),
                    scheme,
                    label,
                    f"{scheme}/{label}",
                    json.dumps(list(map(str, node.broader))),
                    json.dumps(list(map(str, node.narrower))),
                    len(direct),
                    len(effective),
                    class_position,
                ),
            )
            connection.executemany(
                "INSERT INTO class_sources(class_id, membership, position, block_id) VALUES (?, ?, ?, ?)",
                [(str(identity), "direct", position, block_id) for position, block_id in enumerate(direct)]
                + [(str(identity), "effective", position, block_id) for position, block_id in enumerate(effective)],
            )
            class_position += 1
    unclassified = [block_id for block_id in canonical_ids if block_id not in placed]
    connection.executemany(
        "INSERT INTO unclassified(position, block_id) VALUES (?, ?)",
        list(enumerate(unclassified)),
    )
    connection.executemany(
        "INSERT INTO meta(key, value) VALUES (?, ?)",
        (
            ("catalog.snapshot", str(reader.brain.snapshot().digest)),
            ("catalog.source_count", str(len(canonical_ids))),
        ),
    )


def present_row(stored: dict[str, Any], verified_records: dict[str, Any]) -> dict[str, Any]:
    """Apply the current reader's trust overlay to a digest-derived stored row."""
    if not stored.get("resolvable"):
        return dict(stored)
    claims = []
    for claim in stored.get("authorship", {}).get("claims", []):
        actor = claim["actor"]
        claims.append(
            dict(
                actor=actor,
                assisted_by=claim.get("assisted_by", []),
                actor_verified=actor["id"] in verified_records.get(claim["record_id"], ()),
            )
        )
    row = dict(stored)
    row["authorship"] = {"claims": claims}
    return row
