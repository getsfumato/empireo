"""SDK readers must not outlive an install the worker has already evicted."""

from __future__ import annotations

import asyncio
import importlib
import os
import time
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
from empireo_api.locks import redis_client, reset_client
from empireo_api.settings import settings
from fastapi import HTTPException
from spikes.structural_reader import CONTENT, REFERENCE, fixture

REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")
REPO = REFERENCE


def _locks():
    return importlib.import_module("empireo_api.locks")


async def _hold_read(row):
    hold = getattr(cache, "hold_reader", None)
    if hold is None:
        return await cache.service_for(row)
    async with hold(row) as reader:
        return reader


async def _drop_idle_protection(client, digest: str) -> None:
    """Let a finished read go idle on both the old open-key and the lease protocol."""
    await client.delete(f"empireo:open:{digest}", f"empireo:lease:{digest}")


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
    getattr(cache, "_opened_exists", {}).clear()
    cache._service_locks.clear()
    getattr(cache, "_holds", {}).clear()
    yield
    cache._services.clear()
    cache._opened_at.clear()
    getattr(cache, "_opened_exists", {}).clear()
    cache._service_locks.clear()
    getattr(cache, "_holds", {}).clear()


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

    first_reader = await _hold_read(row)
    assert first_reader.brain.snapshot().digest
    assert digest in cache._services
    await _drop_idle_protection(redis_db, digest)

    held_services = dict(cache._services)
    held_opened = dict(cache._opened_at)
    held_exists = dict(getattr(cache, "_opened_exists", {}))
    cache._services.clear()
    cache._opened_at.clear()
    if hasattr(cache, "_opened_exists"):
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
        if hasattr(cache, "_opened_exists"):
            cache._opened_exists.update(held_exists)

    assert cache._services.get(digest) is first_reader

    try:
        second = await cache.service_for(row)
    except HTTPException as exc:
        assert exc.status_code == 409
        second = None
    except Exception:
        second = None

    assert second is not first_reader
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

    locks = _locks()
    hold = getattr(locks, "hold_lease", None)
    if hold is None:
        pytest.skip("lease protocol is the protection under test")
    async with hold(digest):
        async with session_factory() as session:
            evicted = await cache.evict_if_needed(session)
            stored = await session.get(BrainInstall, digest)
        assert evicted == []
        assert stored is not None and stored.state == "ready"
        assert path.exists()

    async with session_factory() as session:
        evicted = await cache.evict_if_needed(session)
    assert evicted == [digest]
    assert not path.exists()


async def test_open_readers_and_locks_are_bounded(session_factory, monkeypatch, tmp_path):
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    monkeypatch.setattr(cache, "MAX_OPEN_READERS", 2, raising=False)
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

    async with session_factory() as session:
        session.add_all(rows)
        await session.commit()

    for row in rows:
        await cache.service_for(row)

    if hasattr(cache, "MAX_OPEN_READERS"):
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

    try:
        again = await cache.service_for(row)
    except Exception:
        again = None
    assert again is not first
    assert digest not in cache._services
    assert cache._services.get(digest) is not first


async def test_lease_taken_after_the_scan_still_blocks_eviction(session_factory, tmp_path, monkeypatch, redis_db):
    """A reader that leases after `_protected_digests` must not lose the install."""
    monkeypatch.setattr(settings, "cache_max_bytes", 1)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest = "sha256:" + "aa" * 32
    path = tmp_path / "late-lease"
    path.mkdir()
    (path / "blob").write_bytes(b"x" * 40)
    row = _row(path, digest, "sha256:" + "bb" * 32, size=40)
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    locks = _locks()
    hold = getattr(locks, "hold_lease", None)
    original = cache._protected_digests

    async def scan_then_lease(session):
        protected = await original(session)
        if hold is not None:
            lease = locks.ReaderLease(digest)
            await lease.start()
            scan_then_lease.lease = lease
        else:
            await redis_db.set(f"empireo:open:{digest}", "1", ex=120)
        return protected

    scan_then_lease.lease = None
    monkeypatch.setattr(cache, "_protected_digests", scan_then_lease)
    try:
        async with session_factory() as session:
            evicted = await cache.evict_if_needed(session)
            stored = await session.get(BrainInstall, digest)
        assert digest not in evicted
        assert stored is not None and stored.state == "ready"
        assert path.exists()
    finally:
        if scan_then_lease.lease is not None:
            await scan_then_lease.lease.stop()


