"""Worker locks and recovery. Redis is real; nobody has to kill a process."""

from __future__ import annotations

import asyncio
import os

import pytest
import redis as redis_sync
from empireo_api import jobs
from empireo_api.brains import indexer
from empireo_api.brains.indexer import IndexLockLost, IndexResult
from empireo_api.brains.reader import cache
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, Proposal, RegistryEvent, User
from empireo_api.locks import JobLock, lock_key, redis_client, reset_client
from empireo_api.proposals import planner
from empireo_api.settings import DEV_HOOK_SECRET, settings
from sqlalchemy import select

REDIS_URL = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")


def _digest(byte: str) -> str:
    return "sha256:" + byte * 32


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


async def test_lost_lock_does_not_overwrite_ready_or_a_live_owner(jobs_db, session_factory, monkeypatch):
    ready, owned = _digest("56"), _digest("57")
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-keep", handle="jobskeep")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        session.add(Brain(project_id=project.id, slug="b", repository="localhost/jobs/brain"))
        await _install(session, ready, "installing")
        await _install(session, owned, "installing")
        await session.commit()

    monkeypatch.setattr(jobs, "signing_key", lambda: object())

    async def allow(_session, brain, _key):
        return brain

    def mark_ready(_access, _tag, digest):
        client = redis_sync.Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            client.delete(lock_key("install", digest))
        finally:
            client.close()
        _set_install_state(digest, "ready")
        return object()

    def hand_off(_access, _tag, digest):
        client = redis_sync.Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            client.delete(lock_key("install", digest))
            client.set(lock_key("install", digest), "other-worker", px=60_000)
        finally:
            client.close()
        return object()

    monkeypatch.setattr(jobs, "access_for", allow)
    monkeypatch.setattr(jobs, "install", mark_ready)
    await jobs.run_install(ready)
    monkeypatch.setattr(jobs, "install", hand_off)
    await jobs.run_install(owned)
    async with session_factory() as session:
        ready_row = await session.get(BrainInstall, ready)
        owned_row = await session.get(BrainInstall, owned)
    assert ready_row is not None and ready_row.state == "ready" and ready_row.error is None
    assert owned_row is not None and owned_row.state == "installing" and owned_row.error is None


def _set_install_state(digest: str, state: str) -> None:
    """Write the row from the install thread, which cannot share the test's event loop."""
    import asyncpg

    from tests.conftest import TEST_URL

    url = TEST_URL.replace("postgresql+asyncpg://", "postgresql://")

    async def go() -> None:
        conn = await asyncpg.connect(url)
        try:
            await conn.execute(
                "update brain_installs set state = $1 where manifest_digest = $2",
                state,
                digest,
            )
        finally:
            await conn.close()

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(go())
    finally:
        loop.close()


async def test_lock_heartbeat_holds_past_the_ttl(jobs_db, monkeypatch):
    monkeypatch.setattr(settings, "job_lock_ttl_ms", 150)
    lock = JobLock("install", _digest("58"))
    async with lock.hold() as got:
        assert got
        await asyncio.sleep(0.4)
        assert await lock.owned()
        assert lock.lost is False
    assert await lock.owned() is False


async def test_an_installing_row_without_a_job_is_queued_again(jobs_db, session_factory):
    """A retry must not leave the row `installing` with nothing queued behind it."""
    from empireo_api.brains.reader.cache import ensure_install

    digest = _digest("59")
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-retry", handle="jobsretry")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        brain = Brain(project_id=project.id, slug="b", repository="localhost/jobs/brain")
        session.add(brain)
        await _install(session, digest, "installing")
        await session.commit()

    held = JobLock("install", digest)
    assert await held.acquire()
    await jobs.job_install({}, digest)
    async with session_factory() as session:
        row = await session.get(BrainInstall, digest)
        assert row is not None and row.state == "installing" and row.error is None
    deferred = [key async for key in jobs_db.scan_iter(match="arq:job:install-*")]
    assert len(deferred) == 1
    await held.release()
    await jobs_db.flushdb()

    async with session_factory() as session:
        brain = (await session.execute(select(Brain).where(Brain.repository == "localhost/jobs/brain"))).scalar_one()
        await ensure_install(session, brain, "latest", digest, None)
    queued = [key async for key in jobs_db.scan_iter(match="arq:job:install-*")]
    assert len(queued) == 1
    async with session_factory() as session:
        row = await session.get(BrainInstall, digest)
        assert row is not None and row.state == "installing"


