"""Background work: index, install, and proposal plan. The API only enqueues.

Run it with `uv run --project apps/api arq empireo_api.jobs.WorkerSettings`.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from contextlib import suppress
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from arq import Retry, cron
from arq.connections import RedisSettings
from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.auth.clerk import users_from_settings
from empireo_api.brains import retention
from empireo_api.brains.clients import RegistryRefused, access_for, hosted_access
from empireo_api.brains.footprint import measure_brain
from empireo_api.brains.indexer import IndexLockLost, IndexResult, index_brain
from empireo_api.brains.reader.cache import _finish, evict_if_needed, sweep_staging
from empireo_api.brains.reader.service import InstallRefused, install
from empireo_api.brains.removal import drop_installs, empty_repositories
from empireo_api.db import Brain, BrainInstall, Proposal, RegistryEvent, SessionLocal
from empireo_api.db.base import utcnow
from empireo_api.db.models import DraftSource, PasskeyTicket, PublicationFence, RuntimeJob, SigningRequest, User
from empireo_api.limits import record_holdings, unmeasured
from empireo_api.locks import JobLock, lock_held, redis_client
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import enforce_billing, enforce_hook_secret, scrub_environment, settings
from empireo_api.users.metering import drift, send_usage
from empireo_api.users.service import settle_closings, settle_customers
from empireo_api.users.subscriptions import polar_client

log = logging.getLogger("empireo.jobs")

# how many brains the hourly job counts again; a push is counted by itself
STALE_PER_HOUR = 500
MEASURE_TRIES = 4  # below arq's own limit of 5
INDEX_TRIES = 5
INDEX_BACKOFF_S = 30
INDEX_QUEUE_LEASE = timedelta(seconds=120)
INDEX_RECOVERY_GRACE = timedelta(seconds=15)

_pool: Any = None


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(settings.redis_url)


def signing_key() -> SigningKey | None:
    if not settings.token_key_path.exists():
        return None
    return SigningKey.load(settings.token_key_path, settings.token_kid)


def _job_id(kind: str, ident: str) -> str:
    """A fresh id every time. A stable id is swallowed while arq still stores the previous job or its result."""
    safe = ident.replace(":", "-").replace("/", "-")
    return f"{kind}-{safe}-{uuid4().hex[:12]}"


async def _pool_conn() -> Any:
    global _pool
    if _pool is None:
        from arq import create_pool

        _pool = await create_pool(redis_settings())
    return _pool


async def enqueue(function: str, *args: Any, job_id: str, defer_by: float | None = None) -> None:
    pool = await _pool_conn()
    extra: dict[str, Any] = {"_job_id": job_id}
    if defer_by is not None:
        extra["_defer_by"] = defer_by
    queued = await pool.enqueue_job(function, *args, **extra)
    if queued is None:
        log.warning("did not enqueue %s (%s)", function, job_id)


async def queue_install(manifest_digest: str) -> None:
    await enqueue("job_install", manifest_digest, job_id=_job_id("install", manifest_digest))


async def queue_index(repository: str, tags: list[str] | None) -> None:
    await enqueue("job_index", repository, tags, job_id=_job_id("index", repository))


_INDEX_FULL = "*"
_INDEX_PENDING_TTL_S = 30 * 60
_MERGE_INDEX_TAGS = """
if ARGV[1] == "1" then
  redis.call("DEL", KEYS[1])
  redis.call("SADD", KEYS[1], "*")
elseif redis.call("SISMEMBER", KEYS[1], "*") == 0 then
  for i = 3, #ARGV do
    redis.call("SADD", KEYS[1], ARGV[i])
  end
