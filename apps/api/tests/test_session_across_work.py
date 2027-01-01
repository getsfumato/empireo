"""Slow registry and SDK work must not keep a pooled connection, and HTTP must not wait on the index lock."""

from __future__ import annotations

import asyncio
import os
import threading
from collections.abc import AsyncIterator
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from empireo_api import jobs
from empireo_api.brains import indexer
from empireo_api.brains.indexer import apply_index
from empireo_api.db import Brain, BrainHead, Proposal, get_session
from empireo_api.locks import JobLock, lock_held, reset_client
from empireo_api.proposals import planner
from empireo_api.proposals import router as proposals_router
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.conftest import TEST_URL
from tests.test_index import HEAD, result
from tests.test_projects import onboard

OFFERED = "sha256:" + "08" * 32
REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")


def _gated(call, entered: threading.Event, leave: threading.Event):
    def slow(*args, **kwargs):
        entered.set()
        assert leave.wait(10), "gate timed out"
        return call(*args, **kwargs)

    return slow


async def _wait_entered(entered: threading.Event, task: asyncio.Task) -> None:
    while not entered.is_set() and not task.done():
        await asyncio.sleep(0.01)
    assert entered.is_set(), "the work ended before it reached the slow call"


@pytest.fixture
async def redis_ready(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    reset_client()
    from empireo_api.locks import redis_client

    client = await redis_client()
    await client.flushdb()
    yield client
    await client.flushdb()
    reset_client()


@pytest.fixture
async def hosted_brain(client, auth, session_factory):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    created = await client.post(
        "/api/projects/alice/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=alice
    )
    assert created.status_code == 201, created.text
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        await apply_index(session, brain, result())
    return alice


@pytest.fixture
async def planning_proposal(client, auth, session_factory, monkeypatch, hosted_brain):
    bob = await onboard(client, auth, "bob")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=bob)
    await client.post(
        "/api/projects/bob/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=bob
    )
    async with session_factory() as session:
        source = (await session.execute(select(Brain).where(Brain.slug == "simulacion"))).scalars().all()
        for brain in source:
            if brain.repository.endswith("bob/facultad-simulacion"):
                await apply_index(session, brain, result())
    monkeypatch.setattr(proposals_router, "schedule_plan", AsyncMock())
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    opened = await client.post(
        "/api/b/alice/facultad/simulacion/proposals",
        json={"title": "proposal", "source_repository": src},
        headers=bob,
    )
    assert opened.status_code == 201, opened.text
    return bob


async def _narrow_session() -> tuple:
    narrow = create_async_engine(TEST_URL, pool_size=1, max_overflow=0, pool_timeout=2)
    sessions = async_sessionmaker(narrow, expire_on_commit=False)
    return narrow, sessions


async def test_plan_proposal_holds_no_connection_during_install(planning_proposal, session_factory, monkeypatch):
    """A pool of one: while planning waits on the install, another session still gets the connection."""
    narrow, sessions = await _narrow_session()
    entered, leave = threading.Event(), threading.Event()
    async with session_factory() as lookup:
        manifest = await lookup.scalar(select(BrainHead.manifest_digest))
    monkeypatch.setattr(
        planner,
        "ensure_install",
        AsyncMock(
            return_value=SimpleNamespace(state="installing", path="/unused", error=None, manifest_digest=manifest)
        ),
    )

    async def slow_install(_digest):
        entered.set()
        assert await asyncio.to_thread(leave.wait, 10), "install gate timed out"
        return False

    monkeypatch.setattr("empireo_api.jobs.run_install", slow_install)
    monkeypatch.setattr("empireo_api.jobs.queue_plan", AsyncMock())
    async with session_factory() as lookup:
        proposal_id = (await lookup.scalar(select(Proposal))).id
    async with sessions() as session:
        proposal = await session.get(Proposal, proposal_id)
        planning = asyncio.create_task(planner.plan_proposal(session, proposal, SigningKey.generate("test")))
        try:
            await _wait_entered(entered, planning)
            assert narrow.pool.checkedout() == 0
            async with sessions() as other:
                assert await other.scalar(select(Proposal.id)) == proposal_id
            assert not planning.done(), "the install completed before the second session"
        finally:
            leave.set()
            await planning
            await narrow.dispose()