async def test_a_later_index_is_queued_despite_a_retained_result(jobs_db):
    from arq.constants import result_key_prefix

    repository = "localhost/jobs/brain"
    await jobs_db.set(result_key_prefix + "index-localhost-jobs-brain", "old")
    await jobs.queue_index(repository, ["v1"])
    await jobs.queue_index(repository, None)
    keys = [key async for key in jobs_db.scan_iter(match="arq:job:index-localhost-jobs-brain-*")]
    assert len(keys) == 2


async def test_index_waits_for_the_repository_lock(jobs_db, monkeypatch):
    """POST /sync and linking a brain call `index_brain`, so they take this same lock."""
    repository = "localhost/jobs/serialized"
    order: list[str] = []
    holder = JobLock("index", repository)
    assert await holder.acquire()

    async def release() -> None:
        await asyncio.sleep(0.15)
        order.append("release")
        await holder.release()

    asyncio.create_task(release())

    async def allow(_session, brain, _key):
        return brain

    def fetch(_access, _tags):
        order.append("fetch")
        return IndexResult()

    async def apply(_session, _brain, _result):
        order.append("apply")

    monkeypatch.setattr(indexer, "access_for", allow)
    monkeypatch.setattr(indexer, "fetch_index", fetch)
    monkeypatch.setattr(indexer, "apply_index", apply)
    brain = Brain(slug="b", repository=repository)
    await indexer.index_brain(None, brain, None, ["latest"])  # type: ignore[arg-type]
    assert order == ["release", "fetch", "apply"]


async def test_lost_index_lock_does_not_write_and_is_requeued(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/reindex"
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-index", handle="jobsindex")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        session.add(Brain(project_id=project.id, slug="b", repository=repository))
        await session.commit()

    applied: list[str] = []

    async def allow(_session, brain, _key):
        return brain

    def drop(_access, _tags):
        client = redis_sync.Redis.from_url(REDIS_URL, decode_responses=True)
        try:
            client.delete(lock_key("index", repository))
        finally:
            client.close()
        return IndexResult()

    async def apply(_session, _brain, _result):
        applied.append("apply")

    monkeypatch.setattr(indexer, "access_for", allow)
    monkeypatch.setattr(indexer, "fetch_index", drop)
    monkeypatch.setattr(indexer, "apply_index", apply)
    brain = Brain(slug="b", repository=repository)
    with pytest.raises(IndexLockLost):
        await indexer.index_brain(None, brain, None, None)  # type: ignore[arg-type]
    assert applied == []

    queued: list[str] = []

    async def queue_index(repo: str, tags: list[str] | None) -> None:
        queued.append(repo)

    async def explode(_session, _brain, _key, _tags=None):
        raise IndexLockLost(repository)

    monkeypatch.setattr(jobs, "index_brain", explode)
    monkeypatch.setattr(jobs, "queue_index", queue_index)
    await _brain_with_event(session_factory, repository, "evt-reindex")
    await jobs.job_index({}, repository, ["latest"])
    assert queued == [repository]


async def test_plan_defers_instead_of_failing_while_install_runs(jobs_db, session_factory, monkeypatch):
    digest = _digest("66")
    async with session_factory() as session:
        user = User(clerk_user_id="jobs-plan", handle="jobsplan")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="p", name="P")
        session.add(project)
        await session.flush()
        brain = Brain(project_id=project.id, slug="b", repository="localhost/jobs/plan")
        session.add(brain)
        await session.flush()
        session.add(
            BrainHead(
                brain_id=brain.id,
                tag="latest",
                manifest_digest=digest,
                snapshot_digest=_digest("67"),
                module_summary={},
            )
        )
        source = Brain(project_id=project.id, slug="src", repository="localhost/jobs/source")
        session.add(source)
        await session.flush()
        proposal = Proposal(
            number=1,
            target_brain_id=brain.id,
            target_branch="latest",
            opened_by=user.id,
            planning_user_id=user.id,
            source_brain_id=source.id,
            title="wait",
            source_repository="localhost/jobs/source",
            state="planning",
        )
        session.add(proposal)
        await _install(session, digest, "installing")
        await session.commit()
        proposal_id = proposal.id

    deferred: list[tuple[str, float | None]] = []

    async def busy(_digest: str) -> bool:
        return False

    async def queue_plan(proposal_id_: str, *, defer_by: float | None = None) -> None:
        deferred.append((proposal_id_, defer_by))

    monkeypatch.setattr(jobs, "run_install", busy)
    monkeypatch.setattr(jobs, "queue_plan", queue_plan)
    async with session_factory() as session:
        proposal = await session.get(Proposal, proposal_id)
        assert proposal is not None
        await planner.plan_proposal(session, proposal, None)
        await session.refresh(proposal)
        assert proposal.state == "planning"
    assert deferred == [(str(proposal_id), 5)]


