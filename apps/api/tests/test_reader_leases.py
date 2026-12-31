"""SDK readers must not outlive an install the worker has already evicted."""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from boltzmann.blocks.provenance import Actor, ActorKind
from boltzmann.brain import Brain
from boltzmann.distribution.local import LocalLayoutRegistry
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.reader import cache
from empireo_api.brains.reader.service import install, install_root
from empireo_api.db import BrainInstall
from empireo_api.locks import acquire_lease, leased_digests, redis_client, release_lease, reset_client
from empireo_api.settings import settings
from fastapi import HTTPException
from spikes.structural_reader import CONTENT, REFERENCE, fixture

REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")
REPO = REFERENCE


@pytest.fixture
async def redis_db(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    reset_client()
    client = await redis_client()
    await client.flushdb()
    yield client
    await client.flushdb()
    reset_client()


@pytest.fixture(autouse=True)
def _clear_reader_cache():
    cache._services.clear()
    cache._opened_at.clear()
    cache._opened_exists.clear()
    cache._service_locks.clear()
    cache._holds.clear()
    yield
    cache._services.clear()
    cache._opened_at.clear()
    cache._opened_exists.clear()
    cache._service_locks.clear()
    cache._holds.clear()


def _install_brain(tmp_path: Path, monkeypatch) -> tuple[str, str, Path]:
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    registry = LocalLayoutRegistry(tmp_path / "registry")
    actor = Actor(id="author@example.org", kind=ActorKind.HUMAN)
    source = Brain.open(tmp_path / "source", actor=actor)
    source.ingest(CONTENT, RegistrationRequest(media_type="text/plain", actor=actor), fixture)
    asyncio.run(source.push(registry, REFERENCE, "latest"))
    digest = str(asyncio.run(registry.resolve(REFERENCE, "latest")).digest)
    access = RegistryAccess(registry, REFERENCE, REFERENCE, "registry.example", False, True)
    outcome = install(access, "latest", digest)
    root = install_root(REFERENCE, digest)
    return digest, outcome.snapshot_digest, root


def _row(path: Path, digest: str, snapshot: str, *, size: int | None = 1) -> BrainInstall:
    return BrainInstall(
        manifest_digest=digest,
        repository=REPO,
        tag="latest",
        path=str(path),
        state="ready",
        snapshot_digest=snapshot,
        disk_bytes=size,
        last_used_at=datetime(2020, 1, 1, tzinfo=UTC),
    )


async def test_idle_reader_is_not_reused_after_worker_eviction(session_factory, tmp_path, monkeypatch, redis_db):
    """Read once, let the lease go idle, let the worker evict, then read again.

    The API process still holds `_services`. The worker does not. After eviction the next
    `service_for` must not hand back the reader whose install directory is gone.
    """
    digest, snapshot, root = await asyncio.to_thread(_install_brain, tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "cache_max_bytes", 1)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    row = _row(root, digest, snapshot, size=cache._measure(root))
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    async with cache.hold_reader(row) as first:
        assert first.brain.snapshot().digest
        assert digest in cache._services
        first_reader = first

    assert digest not in await leased_digests()

    # The worker does not share the API's `_services`. Evict as that other process, then
    # put the API cache back so the next read still finds the reader it opened.
    held_services = dict(cache._services)
    held_opened = dict(cache._opened_at)
    held_exists = dict(cache._opened_exists)
    cache._services.clear()
    cache._opened_at.clear()
    cache._opened_exists.clear()
    try:
        async with session_factory() as session:
            evicted = await cache.evict_if_needed(session)
            stored = await session.get(BrainInstall, digest)
        assert digest in evicted
        assert stored is not None and stored.state == "evicted"
        assert not root.exists()
    finally:
        cache._services.update(held_services)
        cache._opened_at.update(held_opened)
        cache._opened_exists.update(held_exists)

    assert cache._services.get(digest) is first_reader

    with pytest.raises(HTTPException) as raised:
        await cache.service_for(row)
    assert raised.value.status_code == 409
    assert cache._services.get(digest) is not first_reader
    assert digest not in cache._services


async def test_active_lease_keeps_the_worker_from_evicting(session_factory, tmp_path, monkeypatch, redis_db):
    monkeypatch.setattr(settings, "cache_max_bytes", 1)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest = "sha256:" + "ab" * 32
    path = tmp_path / "leased"
    path.mkdir()
    (path / "blob").write_bytes(b"x" * 40)
    row = _row(path, digest, "sha256:" + "cd" * 32, size=40)
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    await acquire_lease(digest)
    try:
        async with session_factory() as session:
            evicted = await cache.evict_if_needed(session)
            stored = await session.get(BrainInstall, digest)
        assert evicted == []
        assert stored is not None and stored.state == "ready"
        assert path.exists()
    finally:
        await release_lease(digest)

    async with session_factory() as session:
        evicted = await cache.evict_if_needed(session)
    assert evicted == [digest]
    assert not path.exists()


async def test_open_readers_and_locks_are_bounded(monkeypatch, tmp_path):
    monkeypatch.setattr(cache, "MAX_OPEN_READERS", 2)
    opened: list[str] = []

    def open_service(root):
        opened.append(str(root))
        snapshot = "sha256:" + "11" * 32
        return SimpleNamespace(brain=SimpleNamespace(snapshot=lambda: SimpleNamespace(digest=snapshot)))

    monkeypatch.setattr(cache, "open_service", open_service)
    snapshot = "sha256:" + "11" * 32
    rows = []
    for index in range(3):
        path = tmp_path / f"r{index}"
        path.mkdir()
        digest = "sha256:" + f"{index + 1:02x}" * 32
        rows.append(_row(path, digest, snapshot))

    for row in rows:
        await cache.service_for(row)

    assert len(cache._services) == 2
    assert rows[0].manifest_digest not in cache._services
    assert rows[1].manifest_digest in cache._services
    assert rows[2].manifest_digest in cache._services
    assert len(cache._service_locks) <= cache.MAX_OPEN_READERS * 2
    assert opened == [rows[0].path, rows[1].path, rows[2].path]


async def test_missing_path_drops_the_cached_reader(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest, snapshot, root = await asyncio.to_thread(_install_brain, tmp_path, monkeypatch)
    row = _row(root, digest, snapshot, size=cache._measure(root))
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    first = await cache.service_for(row)
    assert digest in cache._services
    for child in sorted(root.rglob("*"), reverse=True):
        if child.is_file() or child.is_symlink():
            child.unlink()
        elif child.is_dir():
            child.rmdir()
    root.rmdir()

    with pytest.raises(HTTPException) as raised:
        await cache.service_for(row)
    assert raised.value.status_code == 409
    assert digest not in cache._services
    assert cache._services.get(digest) is not first