async def test_failed_or_expired_release_does_not_drop_another_lease(redis_db, monkeypatch):
    locks = _locks()
    reader_lease = getattr(locks, "ReaderLease", None)
    leased = getattr(locks, "leased_digests", None)
    if reader_lease is None or leased is None:
        pytest.skip("owner-token leases are the protocol under test")

    digest = "sha256:" + "cc" * 32
    failed = reader_lease(digest)
    real_beat = locks.beat_lease

    async def boom(*_args, **_kwargs):
        return None

    monkeypatch.setattr(locks, "beat_lease", boom)
    await failed.start()
    monkeypatch.setattr(locks, "beat_lease", real_beat)

    holder = reader_lease(digest)
    await holder.start()
    try:
        await failed.stop()
        assert digest in await leased()
    finally:
        await holder.stop()

    first = reader_lease(digest)
    await first.start()
    await redis_db.delete(locks.lease_key(digest))
    second = reader_lease(digest)
    await second.start()
    try:
        await first.stop()
        assert digest in await leased()
    finally:
        await second.stop()
        await first.stop()


async def test_cancelling_during_acquire_does_not_leak_the_lease(redis_db, monkeypatch):
    locks = _locks()
    hold = getattr(locks, "hold_lease", None)
    acquire = getattr(locks, "acquire_lease", None)
    leased = getattr(locks, "leased_digests", None)
    if hold is None or acquire is None or leased is None:
        pytest.skip("lease protocol is the protection under test")

    digest = "sha256:" + "dd" * 32
    started = asyncio.Event()
    release = asyncio.Event()
    real_beat = locks.beat_lease

    async def slow_beat(*args, **kwargs):
        result = await real_beat(*args, **kwargs)
        started.set()
        await release.wait()
        return result

    monkeypatch.setattr(locks, "beat_lease", slow_beat)

    async def reader():
        async with hold(digest):
            await asyncio.sleep(30)

    task = asyncio.create_task(reader())
    await started.wait()
    task.cancel()
    release.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert digest not in await leased()
    assert await redis_db.exists(locks.lease_key(digest)) == 0