end
redis.call("EXPIRE", KEYS[1], ARGV[2])
return 1
"""
_TAKE_INDEX_TAGS = """
local members = redis.call("SMEMBERS", KEYS[1])
redis.call("DEL", KEYS[1])
return members
"""


def index_pending_key(repository: str) -> str:
    return f"empireo:index:pending:{repository}"


async def merge_index_tags(repository: str, tags: list[str] | None) -> None:
    """Union pending tags for one repository. A referrer or untagged event upgrades the set to a full refresh."""
    client = await redis_client()
    full = "1" if tags is None else "0"
    args = [full, str(_INDEX_PENDING_TTL_S), *(tags or [])]
    await client.eval(_MERGE_INDEX_TAGS, 1, index_pending_key(repository), *args)


async def take_index_tags(repository: str) -> tuple[bool, list[str] | None]:
    """Read and clear the coalesced tag set. `(False, None)` means nothing was stored."""
    client = await redis_client()
    members = await client.eval(_TAKE_INDEX_TAGS, 1, index_pending_key(repository))
    if not members:
        return False, None
    if _INDEX_FULL in members:
        return True, None
    return True, sorted(str(tag) for tag in members)


async def restore_index_tags(repository: str, tags: list[str] | None) -> None:
    await merge_index_tags(repository, tags)


async def queue_reindex(brain_id: str) -> None:
    await enqueue("job_reindex", brain_id, job_id=_job_id("reindex", brain_id))


async def queue_external_sync(brain_id: str) -> None:
    pool = await _pool_conn()
    job_id = _job_id("extsync", brain_id)
    queued = await pool.enqueue_job("job_sync_external", brain_id, _job_id=job_id)
    if queued is None:
        log.warning("did not enqueue job_sync_external (%s)", job_id)
        raise RuntimeError("enqueue_failed")


async def queue_measure(repository: str) -> None:
    await enqueue("job_measure", repository, job_id=_job_id("measure", repository))


async def queue_stale_measure(repository: str) -> None:
    """The hourly one, with the same id every time: while it waits, asking again adds nothing."""
    await enqueue("job_measure", repository, job_id="stale-" + repository.replace(":", "-").replace("/", "-"))


async def queue_plan(proposal_id: str, *, defer_by: float | None = None) -> None:
    await enqueue("job_plan", proposal_id, job_id=_job_id("plan", proposal_id), defer_by=defer_by)


async def _fail_abandoned_install(manifest_digest: str) -> None:
    """`failed` only when the row is still `installing` and no worker holds the lock."""
    if await lock_held("install", manifest_digest):
        log.info("install %s lost its lock; another worker owns the digest", manifest_digest)
        return
    async with SessionLocal() as session:
        row = await session.get(BrainInstall, manifest_digest)
        if row is None or row.state != "installing":
            return
    await _finish(
        manifest_digest,
        error={"code": "lock_expired", "message": "the install lock expired before the job finished"},
    )


async def _fail_abandoned_plan(proposal_id: str, attempt: Any = None) -> None:
    """`failed` only when the proposal is still `planning` and no worker holds the lock."""
    if await lock_held("plan", proposal_id):
        return
    async with SessionLocal() as session:
        proposal = await session.get(Proposal, UUID(proposal_id))
        if proposal is None or proposal.state != "planning":
            return
        clause = [Proposal.id == proposal.id, Proposal.state == "planning"]
        if attempt is not None:
            clause.append(Proposal.plan_attempt == attempt)
        await session.execute(
            update(Proposal)
            .where(*clause)
            .values(
                state="failed",
                error={
                    "code": "lock_expired",
                    "message": "the plan lock expired before the job finished",
                },
                updated_at=utcnow(),
            )
        )
        await session.commit()


async def run_install(manifest_digest: str) -> bool:
    """Install one digest. False when another worker holds the lock or this one lost it.

    The lock is refreshed while the pull runs. A lost lock never overwrites `ready` or a digest
    someone else now owns. Only a row still `installing` with no live owner becomes `failed`.
    """
    lock = JobLock("install", manifest_digest)
    async with lock.hold() as got:
        if not got:
            log.info("install %s left to the worker that holds the lock", manifest_digest)
            return False
        async with SessionLocal() as session:
            row = await session.get(BrainInstall, manifest_digest)
            if row is None or row.state == "ready":
                return row is not None and row.state == "ready"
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
                return False
            try:
                access = await access_for(session, brain, key)
            except RegistryRefused as exc:
                await _finish(manifest_digest, error={"code": exc.code, "message": str(exc)})
                return False
        try:
            outcome = await _await_thread(install, access, tag, manifest_digest)
        except Exception as exc:  # noqa: BLE001 - recorded on the row
            if lock.lost or not await lock.owned():
                await _fail_abandoned_install(manifest_digest)
                return False
            code = getattr(exc, "code", None) or "install_failed"
            await _finish(
                manifest_digest,
                error={
                    "code": code,
                    "kind": type(exc).__name__,
                    "message": str(exc) if isinstance(exc, InstallRefused) else "Brain installation failed",
                },
            )
            return False
        if lock.lost or not await lock.owned():
            await _fail_abandoned_install(manifest_digest)
            return False
        await _finish(manifest_digest, outcome=outcome)
        return True


async def _await_thread(fn: Callable[..., Any], *args: Any) -> Any:
    """Run blocking install work. Repeated cancellation still waits until the thread finishes."""
    work = asyncio.ensure_future(asyncio.to_thread(fn, *args))
    cancelled = False
    while not work.done():
        try:
            await asyncio.wait({work})
        except asyncio.CancelledError:
            cancelled = True
            task = asyncio.current_task()
            if task is not None:
                task.uncancel()
    if cancelled:
        with suppress(Exception):
            work.result()
        raise asyncio.CancelledError
    return work.result()


async def job_install(ctx: dict[str, Any], manifest_digest: str) -> None:
    done = await run_install(manifest_digest)
    if done:
        return
    # The lock was held, or this attempt lost it without being allowed to write `failed`.
    # Leave a later job so the row cannot sit in `installing` with nothing queued.
    async with SessionLocal() as session:
        row = await session.get(BrainInstall, manifest_digest)
    if row is not None and row.state == "installing":
        await enqueue("job_install", manifest_digest, job_id=_job_id("install", manifest_digest), defer_by=5)


async def job_reindex(ctx: dict[str, Any], brain_id: str) -> None:
    """Read a whole repository again because a person asked for it. `job_index` only answers to registry events."""
    async with SessionLocal() as session:
        brain = await session.get(Brain, UUID(brain_id))
        if brain is None:
            return
        try:
            await index_brain(session, brain, signing_key())
        except (IndexLockLost, RegistryRefused) as exc:
            log.warning("re-reading brain %s failed: %s", brain_id, type(exc).__name__)


async def job_sync_external(ctx: dict[str, Any], brain_id: str) -> None:
    """HEAD the registry, then reindex. The webhook or poller that queued this never supplies the digest."""
    from empireo_api.registries.sync import reindex_brain, release_queue_slot

    try:
        async with SessionLocal() as session:
            brain = await session.get(Brain, UUID(brain_id))
            if brain is None or brain.provider != "external":
                return
            outcome = await reindex_brain(session, brain, signing_key())
            await session.refresh(brain)
            # Failures and busy runs keep sync_pending for the poller, which honours next_poll_at.
            if brain.sync_pending and outcome in {"indexed", "unchanged"}:
                await queue_external_sync(brain_id)
    finally:
        await release_queue_slot(brain_id)


async def cron_poll_external_brains(ctx: dict[str, Any]) -> int:
    from empireo_api.registries.sync import poll_due_brains

    async with SessionLocal() as session:
        return await poll_due_brains(session, signing_key())


def _full_refresh(tag: str | None) -> bool:
    return not tag or tag.startswith("sha256-")


def _event_covered(event: RegistryEvent, tags: list[str] | None) -> bool:
    """A tag-specific job covers only that tag. Untagged and signature events need a full refresh."""
    if tags is None:
        return True
    if _full_refresh(event.tag):
        return False
    return event.tag in tags


def _event_failed(event: RegistryEvent, result: IndexResult) -> bool:
    if event.tag and event.tag in result.skipped:
        return False
    if _full_refresh(event.tag):
        return bool(result.errors)
    tag = event.tag
    return tag in result.errors or f"{tag}:history" in result.errors or f"{tag}:referrers" in result.errors


async def _mark_events_processed(
    session: AsyncSession, event_ids: list[str], *, error: dict[str, Any] | None = None
) -> None:
    if not event_ids:
        return
    values: dict[str, Any] = {"processed_at": utcnow(), "queued_at": None, "next_attempt_at": None}
    if error is not None:
        values["error"] = error
    await session.execute(
        update(RegistryEvent)
        .where(RegistryEvent.id.in_(event_ids), RegistryEvent.processed_at.is_(None))
        .values(**values)
    )
    await session.commit()


async def _retry_or_fail(session: AsyncSession, events: list[RegistryEvent], error: dict[str, Any]) -> None:
    now = utcnow()
    for event in events:
        event.attempts = (event.attempts or 0) + 1
        event.error = error
        event.queued_at = None
        if event.attempts >= INDEX_TRIES:
            event.processed_at = now
            event.next_attempt_at = None
            event.error = {**error, "terminal": True}
        else:
            event.next_attempt_at = now + timedelta(seconds=INDEX_BACKOFF_S * event.attempts)
    await session.commit()


async def claim_index_dispatch(session: AsyncSession, repository: str) -> list[RegistryEvent]:
    """Claim pending events for one repository. An empty result means a job is already queued or in backoff."""
    now = utcnow()
    stale_before = now - INDEX_QUEUE_LEASE
    busy = await session.scalar(
        select(RegistryEvent.id)
        .where(
            RegistryEvent.repository == repository,
            RegistryEvent.processed_at.is_(None),
            RegistryEvent.queued_at.is_not(None),
            RegistryEvent.queued_at >= stale_before,
        )
        .limit(1)
    )
    if busy is not None:
        return []
    rows = list(
        (
            await session.scalars(
                update(RegistryEvent)
                .where(
                    RegistryEvent.repository == repository,
                    RegistryEvent.processed_at.is_(None),
                    or_(RegistryEvent.next_attempt_at.is_(None), RegistryEvent.next_attempt_at <= now),
                    or_(RegistryEvent.queued_at.is_(None), RegistryEvent.queued_at < stale_before),
                )
                .values(queued_at=now)
                .returning(RegistryEvent)
            )
        ).all()
    )
    await session.commit()
    return rows


async def release_index_dispatch(session: AsyncSession, event_ids: list[str]) -> None:
    if not event_ids:
        return
    await session.execute(
        update(RegistryEvent)
        .where(RegistryEvent.id.in_(event_ids), RegistryEvent.processed_at.is_(None))
        .values(queued_at=None)
    )
    await session.commit()


async def job_index(ctx: dict[str, Any], repository: str, tags: list[str] | None = None) -> None:
    """Index under the shared repository lock. A lost lock is re-queued, not only logged."""
    covered: list[RegistryEvent] = []
    found, coalesced = await take_index_tags(repository)
    if found:
        tags = coalesced
    taken = found
    try:
        async with SessionLocal() as session:
            pending = list(
                (
                    await session.scalars(
                        select(RegistryEvent).where(
                            RegistryEvent.repository == repository, RegistryEvent.processed_at.is_(None)
                        )
                    )
                ).all()
            )
            covered = [event for event in pending if _event_covered(event, tags)]
            if not covered:
                if taken:
                    await restore_index_tags(repository, tags)
                return
            now = utcnow()
            for event in covered:
                event.queued_at = now
            await session.commit()
            brain = (await session.execute(select(Brain).where(Brain.repository == repository))).scalar_one_or_none()
            if brain is None:
                await _mark_events_processed(
                    session,
                    [event.id for event in covered],
                    error={"code": "unknown_repository", "message": "no brain for this repository"},
                )
                return
            result = await index_brain(session, brain, signing_key(), tags)
            failed = [event for event in covered if _event_failed(event, result)]
            succeeded = [event.id for event in covered if event not in failed]
            await _mark_events_processed(session, succeeded)
            if failed:
                await _retry_or_fail(
                    session,
                    failed,
                    {"code": "index_failed", "message": "the registry read returned errors", "errors": result.errors},
                )
        leftover, follow = await take_index_tags(repository)
        if leftover:
            async with SessionLocal() as session:
                claimed = await claim_index_dispatch(session, repository)
            if claimed:
                await queue_index(repository, follow)
            else:
                await restore_index_tags(repository, follow)
    except IndexLockLost:
        log.warning("re-queueing index of %s after the lock was lost", repository)
        await restore_index_tags(repository, tags)
        await queue_index(repository, tags)
    except Exception as exc:  # noqa: BLE001 - recorded on the event; recovery retries until the limit
        log.warning("index of %s failed: %s", repository, type(exc).__name__)
        await restore_index_tags(repository, tags)
        async with SessionLocal() as session:
            rows = list(
                (
                    await session.scalars(
                        select(RegistryEvent).where(
                            RegistryEvent.id.in_([event.id for event in covered]),
                            RegistryEvent.processed_at.is_(None),
                        )
                    )
                ).all()
            )
            await _retry_or_fail(
                session,
                rows,
                {"code": "index_failed", "message": type(exc).__name__},
            )


async def job_measure(ctx: dict[str, Any], repository: str) -> None:
    """Count what a brain occupies. A count that fails leaves the one before it, and is tried again."""
    here = or_(Brain.repository == repository, Brain.draft_repository == repository)
    async with SessionLocal() as session:
        brain = (await session.execute(select(Brain).where(here))).scalar_one_or_none()
        if brain is None:
            return
        try:
            await measure_brain(session, brain, signing_key())
        except Exception as exc:  # noqa: BLE001 - the registry may be away; nothing is lost
            tried = ctx.get("job_try", 1)
            if tried < MEASURE_TRIES:
                raise Retry(defer=60 * tried) from exc
            # until it is counted, a push to this brain is judged by an old count: somebody has to look
            log.error("could not count what %s occupies: %s", repository, type(exc).__name__)


async def job_record_holdings(ctx: dict[str, Any]) -> int:
    """The day's storage and branches in the ledger, and a new count of what was not counted lately."""
    async with SessionLocal() as session:
        for repository in await unmeasured(session, STALE_PER_HOUR):
            await queue_stale_measure(repository)
        return await record_holdings(session)