async def test_plan_proposal_holds_no_connection_during_plan_blocking(planning_proposal, session_factory, monkeypatch):
    """A pool of one: while `_plan_blocking` runs, another session still gets the connection."""
    narrow, sessions = await _narrow_session()
    entered, leave = threading.Event(), threading.Event()
    monkeypatch.setattr(
        planner, "ensure_install", AsyncMock(return_value=SimpleNamespace(state="ready", path="/unused", error=None))
    )

    def slow_plan(*_args, **_kwargs):
        entered.set()
        assert leave.wait(10), "plan gate timed out"
        return {
            "theirs": OFFERED,
            "contained": False,
            "plan": {"modules": {}},
            "auth": {"state": "unsigned"},
            "summary": {"is_blocked": False, "ancestor": HEAD},
        }

    monkeypatch.setattr(planner, "_isolated_plan", slow_plan)
    async with session_factory() as lookup:
        proposal_id = (await lookup.scalar(select(Proposal))).id
    async with sessions() as session:
        proposal = await session.get(Proposal, proposal_id)
        planning = asyncio.create_task(planner.plan_proposal(session, proposal, SigningKey.generate("test")))
        try:
            await _wait_entered(entered, planning)
            assert narrow.pool.checkedout() == 0
            async with sessions() as other:
                assert await other.scalar(select(Proposal.id)) == proposal_id
            assert not planning.done(), "planning completed before the second session"
        finally:
            leave.set()
            finished = await planning
            assert finished.state == "planned"
            await narrow.dispose()


async def test_sync_holds_no_connection_during_fetch_index(app, client, hosted_brain, monkeypatch, redis_ready):
    """A pool of one connection: while `/sync` waits on the registry, another request still gets it."""
    alice = hosted_brain
    narrow, sessions = await _narrow_session()

    async def the_only_connection() -> AsyncIterator:
        async with sessions() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, the_only_connection)
    entered, leave = threading.Event(), threading.Event()
    monkeypatch.setattr(indexer, "fetch_index", _gated(lambda access, tags: result(), entered, leave))
    base = "/api/b/alice/facultad/simulacion"
    syncing = asyncio.create_task(client.post(base + "/sync", headers=alice))
    try:
        await _wait_entered(entered, syncing)
        assert narrow.pool.checkedout() == 0
        assert (await client.get(base, headers=alice)).status_code == 200
        assert not syncing.done(), "the registry fetch completed before the second request"
    finally:
        leave.set()
        assert (await syncing).status_code == 200
        await narrow.dispose()


async def test_external_link_holds_no_connection_during_fetch_index(app, client, auth, monkeypatch, redis_ready):
    """Guard only: linking already committed before `fetch_index`, so this also passed on the base commit."""
    from cryptography.fernet import Fernet

    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "docker.io", "username": "alex", "token": "dckr_pat_secret"},
            headers=alice,
        )
    ).json()
    narrow, sessions = await _narrow_session()

    async def the_only_connection() -> AsyncIterator:
        async with sessions() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, the_only_connection)
    entered, leave = threading.Event(), threading.Event()
    monkeypatch.setattr(indexer, "fetch_index", _gated(lambda access, tags: result(), entered, leave))
    linking = asyncio.create_task(
        client.post(
            "/api/projects/alice/facultad/brains/link",
            json={"repository": "docker.io/alexfiorenza/facultad-simulacion", "credential_id": cred["id"]},
            headers=alice,
        )
    )
    try:
        await _wait_entered(entered, linking)
        assert narrow.pool.checkedout() == 0
        listed = await client.get("/api/projects", headers=alice)
        assert listed.status_code == 200
        assert not linking.done(), "the registry fetch completed before the second request"
    finally:
        leave.set()
        linked = await linking
        assert linked.status_code == 201, linked.text
        await narrow.dispose()


async def test_index_brain_after_the_session_was_closed(hosted_brain, session_factory, monkeypatch, redis_ready, app):
    """Signing closes the session before indexing; that detached brain must still be writable."""
    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: result())
    key = app.state.token_signing_key
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        await session.close()
        indexed = await indexer.index_brain(session, brain, key, ["latest"])
    assert indexed.heads["latest"].snapshot_digest == HEAD


async def test_sync_returns_404_when_the_brain_is_deleted_during_fetch(
    client, hosted_brain, session_factory, monkeypatch, redis_ready
):
    alice = hosted_brain
    entered, leave = threading.Event(), threading.Event()
    monkeypatch.setattr(indexer, "fetch_index", _gated(lambda access, tags: result(), entered, leave))
    syncing = asyncio.create_task(client.post("/api/b/alice/facultad/simulacion/sync", headers=alice))
    try:
        await _wait_entered(entered, syncing)
        async with session_factory() as session:
            brain = (await session.execute(select(Brain))).scalar_one()
            await session.delete(brain)
            await session.commit()
    finally:
        leave.set()
    response = await syncing
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "not_found"


