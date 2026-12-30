"""Expire only managed ingest tags. Never delete manifests by digest."""

import asyncio
import logging
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from empireo_api.brains.byo import staging_of_draft
from empireo_api.brains.clients import hosted_access
from empireo_api.db import Brain
from empireo_api.db.base import utcnow
from empireo_api.db.models import DraftRetention, PublicationFence, RuntimeJob, SigningRequest
from empireo_api.settings import DRAFT_SUFFIX, settings

log = logging.getLogger(__name__)


async def schedule(session, job, output, upstream):
    if settings.draft_retention_enabled and job.recover_until is not None:
        due = max(utcnow() + timedelta(days=7), job.recover_until + timedelta(hours=2))
        await session.execute(
            insert(DraftRetention)
            .values(
                job_id=job.id,
                brain_id=job.brain_id,
                upstream_id=upstream,
                repository=output,
                expires_at=due,
                next_attempt=due,
            )
            .on_conflict_do_nothing(index_elements=[DraftRetention.job_id])
        )


async def require_available(session, job_id, *, lock=False):
    stmt = select(DraftRetention.expires_at).where(DraftRetention.job_id == job_id)
    expires = await session.scalar(stmt.with_for_update() if lock else stmt)
    if expires and expires <= utcnow():
        raise HTTPException(410, {"code": "draft_expired"})


def remove_tag(row, key, tag=None):
    access = hosted_access(row.repository, key, ("pull", "delete"), timeout=10)
    registry = access.client.registry
    host, _, name = row.repository.partition("/")
    tag = tag or f"ingest-{row.upstream_id.hex}"
    response = registry.do_request(f"{registry.prefix}://{host}/v2/{name}/manifests/{tag}", "DELETE", headers={})
    if response.status_code not in (202, 404):
        raise RuntimeError("draft tag removal refused")


def remove_mirror(repository, tag, key):
    access = hosted_access(repository, key, ("pull", "delete"), timeout=10)
    registry = access.client.registry
    host, _, name = repository.partition("/")
    response = registry.do_request(f"{registry.prefix}://{host}/v2/{name}/manifests/{tag}", "DELETE", headers={})
    if response.status_code not in (202, 404):
        raise RuntimeError("mirror tag removal refused")


async def collect(session, key):
    if not settings.draft_retention_enabled:
        return 0
    removed = 0
    for _ in range(50):
        now = utcnow()
        due = (
            await session.execute(
                select(DraftRetention, Brain.repository)
                .join(Brain, Brain.id == DraftRetention.brain_id)
                .where(
                    DraftRetention.next_attempt <= now,
                    DraftRetention.expires_at <= now,
                    Brain.draft_repository == DraftRetention.repository,
                )
                .order_by(DraftRetention.next_attempt)
                .limit(1)
                .with_for_update(of=DraftRetention, skip_locked=True)
            )
        ).first()
        if not due:
            break
        row, source = due
        row.next_attempt = now + timedelta(hours=1)
        active = await session.scalar(
            select(SigningRequest.id).where(
                SigningRequest.job_id == row.job_id,
                (SigningRequest.status == "publishing")
                | ((SigningRequest.status == "pending") & (SigningRequest.expires_at > now)),
            )
        )
        hosted_draft = row.repository == source + DRAFT_SUFFIX and source.partition("/")[0] == settings.registry_host
        empireo_draft = row.repository.partition("/")[0] == settings.registry_host
        fence_key = source if hosted_draft else row.repository.removesuffix(DRAFT_SUFFIX)
        if (
            empireo_draft
            and (hosted_draft or source.partition("/")[0] != settings.registry_host)
            and not active
            and not await session.get(PublicationFence, source)
            and not await session.get(PublicationFence, fence_key)
        ):
            try:
                await asyncio.to_thread(remove_tag, row, key)
            except Exception as exc:  # noqa: BLE001 - retry next hour without leaking registry details
                log.warning("draft tag cleanup failed (%s)", type(exc).__name__)
            else:
                removed += 1
                row.next_attempt = None
                mirror = staging_of_draft(row.repository)
                if mirror and source.partition("/")[0] != settings.registry_host:
                    held = await session.scalar(
                        select(SigningRequest.id)
                        .join(RuntimeJob, RuntimeJob.id == SigningRequest.job_id)
                        .where(
                            RuntimeJob.brain_id == row.brain_id,
                            (SigningRequest.status == "publishing")
                            | ((SigningRequest.status == "pending") & (SigningRequest.expires_at > now)),
                        )
                    )
                    live_job = await session.scalar(
                        select(DraftRetention.job_id).where(
                            DraftRetention.brain_id == row.brain_id,
                            DraftRetention.job_id != row.job_id,
                            DraftRetention.expires_at > now,
                        )
                    )
                    tag = await session.scalar(select(RuntimeJob.tag).where(RuntimeJob.id == row.job_id))
                    if not held and not live_job and tag:
                        try:
                            await asyncio.to_thread(remove_mirror, mirror, tag, key)
                        except Exception as exc:  # noqa: BLE001 - retry next hour without leaking registry details
                            log.warning("mirror tag cleanup failed (%s)", type(exc).__name__)
                            row.next_attempt = now + timedelta(hours=1)
        await session.commit()
    return removed