async def test_worker_startup_scrubs_registry_env(monkeypatch):
    monkeypatch.setenv("VITRUVIO_REGISTRY_TOKEN", "leaked-token")
    monkeypatch.setenv("DOCKER_PASSWORD", "leaked-password")
    seen: dict[str, str | None] = {}

    async def recover():
        seen["token"] = os.environ.get("VITRUVIO_REGISTRY_TOKEN")
        seen["docker"] = os.environ.get("DOCKER_PASSWORD")
        return []

    async def sweep(session=None):
        return []

    monkeypatch.setattr(jobs, "recover_stranded", recover)
    monkeypatch.setattr(jobs, "evict_if_needed", sweep)
    await jobs.startup({})
    assert seen == {"token": None, "docker": None}


async def test_worker_startup_refuses_the_dev_hook_secret(monkeypatch):
    monkeypatch.setattr(settings, "env", "production")
    monkeypatch.setattr(settings, "registry_hook_secret", DEV_HOOK_SECRET)
    with pytest.raises(RuntimeError, match="EMPIREO_REGISTRY_HOOK_SECRET"):
        await jobs.startup({})


async def _brain_with_event(
    session_factory,
    repository: str,
    event_id: str,
    *,
    processed: bool = False,
    tag: str | None = "latest",
    received_at=None,
    queued_at=None,
) -> None:
    from datetime import timedelta

    async with session_factory() as session:
        existing = (
            await session.execute(select(Brain).where(Brain.repository == repository))
        ).scalar_one_or_none()
        if existing is None:
            user = User(clerk_user_id=f"jobs-{event_id}", handle=f"jobs{event_id.replace('-', '')}"[:39])
            session.add(user)
            await session.flush()
            project = Project(owner_user_id=user.id, slug="p", name="P")
            session.add(project)
            await session.flush()
            session.add(Brain(project_id=project.id, slug="b", repository=repository))
        session.add(
            RegistryEvent(
                id=event_id,
                action="push",
                repository=repository,
                tag=tag,
                digest=_digest("ab"),
                media_type="application/vnd.oci.image.manifest.v1+json",
                raw={},
                received_at=received_at or (jobs.utcnow() - timedelta(minutes=1)),
                processed_at=jobs.utcnow() if processed else None,
                queued_at=queued_at,
            )
        )
        await session.commit()


