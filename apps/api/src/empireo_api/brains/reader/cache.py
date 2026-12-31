"""Installs as state: one row per manifest digest, one install at a time per digest, services kept open."""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.reader.media import drop_media
from empireo_api.brains.reader.sdk import Reader
from empireo_api.brains.reader.service import REPLACING_PREFIX, STAGING_PREFIX, install_root, open_service
from empireo_api.db import Brain, BrainHead, BrainInstall, SessionLocal
from empireo_api.db.base import utcnow
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from empireo_api.storage import media_storage

log = logging.getLogger("empireo.reader")

_services: dict[str, Any] = {}
# where each was opened: another process may delete an install, and the same content come back at another path
_opened_at: dict[str, str] = {}
_service_locks: dict[str, asyncio.Lock] = {}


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
    return Reader(service.brain, trusted=False, audits=service.audits)


async def service_for(row: BrainInstall) -> Any:
    """The open SDK reader for a ready install, built once per process."""
    lock = _service_locks.setdefault(row.manifest_digest, asyncio.Lock())
    async with lock:
        service = _services.get(row.manifest_digest)
        if service is None or _opened_at.get(row.manifest_digest) != row.path:
            service = await asyncio.to_thread(open_service, Path(row.path))
        if str(service.brain.snapshot().digest) != row.snapshot_digest:
            raise HTTPException(409, {"code": "snapshot_changed"})
        _services[row.manifest_digest], _opened_at[row.manifest_digest] = service, row.path
    from empireo_api.locks import note_open

    await note_open(row.manifest_digest)
    return service


async def run(service: Any, method: str, *args: Any, **kwargs: Any) -> Any:
    """Every SDK read is synchronous: call it off the loop."""
    return await asyncio.to_thread(getattr(service, method), *args, **kwargs)


def forget(manifest_digest: str) -> None:
    _services.pop(manifest_digest, None)
    _opened_at.pop(manifest_digest, None)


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
    """Open installs in this process, installs another process marked open, and hosted heads.

    External heads are not protected. The worker does not share `_services` with the API; the Redis
    open-key is how a read in the API stays off the eviction list.
    """
    from empireo_api.locks import locked_idents, open_digests

    protected = set(_services) | await open_digests() | await locked_idents("install")
    installing = await session.execute(select(BrainInstall.manifest_digest).where(BrainInstall.state == "installing"))
    protected.update(installing.scalars())
    rows = await session.execute(
        select(BrainHead.manifest_digest).join(Brain, Brain.id == BrainHead.brain_id).where(Brain.provider == "hosted")
    )
    protected.update(rows.scalars())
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
            if not child.name.startswith("tmp"):
                continue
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
    return removed


async def evict_if_needed(session: AsyncSession | None = None) -> list[str]:
    """Drop the oldest unused installs until the cache is within `settings.cache_max_bytes`.

    The worker calls this after an install and when it starts. A missing directory is skipped, not an error.
    """

    async def _run(bound: AsyncSession) -> list[str]:
        protected = await _protected_digests(bound)
        rows = list(
            (
                await bound.execute(
                    select(BrainInstall).order_by(BrainInstall.last_used_at.asc(), BrainInstall.manifest_digest.asc())
                )
            ).scalars()
        )
        sized = [(row, _known_bytes(row)) for row in rows if row.state != "evicted"]
        total = sum(size for _, size in sized if size is not None)
        limit = settings.cache_max_bytes
        evicted: list[str] = []
        for row, size in sized:
            if total <= limit:
                break
            if row.manifest_digest in protected or size is None:
                continue
            if not await asyncio.to_thread(discard, row.path):
                continue
            row.state = "evicted"
            forget(row.manifest_digest)
            total -= size
            evicted.append(row.manifest_digest)
        await bound.commit()
        return evicted

    if session is not None:
        return await _run(session)
    async with SessionLocal() as owned:
        return await _run(owned)