async def test_refused_opens_do_not_grow_service_locks(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    snapshot = "sha256:" + "11" * 32
    for index in range(80):
        digest = "sha256:" + f"{index:02x}" * 32
        path = tmp_path / f"gone-{index}"
        row = _row(path, digest, snapshot)
        row.state = "evicted"
        async with session_factory() as session:
            session.add(row)
            await session.commit()
        with pytest.raises(HTTPException) as raised:
            await cache.service_for(row)
        assert raised.value.status_code == 409

    assert cache._services == {}
    assert len(cache._service_locks) <= getattr(cache, "MAX_OPEN_READERS", 32) * 2


async def test_deleted_install_row_is_not_installed(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest, snapshot, root = await asyncio.to_thread(_install_brain, tmp_path, monkeypatch)
    row = _row(root, digest, snapshot, size=cache._measure(root))
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    stale = _row(root, digest, snapshot, size=cache._measure(root))
    async with session_factory() as session:
        live = await session.get(BrainInstall, digest)
        assert live is not None
        await session.delete(live)
        await session.commit()

    cache.forget(digest)
    with pytest.raises(HTTPException) as raised:
        await cache.service_for(stale)
    assert raised.value.status_code == 409
    detail = raised.value.detail
    assert isinstance(detail, dict) and detail.get("code") == "not_installed"


async def test_reader_does_not_open_while_a_slow_eviction_holds_the_lock(
    session_factory, tmp_path, monkeypatch, redis_db
):
    monkeypatch.setattr(settings, "cache_max_bytes", 1)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest = "sha256:" + "ee" * 32
    path = tmp_path / "slow-evict"
    path.mkdir()
    (path / "blob").write_bytes(b"x" * 40)
    row = _row(path, digest, "sha256:" + "ff" * 32, size=40)
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    started = asyncio.Event()
    real_discard = cache.discard

    def slow_discard(target: str) -> bool:
        started.set()
        time.sleep(1.5)
        return real_discard(target)

    monkeypatch.setattr(cache, "discard", slow_discard)

    async def evict():
        async with session_factory() as session:
            return await cache.evict_if_needed(session)

    evict_task = asyncio.create_task(evict())
    await started.wait()

    opened = False
    try:
        async with cache.hold_reader(row) as reader:
            opened = True
            reader.brain.snapshot()
    except Exception:
        opened = False
    await evict_task
    assert not opened
    assert not path.exists()


async def test_heartbeat_keeps_the_lease_after_a_transient_redis_error(redis_db, monkeypatch):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "ab" * 32
    lease = locks.ReaderLease(digest)
    real_beat = locks.beat_lease
    calls = {"n": 0}

    async def flaky(manifest_digest, token):
        calls["n"] += 1
        if calls["n"] == 1:
            return None
        return await real_beat(manifest_digest, token)

    monkeypatch.setattr(locks, "beat_lease", flaky)
    await lease.start()
    try:
        await asyncio.sleep(3.2)
        assert digest in await locks.leased_digests()
        assert calls["n"] >= 2
    finally:
        await lease.stop()


async def test_cancelling_while_releasing_the_install_lock_does_not_leak(redis_db, monkeypatch):
    locks = _locks()
    digest = "sha256:" + "cd" * 32
    lease = locks.ReaderLease(digest)
    releasing = asyncio.Event()
    real_release = locks.JobLock.release

    async def slow_release(self):
        releasing.set()
        await asyncio.sleep(0.2)
        await real_release(self)

    monkeypatch.setattr(locks.JobLock, "release", slow_release)

    async def start():
        await lease.start()

    task = asyncio.create_task(start())
    await releasing.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.3)
    assert digest not in await locks.leased_digests()
    assert await redis_db.exists(locks.lock_key("install", digest)) == 0
    await lease.stop()


async def test_waiting_past_ttl_keeps_this_readers_own_lease(redis_db, monkeypatch):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "12" * 32
    reader_a = locks.ReaderLease(digest)
    reader_b = locks.ReaderLease(digest)
    await reader_b.start()
    held = locks.JobLock("install", digest)
    assert await held.acquire()
    started = asyncio.create_task(reader_a.start())
    try:
        await asyncio.sleep(2.5)
        await held.release()
        await started
        token_held = getattr(locks, "lease_token_held", None)
        if token_held is not None:
            assert await token_held(digest, reader_a.token)
        await reader_b.stop()
        if token_held is not None:
            assert await token_held(digest, reader_a.token)
        assert digest in await locks.leased_digests()
    finally:
        if not started.done():
            started.cancel()
            with pytest.raises(asyncio.CancelledError):
                await started
        await reader_a.stop()
        await reader_b.stop()
        await held.release()


async def test_double_cancel_while_releasing_the_install_lock_does_not_leak(redis_db, monkeypatch):
    locks = _locks()
    digest = "sha256:" + "34" * 32
    lease = locks.ReaderLease(digest)
    releasing = asyncio.Event()
    real_release = locks.JobLock.release

    async def slow_release(self):
        releasing.set()
        await asyncio.sleep(0.3)
        await real_release(self)

    monkeypatch.setattr(locks.JobLock, "release", slow_release)
    task = asyncio.create_task(lease.start())
    await releasing.wait()
    task.cancel()
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    await asyncio.sleep(0.4)
    assert digest not in await locks.leased_digests()
    assert await redis_db.exists(locks.lock_key("install", digest)) == 0
    await lease.stop()


async def _evict_unless_leased(session_factory, tmp_path, monkeypatch, digest: str) -> bool:
    monkeypatch.setattr(settings, "cache_max_bytes", 1)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    path = tmp_path / digest.replace(":", "")
    path.mkdir()
    (path / "blob").write_bytes(b"x" * 40)
    row = _row(path, digest, "sha256:" + "ee" * 32, size=40)
    async with session_factory() as session:
        session.add(row)
        await session.commit()
    held_services = dict(cache._services)
    cache._services.clear()
    try:
        async with session_factory() as session:
            evicted = await cache.evict_if_needed(session)
        return digest in evicted or not path.exists()
    finally:
        cache._services.update(held_services)


async def test_stalled_loop_while_waiting_for_the_lock_restores_the_lease(
    session_factory, tmp_path, monkeypatch, redis_db
):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "56" * 32
    held = locks.JobLock("install", digest)
    assert await held.acquire()
    reader = locks.ReaderLease(digest)
    started = asyncio.create_task(reader.start())
    try:
        await asyncio.sleep(0.2)
        time.sleep(3)
        await held.release()
        await started
        await asyncio.sleep(2.5)
        assert await locks.lease_token_held(digest, reader.token)
        assert not await _evict_unless_leased(session_factory, tmp_path, monkeypatch, digest)
    finally:
        if not started.done():
            started.cancel()
            with pytest.raises(asyncio.CancelledError):
                await started
        await reader.stop()
        await held.release()


async def test_redis_down_while_waiting_for_the_lock_restores_the_lease(
    session_factory, tmp_path, monkeypatch, redis_db
):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "78" * 32
    held = locks.JobLock("install", digest)
    assert await held.acquire()
    reader = locks.ReaderLease(digest)
    started = asyncio.create_task(reader.start())
    real_beat = locks.beat_lease
    try:
        await asyncio.sleep(0.2)

        async def down(*_args, **_kwargs):
            return None

        monkeypatch.setattr(locks, "beat_lease", down)
        await asyncio.sleep(2.5)
        monkeypatch.setattr(locks, "beat_lease", real_beat)
        await held.release()
        await started
        await asyncio.sleep(2.5)
        assert await locks.lease_token_held(digest, reader.token)
        assert not await _evict_unless_leased(session_factory, tmp_path, monkeypatch, digest)
    finally:
        monkeypatch.setattr(locks, "beat_lease", real_beat)
        if not started.done():
            started.cancel()
            with pytest.raises(asyncio.CancelledError):
                await started
        await reader.stop()
        await held.release()


async def test_stalled_loop_during_an_active_read_restores_the_lease(
    session_factory, tmp_path, monkeypatch, redis_db
):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "9a" * 32
    reader = locks.ReaderLease(digest)
    await reader.start()
    try:
        time.sleep(3)
        await asyncio.sleep(2.5)
        assert await locks.lease_token_held(digest, reader.token)
        assert not await _evict_unless_leased(session_factory, tmp_path, monkeypatch, digest)
    finally:
        await reader.stop()


async def test_redis_down_during_an_active_read_restores_the_lease(
    session_factory, tmp_path, monkeypatch, redis_db
):
    locks = _locks()
    monkeypatch.setattr(locks, "LEASE_TTL_SECONDS", 2)
    monkeypatch.setattr(locks, "_LEASE_KEY_TTL_SECONDS", 4)
    digest = "sha256:" + "bc" * 32
    reader = locks.ReaderLease(digest)
    await reader.start()
    real_beat = locks.beat_lease
    try:

        async def down(*_args, **_kwargs):
            return None

        monkeypatch.setattr(locks, "beat_lease", down)
        await asyncio.sleep(2.5)
        monkeypatch.setattr(locks, "beat_lease", real_beat)
        await asyncio.sleep(2.5)
        assert await locks.lease_token_held(digest, reader.token)
        assert not await _evict_unless_leased(session_factory, tmp_path, monkeypatch, digest)
    finally:
        monkeypatch.setattr(locks, "beat_lease", real_beat)
        await reader.stop()


async def test_concurrent_refused_opens_share_one_service_lock(session_factory, tmp_path, monkeypatch):
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    digest = "sha256:" + "99" * 32
    path = tmp_path / "missing"
    row = _row(path, digest, "sha256:" + "11" * 32)
    row.state = "evicted"
    async with session_factory() as session:
        session.add(row)
        await session.commit()

    entered = 0
    original = cache._live_install

    async def slow_live(install):
        nonlocal entered
        entered += 1
        await asyncio.sleep(0.1)
        return await original(install)

    monkeypatch.setattr(cache, "_live_install", slow_live)

    async def refuse():
        with pytest.raises(HTTPException):
            await cache.service_for(row)

    await asyncio.gather(refuse(), refuse())
    assert entered == 2
    entry = cache._service_locks.get(digest)
    assert entry is None or getattr(entry, "refs", 0) == 0
