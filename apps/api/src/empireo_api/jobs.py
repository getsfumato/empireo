"""Background work: index, install, and proposal plan. The API only enqueues.

Run it with `uv run --project apps/api arq empireo_api.jobs.WorkerSettings`.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any
from uuid import UUID

from arq.connections import RedisSettings
from sqlalchemy import select

from empireo_api.brains.clients import RegistryRefused, access_for
from empireo_api.brains.indexer import index_brain
from empireo_api.brains.reader.cache import _finish, evict_if_needed
from empireo_api.brains.reader.service import install
from empireo_api.db import Brain, BrainInstall, Proposal, SessionLocal
from empireo_api.locks import JobLock, lock_held
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import enforce_hook_secret, settings

log = logging.getLogger("empireo.jobs")

_pool: Any = None


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url)


def signing_key() -> SigningKey | None:
    if not settings.token_key_path.exists():
        return None
    return SigningKey.load(settings.token_key_path, settings.token_kid)


def _job_id(kind: str, ident: str) -> str:
    return f"{kind}-{ident.replace(':', '-')}"


async def _pool_conn() -> Any:
    global _pool
    if _pool is None:
        from arq import create_pool

        _pool = await create_pool(redis_settings())
    return _pool


async def enqueue(function: str, *args: Any, job_id: str) -> None:
    pool = await _pool_conn()
    await pool.enqueue_job(function, *args, _job_id=job_id)


async def queue_install(manifest_digest: str) -> None:
    await enqueue("job_install", manifest_digest, job_id=_job_id("install", manifest_digest))


async def queue_index(repository: str, tags: list[str] | None) -> None:
    await enqueue("job_index", repository, tags, job_id=_job_id("index", repository))


async def queue_plan(proposal_id: str) -> None:
    await enqueue("job_plan", proposal_id, job_id=_job_id("plan", proposal_id))


async def run_install(manifest_digest: str) -> None:
    """Install one digest. A second worker that finds the lock held returns without touching the row.

    If the lock expires before the pull finishes, the row is `failed` with `error.code == lock_expired`.
    """
    lock = JobLock("install", manifest_digest)
    if not await lock.acquire():
        log.info("install %s left to the worker that holds the lock", manifest_digest)
        return
    try:
        async with SessionLocal() as session:
            row = await session.get(BrainInstall, manifest_digest)
            if row is None or row.state == "ready":
                return
            row.state = "installing"
            row.error = None
            await session.commit()
            repository, tag = row.repository, row.tag
            brain = (await session.execute(select(Brain).where(Brain.repository == repository))).scalar_one_or_none()
            key = signing_key()
            if brain is None or key is None:
                await _finish(
                    manifest_digest,
                    error={"code": "install_failed", "message": "the brain or the registry signing key is missing"},
                )
                return
            try:
                access = await access_for(session, brain, key)
            except RegistryRefused as exc:
                await _finish(manifest_digest, error={"code": exc.code, "message": str(exc)})
                return
        try:
            outcome = await asyncio.to_thread(install, access, tag, manifest_digest)
        except Exception as exc:  # noqa: BLE001 - recorded on the row
            code = getattr(exc, "code", None) or "install_failed"
            await _finish(
                manifest_digest,
                error={"code": code, "kind": type(exc).__name__, "message": str(exc)[:1000]},
            )
            return
        if not await lock.owned():
            await _finish(
                manifest_digest,
                error={"code": "lock_expired", "message": "the install lock expired before the job finished"},
            )
            return
        await _finish(manifest_digest, outcome=outcome)
    finally:
        await lock.release()


async def job_install(ctx: dict[str, Any], manifest_digest: str) -> None:
    await run_install(manifest_digest)


async def job_index(ctx: dict[str, Any], repository: str, tags: list[str] | None = None) -> None:
    lock = JobLock("index", repository)
    if not await lock.acquire():
        log.info("index of %s left to the worker that holds the lock", repository)
        return
    try:
        async with SessionLocal() as session:
            brain = (await session.execute(select(Brain).where(Brain.repository == repository))).scalar_one_or_none()
            if brain is None:
                return
            await index_brain(session, brain, signing_key(), tags)
        if not await lock.owned():
            log.warning("index lock expired for %s", repository)
    finally:
        await lock.release()


async def job_plan(ctx: dict[str, Any], proposal_id: str) -> None:
    from empireo_api.proposals.planner import plan_in_background

    lock = JobLock("plan", proposal_id)
    if not await lock.acquire():
        log.info("plan %s left to the worker that holds the lock", proposal_id)
        return
    try:
        await plan_in_background(proposal_id, signing_key())
        if not await lock.owned():
            async with SessionLocal() as session:
                proposal = await session.get(Proposal, UUID(proposal_id))
                if proposal is not None and proposal.state == "planning":
                    proposal.state = "failed"
                    proposal.error = {
                        "code": "lock_expired",
                        "message": "the plan lock expired before the job finished",
                    }
                    await session.commit()
    finally:
        await lock.release()


async def recover_stranded() -> list[str]:
    """Re-enqueue installs and plans whose worker is gone. A held lock means the job is still alive."""
    queued: list[str] = []
    async with SessionLocal() as session:
        installs = list(
            (
                await session.execute(select(BrainInstall).where(BrainInstall.state.in_(("installing", "planned"))))
            ).scalars()
        )
        plans = list((await session.execute(select(Proposal).where(Proposal.state == "planning"))).scalars())
    for row in installs:
        if await lock_held("install", row.manifest_digest):
            continue
        await queue_install(row.manifest_digest)
        queued.append(row.manifest_digest)
    for proposal in plans:
        ident = str(proposal.id)
        if await lock_held("plan", ident):
            continue
        await queue_plan(ident)
        queued.append(ident)
    return queued


async def startup(ctx: dict[str, Any]) -> None:
    """Same hook-secret rule as the API. Then pick up stranded rows and trim the cache."""
    enforce_hook_secret(settings.env, settings.registry_hook_secret)
    await recover_stranded()
    try:
        await evict_if_needed()
    except Exception as exc:  # noqa: BLE001 - a sweep failure must not stop the worker
        log.warning("cache eviction at worker startup failed: %s", type(exc).__name__)


class WorkerSettings:
    functions = [job_index, job_install, job_plan]
    on_startup = startup
    redis_settings = redis_settings()
    job_timeout = 30 * 60
    max_jobs = 10


def main() -> None:
    from arq.worker import run_worker

    run_worker(WorkerSettings)