async def test_external_sync_holds_no_connection_during_guard_host(app, client, auth, monkeypatch, redis_ready):
    """A pool of one: the SSRF DNS check for an external `/sync` must not keep the connection."""
    from cryptography.fernet import Fernet

    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    monkeypatch.setattr(indexer, "fetch_index", lambda access, tags: result())
    linked = await client.post(
        "/api/projects/alice/facultad/brains/link",
        json={"repository": "docker.io/alexfiorenza/facultad-simulacion"},
        headers=alice,
    )
    assert linked.status_code == 201, linked.text
    narrow, sessions = await _narrow_session()

    async def the_only_connection() -> AsyncIterator:
        async with sessions() as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_session, the_only_connection)
    entered, leave = threading.Event(), threading.Event()
    from empireo_api.registries import service as registry_service

    original = registry_service.guard_host

    async def gated(host):
        entered.set()
        assert await asyncio.to_thread(leave.wait, 10), "DNS gate timed out"
        return await original(host)

    monkeypatch.setattr(registry_service, "guard_host", gated)
    monkeypatch.setattr(indexer, "guard_host", gated, raising=False)
    syncing = asyncio.create_task(client.post("/api/b/alice/facultad/facultad-simulacion/sync", headers=alice))
    try:
        await _wait_entered(entered, syncing)
        assert narrow.pool.checkedout() == 0
        listed = await client.get("/api/projects", headers=alice)
        assert listed.status_code == 200
        assert not syncing.done(), "the DNS check completed before the second request"
    finally:
        leave.set()
        synced = await syncing
        assert synced.status_code == 200, synced.text
        await narrow.dispose()


async def test_sync_does_not_wait_for_the_index_lock(client, hosted_brain, redis_ready, session_factory):
    alice = hosted_brain
    async with session_factory() as session:
        repository = (await session.execute(select(Brain.repository))).scalar_one()
    holder = JobLock("index", repository)
    assert await holder.acquire()
    try:
        response = await asyncio.wait_for(
            client.post("/api/b/alice/facultad/simulacion/sync", headers=alice), timeout=2
        )
    finally:
        await holder.release()
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "index_busy"
    assert response.headers["retry-after"] == "5"


async def test_external_link_does_not_wait_for_the_index_lock(client, auth, redis_ready):
    alice = await onboard(client, auth, "alice")
    await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)
    repository = "docker.io/alexfiorenza/facultad-simulacion"
    holder = JobLock("index", repository)
    assert await holder.acquire()
    try:
        response = await asyncio.wait_for(
            client.post(
                "/api/projects/alice/facultad/brains/link",
                json={"repository": repository},
                headers=alice,
            ),
            timeout=2,
        )
    finally:
        await holder.release()
    assert response.status_code == 201
    assert response.json()["index_errors"]["index"] == "index_busy"


async def test_a_slow_read_is_left_to_the_worker(client, auth, hosted_brain, redis_ready, session_factory, monkeypatch):
    """The proxy in front drops a request that says nothing for two minutes, so neither route may wait that long."""
    alice = hosted_brain
    queued: list[str] = []

    async def forever(*_args, **_kwargs):
        await asyncio.sleep(60)

    async def queue(brain_id: str) -> None:
        queued.append(brain_id)

    monkeypatch.setattr(settings, "index_request_seconds", 0.05)
    monkeypatch.setattr(indexer, "_index_held", forever)
    monkeypatch.setattr(jobs, "queue_reindex", queue)
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
    synced = await asyncio.wait_for(client.post("/api/b/alice/facultad/simulacion/sync", headers=alice), timeout=5)
    assert (synced.status_code, synced.json()["detail"]["code"]) == (409, "index_busy")
    assert queued == [str(brain.id)]
    assert not await lock_held("index", brain.repository)

    linked = await asyncio.wait_for(
        client.post(
            "/api/projects/alice/facultad/brains/link",
            json={"repository": "docker.io/alexfiorenza/otro"},
            headers=alice,
        ),
        timeout=5,
    )
    assert linked.status_code == 201 and linked.json()["index_errors"] == {"index": "index_busy"}
    assert len(set(queued)) == 2


async def test_the_worker_reads_what_a_person_asked_for(hosted_brain, redis_ready, session_factory, monkeypatch):
    """It has no registry event behind it, which is all `job_index` answers to."""
    read: list[str] = []

    async def index(_session, brain, _key, tags=None, **_kwargs):
        read.append(brain.repository)

    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "index_brain", index)
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
    await jobs.job_reindex({}, str(brain.id))
    assert read == [brain.repository]
    await jobs.job_reindex({}, "00000000-0000-4000-8000-000000000000")  # deleted meanwhile
