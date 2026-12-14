"""Installs as state: one row per manifest digest, one install at a time per digest, services kept open."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.clients import RegistryAccess, RegistryRefused, access_for
from empireo_api.brains.reader.service import InstallRefused, install, install_root, open_service
from empireo_api.db import Brain, BrainInstall, SessionLocal
from empireo_api.db.base import utcnow
from empireo_api.registry_token.keys import SigningKey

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
        if row is None:
            return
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
                ref
                for s in (outcome.authenticity.get("signatures") or [])
                if isinstance(s, dict) and isinstance(ref := s.get("record") or s.get("key"), str)
            ]
        row.last_used_at = utcnow()
        await session.commit()
    _tasks.pop(manifest_digest, None)


async def service_for(row: BrainInstall) -> Any:
    """The open BrainService for a ready install, built once per process."""
    lock = _service_locks.setdefault(row.manifest_digest, asyncio.Lock())
    async with lock:
        service = _services.get(row.manifest_digest)
        if service is None:
            from pathlib import Path

            service = await asyncio.to_thread(open_service, Path(row.path))
            _services[row.manifest_digest] = service
    return service


async def run(service: Any, method: str, *args: Any, **kwargs: Any) -> Any:
    """Every runtime op is synchronous: call it off the loop."""
    return await asyncio.to_thread(getattr(service, method), *args, **kwargs)


def forget(manifest_digest: str) -> None:
    _services.pop(manifest_digest, None)
