"""Worker locks and recovery. Redis is real; nobody has to kill a process."""

from __future__ import annotations

import pytest
import redis as redis_sync
from empireo_api import jobs
from empireo_api.brains.reader import cache
from empireo_api.db import Brain, BrainInstall, Project, Proposal, User
from empireo_api.locks import JobLock, lock_key, redis_client, reset_client
from empireo_api.settings import DEV_HOOK_SECRET, settings
from sqlalchemy import select

REDIS_URL = "redis://localhost:6379/15"


def _digest(byte: str) -> str:
    return "sha256:" + byte * 32


@pytest.fixture
async def jobs_db(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(cache, "SessionLocal", session_factory)
    reset_client()
    client = await redis_client()
    await client.flushdb()
    yield client
    await client.flushdb()
    reset_client()


async def _install(session, digest: str, state: str) -> None:
    session.add(
        BrainInstall(
            manifest_digest=digest,
            repository="localhost/jobs/brain",
            tag="latest",
            path=f"/tmp/empireo-jobs/{digest[-4:]}",
            state=state,
        )
    )


async def test_recovery_reenqueues_rows_with_no_live_job(jobs_db, session_factory, monkeypatch):
    installing, planned, held = _digest("11"), _digest("22"), _digest("33")
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-user", handle="jobsuser")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        brain = Brain(project_id=project.id, slug="b", repository="localhost/jobs/brain")
        session.add(brain)
        await session.flush()
        await _install(session, installing, "installing")
        await _install(session, planned, "planned")
        await _install(session, held, "installing")
        proposal = Proposal(
            number=1,
            target_brain_id=brain.id,
            title="stranded",
            source_repository="localhost/jobs/source",
            state="planning",
        )
        session.add(proposal)
        await session.commit()
        proposal_id = str(proposal.id)

    held_lock = JobLock("install", held)
    assert await held_lock.acquire()
    installs: list[str] = []
    plans: list[str] = []

    async def queue_install(digest: str) -> None:
        installs.append(digest)

    async def queue_plan(proposal_id_: str) -> None:
        plans.append(proposal_id_)

    monkeypatch.setattr(jobs, "queue_install", queue_install)
    monkeypatch.setattr(jobs, "queue_plan", queue_plan)
    await jobs.recover_stranded()
    assert installing in installs and planned in installs and held not in installs
    assert plans == [proposal_id]
    await held_lock.release()


async def test_second_worker_cannot_take_a_held_digest(jobs_db, session_factory, monkeypatch):
    digest = _digest("44")
    async with session_factory() as session:
        await _install(session, digest, "installing")
        await session.commit()
    lock = JobLock("install", digest)
    assert await lock.acquire()
    called: list[str] = []

    def refuse(*_args, **_kwargs):
        called.append("install")

    monkeypatch.setattr(jobs, "install", refuse)
    await jobs.run_install(digest)
    assert called == []
    async with session_factory() as session:
        row = await session.get(BrainInstall, digest)
        assert row is not None and row.state == "installing" and row.error is None
    await lock.release()


async def test_lock_expiry_fails_the_install(jobs_db, session_factory, monkeypatch):
    digest = _digest("55")
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-expire", handle="jobsexpire")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        session.add(Brain(project_id=project.id, slug="b", repository="localhost/jobs/brain"))
        await _install(session, digest, "installing")
        await session.commit()

    monkeypatch.setattr(jobs, "signing_key", lambda: object())

    async def allow(_session, brain, _key):
        return brain

    def drop_the_lock(_access, _tag, manifest_digest):
        client = redis_sync.Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            client.delete(lock_key("install", manifest_digest))
        finally:
            client.close()
        return object()

    monkeypatch.setattr(jobs, "access_for", allow)
    monkeypatch.setattr(jobs, "install", drop_the_lock)
    await jobs.run_install(digest)
    async with session_factory() as session:
        row = (await session.execute(select(BrainInstall).where(BrainInstall.manifest_digest == digest))).scalar_one()
    assert row.state == "failed"
    assert row.error["code"] == "lock_expired"


async def test_worker_startup_refuses_the_dev_hook_secret(monkeypatch):
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "registry_hook_secret", DEV_HOOK_SECRET)
    with pytest.raises(RuntimeError, match="EMPIREO_REGISTRY_HOOK_SECRET"):
        await jobs.startup({})