async def job_plan(ctx: dict[str, Any], proposal_id: str) -> None:
    from empireo_api.proposals.planner import plan_in_background

    lock = JobLock("plan", proposal_id)
    async with lock.hold() as got:
        if not got:
            log.info("plan %s deferred; another worker holds the lock", proposal_id)
            await queue_plan(proposal_id, defer_by=2)
            return
        attempt = None
        async with SessionLocal() as session:
            current = await session.get(Proposal, UUID(proposal_id))
            if current is not None:
                attempt = current.plan_attempt
        from empireo_api.proposals.planner import discard_idle_plan_workspaces

        try:
            await plan_in_background(proposal_id, signing_key())
            if lock.lost or not await lock.owned():
                await _fail_abandoned_plan(proposal_id, attempt)
        finally:
            async with SessionLocal() as session:
                finished = await session.get(Proposal, UUID(proposal_id))
            if finished is None or finished.state != "planning":
                await asyncio.to_thread(discard_idle_plan_workspaces)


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
    queued.extend(await recover_unprocessed_events())
    return queued


def tags_to_reindex(rows: list[RegistryEvent]) -> list[str] | None:
    tags: set[str] = set()
    for row in rows:
        if not row.tag or row.tag.startswith("sha256-"):
            return None
        tags.add(row.tag)
    return sorted(tags)