async def test_index_job_marks_events_processed_when_it_finishes(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/unprocessed"
    await _brain_with_event(session_factory, repository, "evt-finish")

    async def indexed(_session, _brain, _key, _tags=None):
        return IndexResult()

    monkeypatch.setattr(jobs, "index_brain", indexed)
    monkeypatch.setattr(jobs, "signing_key", lambda: object())
    await jobs.job_index({}, repository, ["latest"])
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-finish")
        assert row is not None and row.processed_at is not None


async def test_index_job_leaves_events_unprocessed_when_the_lock_is_lost(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/lock-lost"
    await _brain_with_event(session_factory, repository, "evt-lock")

    async def explode(_session, _brain, _key, _tags=None):
        raise IndexLockLost(repository)

    queued: list[str] = []

    async def queue_index(repo: str, tags: list[str] | None) -> None:
        queued.append(repo)

    monkeypatch.setattr(jobs, "index_brain", explode)
    monkeypatch.setattr(jobs, "queue_index", queue_index)
    await jobs.job_index({}, repository, ["latest"])
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-lock")
        assert row is not None and row.processed_at is None
    assert queued == [repository]


async def test_recovery_requeues_unprocessed_events_without_repeating_finished_work(
    jobs_db, session_factory, monkeypatch
):
    pending = "localhost/jobs/pending"
    done = "localhost/jobs/done"
    held = "localhost/jobs/held"
    await _brain_with_event(session_factory, pending, "evt-pending")
    await _brain_with_event(session_factory, done, "evt-done", processed=True)
    await _brain_with_event(session_factory, held, "evt-held")

    queued: list[tuple[str, list[str] | None]] = []

    async def queue_index(repository: str, tags: list[str] | None) -> None:
        queued.append((repository, tags))

    monkeypatch.setattr(jobs, "queue_index", queue_index)
    held_lock = JobLock("index", held)
    assert await held_lock.acquire()
    recovered = await jobs.recover_unprocessed_events()
    assert recovered == [pending]
    assert queued == [(pending, ["latest"])]

    queued.clear()
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-pending")
        assert row is not None
        row.processed_at = jobs.utcnow()
        await session.commit()
    assert await jobs.recover_unprocessed_events() == []
    assert queued == []
    await held_lock.release()


async def test_tag_specific_job_leaves_other_tags_pending(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/two-tags"
    await _brain_with_event(session_factory, repository, "evt-alpha", tag="alpha")
    await _brain_with_event(session_factory, repository, "evt-beta", tag="beta")

    async def indexed(_session, _brain, _key, _tags=None):
        return IndexResult()

    monkeypatch.setattr(jobs, "index_brain", indexed)
    monkeypatch.setattr(jobs, "signing_key", lambda: object())
    await jobs.job_index({}, repository, ["beta"])
    async with session_factory() as session:
        alpha = await session.get(RegistryEvent, "evt-alpha")
        beta = await session.get(RegistryEvent, "evt-beta")
        assert alpha is not None and alpha.processed_at is None
        assert beta is not None and beta.processed_at is not None


async def test_index_errors_leave_events_pending(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/index-error"
    await _brain_with_event(session_factory, repository, "evt-error")

    async def indexed(_session, _brain, _key, _tags=None):
        return IndexResult(errors={"latest": "registry unavailable"})

    monkeypatch.setattr(jobs, "index_brain", indexed)
    monkeypatch.setattr(jobs, "signing_key", lambda: object())
    await jobs.job_index({}, repository, ["latest"])
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-error")
        assert row is not None
        assert row.processed_at is None
        assert row.attempts == 1
        assert row.next_attempt_at is not None


async def test_skipped_non_brain_tags_are_marked_processed(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/skipped"
    await _brain_with_event(session_factory, repository, "evt-skip", tag="probe")

    async def indexed(_session, _brain, _key, _tags=None):
        return IndexResult(skipped=["probe"])

    monkeypatch.setattr(jobs, "index_brain", indexed)
    monkeypatch.setattr(jobs, "signing_key", lambda: object())
    await jobs.job_index({}, repository, ["probe"])
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-skip")
        assert row is not None and row.processed_at is not None


async def test_recovery_does_not_duplicate_a_queued_job(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/already-queued"
    await _brain_with_event(session_factory, repository, "evt-queued", queued_at=jobs.utcnow())
    queued: list[str] = []

    async def queue_index(repo: str, tags: list[str] | None) -> None:
        queued.append(repo)

    monkeypatch.setattr(jobs, "queue_index", queue_index)
    assert await jobs.recover_unprocessed_events() == []
    assert queued == []


async def test_persistent_index_failures_become_terminal(jobs_db, session_factory, monkeypatch):
    repository = "localhost/jobs/terminal"
    await _brain_with_event(session_factory, repository, "evt-terminal")

    async def explode(_session, _brain, _key, _tags=None):
        raise RuntimeError("registry refused")

    monkeypatch.setattr(jobs, "index_brain", explode)
    monkeypatch.setattr(jobs, "signing_key", lambda: object())
    for _ in range(jobs.INDEX_TRIES):
        async with session_factory() as session:
            row = await session.get(RegistryEvent, "evt-terminal")
            assert row is not None
            row.next_attempt_at = None
            row.queued_at = None
            await session.commit()
        await jobs.job_index({}, repository, ["latest"])
    async with session_factory() as session:
        row = await session.get(RegistryEvent, "evt-terminal")
        assert row is not None
        assert row.processed_at is not None
        assert row.attempts == jobs.INDEX_TRIES
        assert row.error is not None and row.error.get("terminal") is True
