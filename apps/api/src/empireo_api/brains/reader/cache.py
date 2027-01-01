"""Installs as state: one row per manifest digest, one install at a time per digest, services kept open."""

from __future__ import annotations

import asyncio
import logging
import shutil
from collections import OrderedDict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.reader.media import drop_media
from empireo_api.brains.reader.projection import sweep_projection_temps
from empireo_api.brains.reader.service import (
    REPLACING_PREFIX,
    STAGING_PREFIX,
    InstallRefused,
    disk_usage,
    install_root,
    open_service,
)
from empireo_api.db import Brain, BrainHead, BrainInstall, SessionLocal
from empireo_api.db.base import utcnow
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from empireo_api.storage import media_storage

log = logging.getLogger("empireo.reader")

# Bound the process-local reader cache so a long-lived API cannot retain every digest it has ever opened.
MAX_OPEN_READERS = 32

# An install used this recently is kept even when the cache is over its limit.
RECENT_USE = timedelta(minutes=10)

_services: OrderedDict[str, Any] = OrderedDict()
# where each was opened: another process may delete an install, and the same content come back at another path
_opened_at: dict[str, str] = {}
# whether the path existed when the reader was opened; fake test paths never existed and must still be reusable
_opened_exists: dict[str, bool] = {}
_service_locks: dict[str, _ServiceLock] = {}
_holds: dict[str, int] = {}


