"""Install store: cancelled jobs, same-digest races, leftover staging."""

from __future__ import annotations

import asyncio
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from empireo_api import jobs
from empireo_api.brains.clients import RegistryAccess
from empireo_api.brains.reader import cache, service
from empireo_api.brains.reader.service import InstallOutcome, install, install_root
from empireo_api.db import Brain, BrainInstall, Project, User
from empireo_api.locks import JobLock, lock_held, redis_client, reset_client
from empireo_api.settings import settings

REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")
DIGEST = "sha256:" + "ab" * 32
REPO = "localhost/install-store/brain"


def _digest(byte: str) -> str:
    return "sha256:" + byte * 32


def _outcome() -> InstallOutcome:
    return InstallOutcome(
        manifest_digest=DIGEST,
        snapshot_digest=DIGEST,
        fetch_bytes=1,
        disk_bytes=1,
        block_count=0,
        integrity=True,
        roots={},
        authenticity={},
        attribution=None,
    )


class _FakeClient:
    pull_blob = None

    async def resolve(self, repository, tag):
        return SimpleNamespace(digest=DIGEST, config=SimpleNamespace(size=1), layers=[])


def _access() -> RegistryAccess:
    return RegistryAccess(_FakeClient(), REPO, REPO, "localhost", True, True)


def _plant_layout(root: Path, marker: str) -> None:
    brain = root / "brain"
    brain.mkdir(parents=True)
    (brain / "index.json").write_text('{"manifests":[]}', encoding="utf-8")
    (root / "marker").write_text(marker, encoding="utf-8")


@pytest.fixture
async def jobs_db(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    jobs._pool = None
    reset_client()
    client = await redis_client()
    await client.flushdb()
    yield client
    await client.flushdb()
    reset_client()


async def _install_row(session, digest: str, state: str = "installing") -> None:
    user = User(clerk_user_id="install-store", handle="installstore")
    session.add(user)
    await session.flush()
    project = Project(owner_user_id=user.id, slug="p", name="P")
    session.add(project)
    await session.flush()
    session.add(Brain(project_id=project.id, slug="b", repository=REPO))
    session.add(
        BrainInstall(
            manifest_digest=digest,
            repository=REPO,
            tag="latest",
            path=str(install_root(REPO, digest)),
            state=state,
        )
    )


async def _startup_without_recovery(monkeypatch) -> None:
    async def recover():
        return []

    async def evict(session=None):
        return []

    monkeypatch.setattr(jobs, "recover_stranded", recover)
    monkeypatch.setattr(jobs, "evict_if_needed", evict)
    await jobs.startup({})


async def test_interrupted_install_leaves_staging_until_startup_sweeps(tmp_path, monkeypatch):
    """A killed pull leaves a staging directory. Worker startup must remove it when no row owns it."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    root = install_root(REPO, DIGEST)
    root.parent.mkdir(parents=True)
    leftover = root.parent / "tmpabandoned"
    leftover.mkdir()
    (leftover / "partial").write_text("partial", encoding="utf-8")
    await _startup_without_recovery(monkeypatch)
    assert not leftover.exists()


async def test_startup_sweep_leaves_an_in_progress_install_alone(jobs_db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    root = install_root(REPO, DIGEST)
    root.parent.mkdir(parents=True)
    live = root.parent / f"staging-{root.name}-live"
    live.mkdir()
    (live / "partial").write_text("partial", encoding="utf-8")
    held = JobLock("install", DIGEST)
    assert await held.acquire()
    try:
        await _startup_without_recovery(monkeypatch)
        assert live.exists()
    finally:
        await held.release()


def test_two_installs_of_the_same_digest_keep_a_layout_visible(tmp_path, monkeypatch):
    """Concurrent installs of one digest must not rmtree the live root out from under a reader."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    root = install_root(REPO, DIGEST)
    _plant_layout(root, "original")
    barrier = threading.Barrier(2)
    missing: list[str] = []
    stop = threading.Event()

    def watch() -> None:
        while not stop.is_set():
            if not (root / "brain" / "index.json").is_file():
                missing.append("gone")
                return
            time.sleep(0.001)

    def fake_pull(layout, *args, **kwargs):
        _plant_layout(layout, threading.current_thread().name)
        barrier.wait()
        time.sleep(0.05)
        return _outcome()

    monkeypatch.setattr(service, "_pull", fake_pull)
    watcher = threading.Thread(target=watch)
    watcher.start()
    errors: list[BaseException] = []

    def run() -> None:
        try:
            install(_access(), "latest", DIGEST)
        except BaseException as exc:  # noqa: BLE001 - recorded for the assertion
            errors.append(exc)

    threads = [threading.Thread(target=run, name=name) for name in ("a", "b")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    stop.set()
    watcher.join()
    assert missing == []
    assert errors == []
    assert (root / "brain" / "index.json").is_file()


async def test_cancelled_install_holds_the_lock_until_the_thread_finishes(jobs_db, session_factory, monkeypatch):
    digest = _digest("c1")
    async with session_factory() as session:
        await _install_row(session, digest)
        await session.commit()

    monkeypatch.setattr(jobs, "signing_key", lambda: object())

    async def allow(_session, brain, _key):
        return brain

    started = threading.Event()
    finished = threading.Event()
    calls: list[str] = []

    def slow_install(_access, _tag, _digest):
        calls.append("install")
        started.set()
        time.sleep(0.5)
        finished.set()
        return _outcome()

    monkeypatch.setattr(jobs, "access_for", allow)
    monkeypatch.setattr(jobs, "install", slow_install)

    task = asyncio.create_task(jobs.run_install(digest))
    while not started.is_set():
        await asyncio.sleep(0.01)
    task.cancel()
    await asyncio.sleep(0.05)

    still_running = not finished.is_set()
    held = await lock_held("install", digest)
    second = JobLock("install", digest)
    acquired = await second.acquire()
    if acquired:
        await second.release()

    with pytest.raises(asyncio.CancelledError):
        await task
    while not finished.is_set():
        await asyncio.sleep(0.01)

    assert still_running
    assert held
    assert not acquired
    assert calls == ["install"]
