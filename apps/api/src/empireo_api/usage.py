"""Internal usage measurements. No provider SDK or network calls."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.db import Brain, Project
from empireo_api.db.base import utcnow
from empireo_api.db.models import UsageEvent


async def record(
    session: AsyncSession,
    owner: UUID,
    name: str,
    quantity: int,
    external_id: str,
    details: dict[str, Any],
    *,
    at: datetime | None = None,
    dedupe: str | None = None,
) -> bool:
    """Idempotent even when two workers process the same notification."""
    if quantity < 0:
        raise ValueError("usage must be nonnegative")
    stmt = (
        insert(UsageEvent)
        .values(
            user_id=owner,
            name=name,
            quantity=quantity,
            external_id=external_id,
            details=details,
            occurred_at=at or utcnow(),
            dedupe=dedupe,
        )
        .on_conflict_do_nothing()
        .returning(UsageEvent.id)
    )
    return (await session.scalar(stmt)) is not None


async def record_pull(session: AsyncSession, repository: str, event: dict[str, Any]) -> bool:
    target = event["target"]
    digest = target.get("digest")
    size = target.get("size", target.get("length"))
    if not digest or type(size) is not int or size < 0 or size >= 2**63:
        return False
    result = (
        await session.execute(
            select(Brain.id, Brain.visibility, Project.owner_user_id)
            .join(Project, Project.id == Brain.project_id)
            .where(Brain.repository == repository, Brain.provider == "hosted")
        )
    ).first()
    if not result:
        return False
    brain_id, visibility, owner = result
    try:
        at = datetime.fromisoformat(event["timestamp"])
        if at.tzinfo is None:
            return False
        at = at.astimezone(UTC)
    except (ValueError, KeyError, TypeError):
        return False
    actor = (event.get("actor") or {}).get("name")
    bucket = int(at.timestamp()) // 600
    key = hashlib.sha256(json.dumps([repository, digest, actor, bucket]).encode()).hexdigest()
    return await record(
        session,
        owner,
        "registry.egress",
        size,
        "pull:" + event["id"],
        {
            "brain_id": str(brain_id),
            "digest": digest,
            "billable": visibility == "private",
            "unit": "authorized_bytes",
            "provider_cost_usd": None,
        },
        at=at,
        dedupe=key,
    )