def _ready_for_recovery(event: RegistryEvent, now) -> bool:
    if event.next_attempt_at is not None and event.next_attempt_at > now:
        return False
    if event.queued_at is not None and event.queued_at >= now - INDEX_QUEUE_LEASE:
        return False
    return not (event.queued_at is None and event.received_at > now - INDEX_RECOVERY_GRACE)


async def recover_unprocessed_events() -> list[str]:
    """Re-queue repositories whose push events are still unfinished. A queued or running job is left alone."""
    queued: list[str] = []
    now = utcnow()
    async with SessionLocal() as session:
        rows = list((await session.scalars(select(RegistryEvent).where(RegistryEvent.processed_at.is_(None)))).all())
        by_repository: dict[str, list[RegistryEvent]] = {}
        for row in rows:
            by_repository.setdefault(row.repository, []).append(row)
        for repository, events in by_repository.items():
            if await lock_held("index", repository):
                continue
            ready = [event for event in events if _ready_for_recovery(event, now)]
            if not ready:
                continue
            claimed = await claim_index_dispatch(session, repository)
            if not claimed:
                continue
            try:
                tags = tags_to_reindex(claimed)
                await merge_index_tags(repository, tags)
                found, coalesced = await take_index_tags(repository)
                queued_tags = coalesced if found else tags
                await merge_index_tags(repository, queued_tags)
                await queue_index(repository, queued_tags)
            except Exception:
                await release_index_dispatch(session, [event.id for event in claimed])
                raise
            queued.append(repository)
    return queued