class _ServiceLock:
    """One asyncio lock plus a waiter count so cleanup cannot drop a queued caller."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.refs = 0


async def get_install(session: AsyncSession, manifest_digest: str) -> BrainInstall | None:
    return await session.get(BrainInstall, manifest_digest)


async def ensure_install(
    session: AsyncSession, brain: Brain, tag: str, manifest_digest: str, key: SigningKey | None
) -> BrainInstall:
    """The row for this digest, starting the install when nothing is running or ready."""
    repository = brain.repository
    row = await session.get(BrainInstall, manifest_digest)
    if row is None:
        await session.execute(
            insert(BrainInstall)
            .values(
                manifest_digest=manifest_digest,
                repository=repository,
                tag=tag,
                path=str(install_root(repository, manifest_digest)),
                state="planned",
            )
            .on_conflict_do_nothing(index_elements=[BrainInstall.manifest_digest])
        )
        row = await session.get(BrainInstall, manifest_digest, with_for_update=True)
        if row is None:
            raise HTTPException(503, {"code": "install_pending"})
        await session.commit()
        await session.refresh(row)
    if row.state == "ready":
        row.last_used_at = utcnow()
        await session.commit()
        return row
    # `installing` with a live lock means a worker is pulling. With no lock, the job is gone: queue it again.
    if row.state == "installing":
        from empireo_api.jobs import queue_install
        from empireo_api.locks import lock_held

        if not await lock_held("install", manifest_digest):
            await queue_install(manifest_digest)
        return row
    if key is None:
        row.state = "failed"
        row.error = {"code": "token_key_missing", "message": "the registry token key is not configured"}
        await session.commit()
        return row
    row.state = "installing"
    row.error = None
    await session.commit()
    from empireo_api.jobs import queue_install

    await queue_install(manifest_digest)
    return row


async def _finish(manifest_digest: str, outcome: Any = None, error: dict[str, Any] | None = None) -> None:
    async with SessionLocal() as session:
        row = await session.get(BrainInstall, manifest_digest)
        if row is not None:
            if error is not None:
                # A lost lock must not stamp `failed` onto a row another worker already finished.
                if error.get("code") == "lock_expired" and row.state != "installing":
                    return
                row.state = "failed"
                row.error = error
            else:
                row.state = "ready"
                row.error = None
                row.snapshot_digest = outcome.snapshot_digest
                row.fetch_bytes = outcome.fetch_bytes
                row.disk_bytes = outcome.disk_bytes
                row.block_count = outcome.block_count
                row.integrity = outcome.integrity
                row.roots = outcome.roots
                row.verified_at = utcnow()
                row.authenticity = outcome.authenticity
                row.attribution = outcome.attribution
                row.signature_refs = outcome.signature_refs
            row.last_used_at = utcnow()
            await session.commit()
    await evict_if_needed()


def matches_evidence(row: BrainInstall, brain: Brain, head: BrainHead) -> bool:
    return (
        row.repository == brain.repository
        and row.tag == head.tag
        and set(row.signature_refs or []) == set(head.signature_refs or [])
    )


def scoped_reader(service, row: BrainInstall, brain: Brain, head: BrainHead):
    """Share immutable bytes without sharing detached signature decisions."""
    if matches_evidence(row, brain, head):
        return service
    return service.untrusted()


async def _live_install(row: BrainInstall) -> tuple[BrainInstall | None, str]:
    """Refresh the install row.

    Returns `("db", row)` when the row is still there, `("missing", None)` when the database
    answered and the row is gone, and `("fallback", row)` when the refresh itself failed.
    Tests may pass a detached install; a failed refresh keeps that fallback.
    """
    try:
        async with SessionLocal() as session:
            live = await session.get(BrainInstall, row.manifest_digest)
            if live is None:
                return None, "missing"
            session.expunge(live)
            return live, "db"
    except Exception:
        log.warning("could not refresh install row %s", row.manifest_digest)
        return row, "fallback"


def _close_reader(service: Any) -> None:
    brain = getattr(service, "brain", None)
    store = getattr(brain, "store", None)
    for obj in (service, brain, store):
        closer = getattr(obj, "close", None)
        if callable(closer):
            try:
                closer()
            except Exception:
                log.warning("could not close a cached reader")


def _borrow_service_lock(manifest_digest: str) -> _ServiceLock:
    entry = _service_locks.get(manifest_digest)
    if entry is None:
        entry = _ServiceLock()
        _service_locks[manifest_digest] = entry
    entry.refs += 1
    return entry


def _drop_idle_lock(manifest_digest: str) -> None:
    entry = _service_locks.get(manifest_digest)
    if entry is None:
        return
    if entry.refs > 0 or entry.lock.locked() or manifest_digest in _services:
        return
    _service_locks.pop(manifest_digest, None)


def _bound_readers(keep: str) -> None:
    """Drop least-recently-used readers, and idle locks, so the maps cannot grow without bound."""
    while len(_services) > MAX_OPEN_READERS:
        dropped = False
        for digest in list(_services):
            if digest == keep or _holds.get(digest, 0) > 0:
                continue
            entry = _service_locks.get(digest)
            if entry is not None and (entry.lock.locked() or entry.refs > 0):
                continue
            forget(digest)
            dropped = True
            break
        if not dropped:
            break
    _sweep_idle_locks(keep)


def _stale_cached(digest: str, row: BrainInstall, source: str) -> bool:
    service = _services.get(digest)
    if service is None:
        return False
    opened = _opened_at.get(digest)
    if opened != row.path:
        return True
    if source == "db" and row.state == "evicted":
        return True
    return bool(_opened_exists.get(digest) and not Path(row.path).exists())


def _sweep_idle_locks(keep: str | None = None) -> None:
    if len(_service_locks) <= MAX_OPEN_READERS * 2:
        for digest in list(_service_locks):
            if digest == keep:
                continue
            _drop_idle_lock(digest)
        return
    for digest, entry in list(_service_locks.items()):
        if digest == keep or digest in _services or entry.lock.locked() or entry.refs > 0 or _holds.get(digest, 0) > 0:
            continue
        _service_locks.pop(digest, None)


async def service_for(row: BrainInstall) -> Any:
    """The open SDK reader for a ready install, built once per process."""
    digest = row.manifest_digest
    entry = _borrow_service_lock(digest)
    try:
        async with entry.lock:
            live, source = await _live_install(row)
            if source == "missing" or live is None:
                forget(digest)
                raise HTTPException(
                    409,
                    {"code": "not_installed", "state": "absent", "manifest_digest": digest},
                )
            if _stale_cached(digest, live, source):
                forget(digest)
            if source == "db" and (live.state != "ready" or not Path(live.path).exists()):
                forget(digest)
                raise HTTPException(
                    409,
                    {"code": "not_installed", "state": live.state, "manifest_digest": digest},
                )
            service = _services.get(digest)
            opened_now = service is None or _opened_at.get(digest) != live.path
            if opened_now:
                try:
                    service = await asyncio.to_thread(open_service, Path(live.path))
                except InstallRefused as exc:
                    raise HTTPException(409, {"code": exc.code, "message": str(exc)}) from exc
            snapshot = live.snapshot_digest or row.snapshot_digest
            if str(service.brain.snapshot().digest) != snapshot:
                raise HTTPException(409, {"code": "snapshot_changed"})
            if getattr(service, "projection_written", False):
                measured = await asyncio.to_thread(disk_usage, Path(live.path))
                if live.disk_bytes != measured:
                    await _store_disk_bytes(digest, measured)
                    live.disk_bytes = measured
                service.projection_written = False
            _services[digest] = service
            _services.move_to_end(digest)
            _opened_at[digest] = live.path
            _opened_exists[digest] = Path(live.path).exists()
            _bound_readers(digest)
        return service
    finally:
        entry.refs = max(0, entry.refs - 1)
        _drop_idle_lock(digest)
        _sweep_idle_locks(digest if digest in _services else None)


@asynccontextmanager
async def hold_reader(row: BrainInstall) -> AsyncIterator[Any]:
    """Open a reader and keep a lease until the caller is done with the install."""
    from empireo_api.locks import hold_lease

    digest = row.manifest_digest
    _holds[digest] = _holds.get(digest, 0) + 1
    try:
        async with hold_lease(digest):
            yield await service_for(row)
    finally:
        remaining = _holds.get(digest, 1) - 1
        if remaining <= 0:
            _holds.pop(digest, None)
        else:
            _holds[digest] = remaining


async def run(service: Any, method: str, *args: Any, **kwargs: Any) -> Any:
    """Every SDK read is synchronous: call it off the loop."""
    return await asyncio.to_thread(getattr(service, method), *args, **kwargs)


async def _store_disk_bytes(manifest_digest: str, size: int) -> None:
    try:
        async with SessionLocal() as session:
            row = await session.get(BrainInstall, manifest_digest)
            if row is not None:
                row.disk_bytes = size
                await session.commit()
    except Exception:
        log.warning("could not record install size %s", manifest_digest)


def forget(manifest_digest: str) -> None:
    service = _services.pop(manifest_digest, None)
    _opened_at.pop(manifest_digest, None)
    _opened_exists.pop(manifest_digest, None)
    if service is not None:
        _close_reader(service)
    _drop_idle_lock(manifest_digest)


def _known_bytes(row: BrainInstall) -> int | None:
    """Recorded size, or the directory measured now. None when a ready install cannot be measured."""
    if row.disk_bytes is not None:
        return int(row.disk_bytes)
    measured = _measure(Path(row.path))
    if measured is None and row.state == "ready":
        return None
    return measured


def _measure(path: Path) -> int | None:
    try:
        if not path.exists():
            return None
        if path.is_file():
            return path.stat().st_size
        total = 0
        for child in path.rglob("*"):
            if child.is_file():
                total += child.stat().st_size
        return total
    except OSError:
        return None


def _remove_tree(path: str) -> bool:
    target = Path(path)
    try:
        if not target.exists():
            return True
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target)
        else:
            target.unlink()
    except OSError:
        log.warning("could not remove install directory %s", target)
        return False
    return True


def discard(path: str) -> bool:
    """Delete an install and its media. The media first: the list of it is in the install, so a store that fails leaves
    both for the next try."""
    try:
        drop_media(Path(path), media_storage())
    except (OSError, ValueError) as exc:
        log.warning("could not delete the media of an install: %s", type(exc).__name__)
        return False
    return _remove_tree(path)


async def _protected_digests(session: AsyncSession) -> set[str]:
    """Open installs in this process, and installs another process marked open or is writing.

    What is merely the head of a brain is not protected: it is installed again when somebody opens it, and a cache that
    may not drop the heads grows with every brain that is published. The worker does not share `_services` with the API;
    a Redis lease is how a read in the API stays off the eviction list.
    """
    from empireo_api.locks import leased_digests, locked_idents

    protected = set(_services) | await leased_digests() | await locked_idents("install")
    installing = await session.execute(select(BrainInstall.manifest_digest).where(BrainInstall.state == "installing"))
    protected.update(installing.scalars())
    # somebody is going through its pages: between two requests nothing holds it
    recent = await session.execute(
        select(BrainInstall.manifest_digest).where(BrainInstall.last_used_at > utcnow() - RECENT_USE)
    )
    protected.update(recent.scalars())
    return protected


def _digest_hex(manifest_digest: str) -> str:
    return manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest


def _staging_digest_hex(name: str) -> str | None:
    """The digest hex encoded in a staging or replacing directory name, if it has one."""
    for prefix in (STAGING_PREFIX, REPLACING_PREFIX):
        if name.startswith(prefix):
            rest = name[len(prefix) :]
            hex_part, _, _suffix = rest.partition("-")
            if len(hex_part) == 64 and all(c in "0123456789abcdef" for c in hex_part):
                return hex_part
    return None


def _remove_staging(path: Path) -> None:
    try:
        if path.is_symlink() or not path.is_dir():
            return
        shutil.rmtree(path)
    except OSError:
        log.warning("could not remove staging directory %s", path)


def _restore_replacing(parent: Path, hex_part: str) -> None:
    """Put a fallback `.replacing-*` tree back if a crash left the live root missing."""
    root = parent / hex_part
    if root.exists():
        return
    candidates = sorted(
        child
        for child in parent.iterdir()
        if child.is_dir() and not child.is_symlink() and child.name.startswith(f"{REPLACING_PREFIX}{hex_part}-")
    )
    if candidates:
        candidates[0].rename(root)


async def _sweep_digest(parent: Path, hex_part: str) -> list[str]:
    """Take the digest lock, then restore or delete leftover staging for that digest."""
    from empireo_api.locks import JobLock

    lock = JobLock("install", f"sha256:{hex_part}")
    if not await lock.acquire():
        return []
    removed: list[str] = []
    try:
        await asyncio.to_thread(_restore_replacing, parent, hex_part)
        root = parent / hex_part
        for child in list(parent.iterdir()):
            if child.is_symlink() or not child.is_dir():
                continue
            if _staging_digest_hex(child.name) != hex_part:
                continue
            if child.name.startswith(REPLACING_PREFIX) and not root.exists():
                continue
            await asyncio.to_thread(_remove_staging, child)
            removed.append(str(child))
        if root.is_dir() and not root.is_symlink():
            removed.extend(await asyncio.to_thread(sweep_projection_temps, root))
    finally:
        await lock.release()
    return removed


async def sweep_staging() -> list[str]:
    """Delete leftover install staging. Each digest is locked before its directories are touched.

    A Redis error skips the sweep and deletes nothing. A lock that cannot be acquired means an
    install is live, or a crashed worker's lock has not yet expired; the periodic sweep retries.
    """
    from empireo_api.locks import locked_idents

    root = settings.cache_dir
    if root.is_symlink() or not root.is_dir():
        return []
    try:
        locked = await locked_idents("install", strict=True)
    except Exception:
        log.warning("staging sweep skipped: install locks could not be read")
        return []
    locked_hex = {_digest_hex(digest) for digest in locked}
    removed: list[str] = []
    seen: set[tuple[str, str]] = set()
    for parent in root.iterdir():
        if parent.name == "planning" or parent.is_symlink() or not parent.is_dir():
            continue
        for child in list(parent.iterdir()):
            if child.is_symlink() or not child.is_dir():
                continue
            hex_part = _staging_digest_hex(child.name)
            if hex_part is not None:
                key = (str(parent), hex_part)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    removed.extend(await _sweep_digest(parent, hex_part))
                except Exception:
                    log.warning("staging sweep stopped: install lock failed")
                    return removed
                continue
            if child.name.startswith("tmp"):
                try:
                    live = await locked_idents("install", strict=True)
                except Exception:
                    log.warning("staging sweep stopped: install locks could not be read")
                    return removed
                if live or locked_hex:
                    continue
                # Recheck by taking no digest lock: a live install of any digest keeps legacy tmp*.
                await asyncio.to_thread(_remove_staging, child)
                removed.append(str(child))
                continue
            if len(child.name) == 64 and all(c in "0123456789abcdef" for c in child.name):
                hex_part = child.name
                key = (str(parent), hex_part)
                if key in seen:
                    continue
                seen.add(key)
                try:
                    removed.extend(await _sweep_digest(parent, hex_part))
                except Exception:
                    log.warning("staging sweep stopped: install lock failed")
                    return removed
            continue
    return removed


async def _digest_busy(manifest_digest: str) -> bool:
    """True when this process or a reader lease still needs the digest.

    The caller already holds the install lock, so a lock check here would always succeed.
    """
    from empireo_api.locks import lease_held

    if manifest_digest in _services or _holds.get(manifest_digest, 0) > 0:
        return True
    # lease_held reads ZRANGEBYSCORE now..+inf under the install lock the caller already holds.
    return await lease_held(manifest_digest)


async def _evict_row(row: BrainInstall) -> bool:
    """Re-check the lease under the install lock, then delete. False when the install stays."""
    from empireo_api.locks import JobLock

    lock = JobLock("install", row.manifest_digest)
    try:
        held = await lock.acquire()
    except Exception:
        log.warning("could not lock %s for eviction", row.manifest_digest)
        return False
    if not held:
        return False
    try:
        if await _digest_busy(row.manifest_digest):
            return False
        # Re-check immediately before delete: a reader may have leased while we held the lock wait.
        if await _digest_busy(row.manifest_digest):
            return False
        from empireo_api.proposals.workspace import planning_holds

        if planning_holds(row.manifest_digest):
            return False
        if not await asyncio.to_thread(discard, row.path):
            return False
        row.state = "evicted"
        forget(row.manifest_digest)
        return True
    finally:
        await lock.release()


async def evict_if_needed(session: AsyncSession | None = None) -> list[str]:
    """Drop the oldest unused installs until the cache is within `settings.cache_max_bytes`.

    The worker calls this after an install and when it starts. A missing directory is skipped, not an error.
    """

    async def _run(bound: AsyncSession) -> list[str]:
        protected = await _protected_digests(bound)
        rows = list(
            (
                await bound.execute(
                    select(BrainInstall)
                    .where(BrainInstall.state != "evicted")
                    .order_by(BrainInstall.last_used_at.asc(), BrainInstall.manifest_digest.asc())
                )
            ).scalars()
        )
        # measuring walks the disk, and the lock heartbeats of this worker share the loop
        sizes = await asyncio.to_thread(lambda: [_known_bytes(row) for row in rows])
        sized = list(zip(rows, sizes, strict=True))
        from empireo_api.proposals.workspace import workspace_extra_bytes

        total = sum(size for _, size in sized if size is not None)
        total += await asyncio.to_thread(workspace_extra_bytes, [Path(row.path) for row in rows])
        limit = settings.cache_max_bytes
        evicted: list[str] = []
        for row, size in sized:
            if total <= limit:
                break
            if row.manifest_digest in protected or size is None:
                continue
            if not await _evict_row(row):
                continue
            total -= size
            evicted.append(row.manifest_digest)
        await bound.commit()
        return evicted

    if session is not None:
        return await _run(session)
    async with SessionLocal() as owned:
        return await _run(owned)
