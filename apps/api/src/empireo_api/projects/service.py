"""Lookups and presenters shared by the projects and brains routers."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import contains_eager, selectinload

from empireo_api.db import Brain, BrainHead, Project, User
from empireo_api.projects.schemas import BrainSummary, HeadOut, ProjectOut
from empireo_api.registry_token.access import can_read, role_in
from empireo_api.users.handles import HANDLE_RE

PROJECT_OPTIONS = (
    selectinload(Project.owner),
    selectinload(Project.members),
    selectinload(Project.brains).selectinload(Brain.heads),
)


def validate_slug(slug: str, what: str) -> str:
    candidate = slug.strip().lower()
    if not (1 <= len(candidate) <= 100) or not HANDLE_RE.match(candidate):
        raise HTTPException(
            422,
            {"code": "invalid_slug", "message": f"a {what} slug uses lowercase letters, digits and single separators"},
        )
    return candidate


async def load_project(session: AsyncSession, owner: str, slug: str) -> Project | None:
    return (
        await session.execute(
            select(Project)
            .join(User, User.id == Project.owner_user_id)
            .where(User.handle == owner, Project.slug == slug)
            .options(*PROJECT_OPTIONS)
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()


async def require_project(
    session: AsyncSession, owner: str, slug: str, user: User | None, *, write: bool = False
) -> Project:
    project = await load_project(session, owner, slug)
    if project is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such project"})
    role = role_in(project, user)
    if write and role not in ("owner", "maintainer"):
        raise HTTPException(403 if user else 401, {"code": "forbidden", "message": "you cannot change this project"})
    return project


async def require_brain(
    session: AsyncSession,
    owner: str,
    project_slug: str,
    slug: str,
    user: User | None,
    *,
    write: bool = False,
    single_head: bool = False,
    tag: str | None = None,
) -> tuple[Project, Brain]:
    project = await session.scalar(
        select(Project)
        .join(User, User.id == Project.owner_user_id)
        .where(User.handle == owner, Project.slug == project_slug)
        .options(selectinload(Project.members), selectinload(Project.owner))
        .execution_options(populate_existing=True)
    )
    if project is None:
        # as for a private brain below: a stranger does not learn whether the project exists
        raise HTTPException(404, {"code": "not_found", "message": "no such brain"})
    if write and role_in(project, user) not in ("owner", "maintainer"):
        raise HTTPException(403 if user else 401, {"code": "forbidden", "message": "you cannot change this project"})
    statement = select(Brain).where(Brain.project_id == project.id, Brain.slug == slug)
    if single_head:
        statement = statement.outerjoin(
            BrainHead,
            (BrainHead.brain_id == Brain.id) & (BrainHead.tag == (tag or Brain.default_tag)),
        ).options(contains_eager(Brain.heads))
    else:
        statement = statement.options(selectinload(Brain.heads))
    brain = await session.scalar(statement.execution_options(populate_existing=True))
    if brain is None or not can_read(brain, user, project):
        # a private brain is indistinguishable from a missing one for a stranger
        raise HTTPException(404, {"code": "not_found", "message": "no such brain"})
    return project, brain


def head_out(brain: Brain, tag: str | None = None):
    wanted = tag or brain.default_tag
    head = next((h for h in brain.heads if h.tag == wanted), None)
    if head is None:
        return None
    return HeadOut(
        tag=head.tag,
        branch=head.branch,
        manifest_digest=head.manifest_digest,
        snapshot_digest=head.snapshot_digest,
        protocol_version=head.protocol_version,
        trust_root_digest=head.trust_root_digest,
        module_summary=head.module_summary or {},
        history_count=head.history_count,
        authenticity=head.authenticity,
        signers=head.signers or [],
        resolved_at=head.resolved_at,
    )


def brain_summary(brain: Brain, user: User | None = None, project: Project | None = None) -> BrainSummary:
    member = role_in(project, user) is not None if project is not None else False
    linked = member and brain.provider == "external"
    return BrainSummary(
        id=brain.id,
        slug=brain.slug,
        description=brain.description,
        visibility=brain.visibility,
        provider=brain.provider,
        repository=brain.repository,
        default_tag=brain.default_tag,
        credential_id=brain.external_credential_id,
        created_at=brain.created_at,
        head=head_out(brain),
        external_can_push=brain.external_can_push if linked else False,
        last_synced_at=brain.last_synced_at if linked else None,
        sync_error_code=brain.sync_error_code if linked else None,
    )


def project_out(project: Project, user: User | None) -> ProjectOut:
    return ProjectOut(
        id=project.id,
        owner=project.owner.handle or "",
        slug=project.slug,
        name=project.name,
        description=project.description,
        created_at=project.created_at,
        role=role_in(project, user),
        brains=[brain_summary(b, user, project) for b in project.brains if can_read(b, user, project)],
    )


def require_owner(project: Project, user: User, message: str = "only the owner changes visibility") -> None:
    if project.owner_user_id != user.id:
        raise HTTPException(403, {"code": "forbidden", "message": message})
