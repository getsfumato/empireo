"""Gates and hosted staging names for write-capable BYO brains."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from empireo_api.brains.reader import gateway
from empireo_api.db import Brain, Project
from empireo_api.limits import require_runtime_plan
from empireo_api.settings import DRAFT_SUFFIX, settings


def write_not_granted() -> HTTPException:
    return HTTPException(403, {"code": "EXTERNAL_WRITE_NOT_GRANTED"})


def hosted_staging_repository(project: Project, brain: Brain) -> str:
    """Empireo-hosted name used to review and stage drafts of an external brain.

    The released CLI only pulls repositories on the login registry, and only when the draft
    repository is that name plus `-draft`. The published brain stays in the user's registry.
    """
    handle = project.owner.handle
    if not handle:
        raise gateway.unavailable()
    return f"{settings.registry_host}/{handle}/{project.slug}-{brain.slug}"


def draft_name(project: Project, brain: Brain) -> str:
    if brain.provider == "hosted":
        return brain.repository + DRAFT_SUFFIX
    return hosted_staging_repository(project, brain) + DRAFT_SUFFIX


def review_repository(project: Project, brain: Brain) -> str:
    if brain.provider == "hosted":
        return brain.repository
    return hosted_staging_repository(project, brain)


def staging_of_draft(draft_repository: str | None) -> str | None:
    """The Empireo mirror that sits beside an external brain's draft repository."""
    if not draft_repository or not draft_repository.endswith(DRAFT_SUFFIX):
        return None
    if draft_repository.partition("/")[0] != settings.registry_host:
        return None
    return draft_repository[: -len(DRAFT_SUFFIX)]


async def require_write(session: AsyncSession, project: Project, brain: Brain) -> None:
    """BYO ingestion and publication. Hosted brains keep their existing gates."""
    if brain.provider != "external":
        return
    if not settings.external_runtime_enabled:
        raise gateway.unavailable()
    if not brain.external_can_push:
        raise write_not_granted()
    await require_runtime_plan(session, project.owner_user_id)


def storage_blocked(brain: Brain, full: bool) -> bool:
    """External brains, including their Empireo draft repository, take no hosted storage quota."""
    return brain.provider == "hosted" and full