async def cron_recover_unprocessed_events(ctx: dict[str, Any]) -> list[str]:
    return await recover_unprocessed_events()


async def startup(ctx: dict[str, Any]) -> None:
    """Same hook-secret rule and credential scrub as the API. Then pick up stranded rows and trim the cache."""
    enforce_hook_secret(settings.env, settings.registry_hook_secret)
    enforce_billing(settings)
    from empireo_api.metrics import configure_logging

    configure_logging()
    removed = scrub_environment()
    if removed:
        log.warning("scrubbed process-global registry variables: %s", ", ".join(removed))
    from empireo_api.proposals.planner import sweep_abandoned_plans

    await recover_stranded()
    try:
        await asyncio.to_thread(sweep_abandoned_plans)
    except OSError as exc:
        log.warning("planning cleanup failed: %s", type(exc).__name__)
    try:
        await sweep_staging()
    except Exception as exc:  # noqa: BLE001 - a sweep failure must not stop the worker
        log.warning("staging cleanup at worker startup failed: %s", type(exc).__name__)
    try:
        await evict_if_needed()
    except Exception as exc:  # noqa: BLE001 - a sweep failure must not stop the worker
        log.warning("cache eviction at worker startup failed: %s", type(exc).__name__)


async def job_sweep_staging(ctx: dict[str, Any]) -> int:
    """Retry leftover staging cleanup after a crash restart, once stale install locks have expired."""
    try:
        removed = await sweep_staging()
    except Exception as exc:  # noqa: BLE001 - a sweep failure must not stop the worker
        log.warning("periodic staging cleanup failed: %s", type(exc).__name__)
        return 0
    return len(removed)


