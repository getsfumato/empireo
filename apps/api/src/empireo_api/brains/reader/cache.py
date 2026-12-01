"""Installs as state: one row per manifest digest, one install at a time per digest, services kept open."""

from __future__ import annotations

import asyncio
import logging
import shutil
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, RegistryRefused, access_for
from empireo_api.brains.reader.service import InstallRefused, install, install_root, open_service
from empireo_api.db import Brain, BrainHead, BrainInstall, SessionLocal
from empireo_api.db.base import utcnow
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings

log = logging.getLogger("empireo.reader")

_tasks: dict[str, asyncio.Task] = {}
_services: dict[str, Any] = {}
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
        row = BrainInstall(
            manifest_digest=manifest_digest,
            repository=repository,
            tag=tag,
            path=str(install_root(repository, manifest_digest)),
            state="planned",
        )
        session.add(row)
        await session.commit()
        await session.refresh(row)
    if row.state == "ready":
        row.last_used_at = utcnow()
        await session.commit()
        return row
    if row.state in ("planned", "failed", "evicted") or (row.state == "installing" and manifest_digest not in _tasks):
        row.state = "installing"
        row.error = None
        await session.commit()
        task = _tasks.get(manifest_digest)
        if task is None or task.done():
            try:
                access = await access_for(session, brain, key)
            except RegistryRefused as exc:
                row.state = "failed"
                row.error = {"code": exc.code, "message": str(exc)}
                await session.commit()
                return row
            _tasks[manifest_digest] = asyncio.create_task(_run(access, tag, manifest_digest))
    return row


async def _run(access: RegistryAccess, tag: str, manifest_digest: str) -> None:
    repository = access.display
    try:
        outcome = await asyncio.to_thread(install, access, tag, manifest_digest)
    except InstallRefused as exc:
        await _finish(manifest_digest, error={"code": exc.code, "message": str(exc)})
        return
    except Exception as exc:  # noqa: BLE001 - recorded on the row, never lost
        log.exception("install of %s failed", repository)
        await _finish(
            manifest_digest, error={"code": "install_failed", "kind": type(exc).__name__, "message": str(exc)[:1000]}
        )
        return
    await _finish(manifest_digest, outcome=outcome)


async def _finish(manifest_digest: str, outcome: Any = None, error: dict[str, Any] | None = None) -> None:
    async with SessionLocal() as session:
        row = await session.get(BrainInstall, manifest_digest)
        if row is not None:
            if error is not None:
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
                row.signature_refs = [
                    s.get("record") or s.get("key")
                    for s in (outcome.authenticity.get("signatures") or [])
                    if isinstance(s, dict)
                ]
            row.last_used_at = utcnow()
            await session.commit()
    _tasks.pop(manifest_digest, None)
    # In this process until the arq worker (#8) owns install, index, and this sweep.
    await evict_if_needed()


async def service_for(row: BrainInstall) -> Any:
    """The open BrainService for a ready install, built once per process."""
    lock = _service_locks.setdefault(row.manifest_digest, asyncio.Lock())
    async with lock:
        service = _services.get(row.manifest_digest)
        if service is None:
            service = await asyncio.to_thread(open_service, Path(row.path))
            _services[row.manifest_digest] = service
    return service


async def run(service: Any, method: str, *args: Any, **kwargs: Any) -> Any:
    """Every runtime op is synchronous: call it off the loop."""
    return await asyncio.to_thread(getattr(service, method), *args, **kwargs)


def forget(manifest_digest: str) -> None:
    _services.pop(manifest_digest, None)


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


async def _protected_digests(session: AsyncSession) -> set[str]:
    """Open installs, and every head of a hosted brain. External heads are not protected."""
    protected = set(_services) | set(_tasks)
    rows = await session.execute(
        select(BrainHead.manifest_digest).join(Brain, Brain.id == BrainHead.brain_id).where(Brain.provider == "hosted")
    )
    protected.update(rows.scalars())
    return protected


async def evict_if_needed(session: AsyncSession | None = None) -> list[str]:
    """Drop the oldest unused installs until the cache is within `settings.cache_max_bytes`.

    In this process until the arq worker (#8) owns the sweep. A missing directory is skipped, not an error.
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
            if not _remove_tree(row.path):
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