async def job_settle_closings(ctx: dict[str, Any]) -> int:
    """Finish the account closings that were cut short."""
    clerk_users = users_from_settings()
    if clerk_users is None:
        return 0
    async with SessionLocal() as session:
        return await settle_closings(session, clerk_users)


async def job_settle_customers(ctx: dict[str, Any]) -> int:
    """End at Polar what closed accounts were paying."""
    async with polar_client(settings) as polar, SessionLocal() as session:
        return await settle_customers(session, polar) if polar is not None else 0


async def job_expire_drafts(ctx: dict[str, Any]) -> int:
    key = signing_key()
    async with SessionLocal() as session:
        return await retention.collect(session, key) if key else 0


async def job_remove_deleted(ctx: dict[str, Any]) -> int:
    """What is left of deleted brains: their tags in the registry and their unpacked copies."""
    key = signing_key()
    async with SessionLocal() as session:
        await drop_installs(session)
        return await empty_repositories(session, key) if key is not None else 0


async def job_send_usage(ctx: dict[str, Any]) -> int:
    """Send Polar the storage over a paid plan."""
    if not settings.polar_storage_meter:
        return 0
    async with polar_client(settings) as polar, SessionLocal() as session:
        return await send_usage(session, polar) if polar is not None else 0


async def job_compare_usage(ctx: dict[str, Any]) -> None:
    """Once a day, whether Polar counted what was sent."""
    if not settings.polar_storage_meter:
        return
    async with polar_client(settings) as polar, SessionLocal() as session:
        if polar is not None:
            await drift(session, polar, settings.polar_storage_meter)


async def job_expire_sources(ctx: dict[str, Any]) -> None:
    # The bucket lifecycle also covers orphaned uploads after a failed transaction.
    async with SessionLocal() as session:
        from datetime import timedelta

        await session.execute(delete(PasskeyTicket).where(PasskeyTicket.expires_at <= utcnow() - timedelta(days=1)))
        await session.execute(delete(DraftSource).where(DraftSource.expires_at <= utcnow()))
        await session.commit()


async def job_resume_publications(ctx: dict[str, Any]) -> None:
    from empireo_api.signing import finish

    key = signing_key()
    if key is None or not (settings.promotion_enabled or settings.external_runtime_enabled):
        return
    async with SessionLocal() as session:
        claims = (
            await session.execute(
                select(SigningRequest.code, RuntimeJob.user_id)
                .join(RuntimeJob)
                .where(SigningRequest.status == "publishing")
            )
        ).all()
        orphans = (
            await session.scalars(
                select(PublicationFence).where(
                    ~select(SigningRequest.id)
                    .where(
                        SigningRequest.repository == PublicationFence.repository, SigningRequest.status == "publishing"
                    )
                    .exists()
                )
            )
        ).all()
    for orphan in orphans:
        hosted_fence = (
            orphan.repository in settings.protected_repositories
            and orphan.repository.partition("/")[0] == settings.registry_host
        )
        if not hosted_fence and not settings.external_runtime_enabled:
            continue
        async with SessionLocal() as session:
            try:
                fence = await session.get(PublicationFence, orphan.repository, with_for_update=True)
                if await session.scalar(
                    select(SigningRequest.id).where(
                        SigningRequest.repository == orphan.repository, SigningRequest.status == "publishing"
                    )
                ):
                    continue
                if fence is None or fence.tag != orphan.tag or fence.draft_digest != orphan.draft_digest:
                    continue
                if hosted_fence:
                    access = hosted_access(fence.repository, key, timeout=20)
                else:
                    brain = await session.scalar(select(Brain).where(Brain.repository == fence.repository))
                    if brain is None:
                        continue
                    access = await access_for(session, brain, key)
                current = await asyncio.to_thread(asyncio.run, access.client.resolve(access.repository, fence.tag))
                if str(current.digest) == fence.draft_digest:
                    await session.delete(fence)
                    await session.commit()
            except Exception:  # noqa: BLE001 - keep unresolved writes fenced
                log.warning("Could not reconcile an orphaned publication")
    for code, user_id in claims:
        async with SessionLocal() as session:
            try:
                user = await session.get(User, user_id)
                if user is not None:
                    await finish(session, user, key, code)
            except Exception:  # noqa: BLE001 - retry each claim independently, without leaking private data
                log.warning("Could not reconcile a publication")


class WorkerSettings:
    functions = [job_index, job_install, job_measure, job_plan, job_reindex, job_sync_external]
    cron_jobs = [
        cron(cron_poll_external_brains, minute=set(range(0, 60))),
        cron(job_settle_closings, minute=set(range(0, 60, 5))),
        cron(job_settle_customers, minute=set(range(2, 60, 5))),
        cron(job_resume_publications, minute=set(range(0, 60, 2))),
        cron(job_expire_sources, minute=12),
        cron(job_expire_drafts, minute=set(range(3, 60, 5))),
        cron(job_record_holdings, minute=17),
        cron(job_send_usage, minute=27),
        cron(job_compare_usage, hour=6, minute=37),
        cron(job_remove_deleted, minute=set(range(4, 60, 5))),
        cron(job_sweep_staging, minute=set(range(1, 60, 5))),
        cron(cron_recover_unprocessed_events, minute=set(range(0, 60))),
    ]
    on_startup = startup
    redis_settings = redis_settings()
    job_timeout = 30 * 60
    max_jobs = 10
    # Results must not linger. A retained result used to make arq drop the next job with the same id.
    keep_result = 0


def main() -> None:
    from arq.worker import run_worker

    run_worker({k: v for k, v in vars(WorkerSettings).items() if not k.startswith("_")})
