"""Projects: the web's grouping of brains, and who may push to them."""

from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from empireo_api.auth.deps import ApiUser as CurrentUser
from empireo_api.auth.deps import CurrentUser as SessionUser
from empireo_api.auth.deps import DbSession
from empireo_api.auth.deps import OptionalApiUser as OptionalUser
from empireo_api.brains.clients import RegistryRefused, host_of
from empireo_api.brains.indexer import IndexLockBusy, index_brain
from empireo_api.brains.removal import delete_project
from empireo_api.db import Brain, Project, ProjectMember, RegistryCredential, RepositoryName, User
from empireo_api.limits import require_private_room
from empireo_api.projects.schemas import (
    REPOSITORY_RE,
    BrainIn,
    BrainSummary,
    LinkIn,
    LinkOut,
    MemberIn,
    MemberOut,
    ProjectIn,
    ProjectOut,
    ProjectPatch,
)
from empireo_api.projects.service import (
    PROJECT_OPTIONS,
    brain_summary,
    project_out,
    require_owner,
    require_project,
    validate_slug,
)
from empireo_api.registries.hosts import canonical_host, hosted_registry, normalize_external_host
from empireo_api.registries.service import guard_host, probe_brain
from empireo_api.registries.ssrf import SsrfRejected
from empireo_api.registry_token.access import role_in
from empireo_api.settings import settings

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("/index")
async def project_index(
    user: CurrentUser, session: DbSession, limit: int = Query(20, ge=1, le=50), offset: int = Query(0, ge=0, le=100000)
) -> list[dict[str, str]]:
    """Page through project identifiers without loading their brain graphs."""
    member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    query = (
        select(User.handle.label("owner"), Project.slug)
        .join(Project, Project.owner_user_id == User.id)
        .where(or_(Project.owner_user_id == user.id, Project.id.in_(member_ids)))
        .order_by(User.handle, Project.slug)
        .limit(limit)
        .offset(offset)
    )
    return [dict(row) for row in (await session.execute(query)).mappings()]


@router.get("/{owner}/{slug}/brains")
async def brain_index(
    owner: str,
    slug: str,
    user: CurrentUser,
    session: DbSession,
    limit: int = Query(20, ge=1, le=50),
    offset: int = Query(0, ge=0, le=100000),
) -> list[dict[str, str]]:
    """Page through visible brain identifiers and default tags."""
    member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    query = (
        select(Brain.slug, Brain.visibility, Brain.default_tag)
        .join(Project, Project.id == Brain.project_id)
        .join(User, User.id == Project.owner_user_id)
        .where(
            User.handle == owner,
            Project.slug == slug,
            or_(Brain.visibility == "public", Project.owner_user_id == user.id, Project.id.in_(member_ids)),
        )
        .order_by(Brain.slug)
        .limit(limit)
        .offset(offset)
    )
    return [dict(row) for row in (await session.execute(query)).mappings()]


@router.get("", response_model=list[ProjectOut])
async def list_projects(user: CurrentUser, session: DbSession) -> list[ProjectOut]:
    """The caller's projects: owned, or joined as a member."""
    member_ids = select(ProjectMember.project_id).where(ProjectMember.user_id == user.id)
    rows = (
        await session.execute(
            select(Project)
            .where(or_(Project.owner_user_id == user.id, Project.id.in_(member_ids)))
            .options(*PROJECT_OPTIONS)
            .order_by(Project.created_at)
        )
    ).scalars()
    return [project_out(p, user) for p in rows]


@router.post("", response_model=ProjectOut, status_code=201)
async def create_project(body: ProjectIn, user: CurrentUser, session: DbSession) -> ProjectOut:
    if user.handle is None:
        raise HTTPException(409, {"code": "no_handle", "message": "choose a handle first"})
    slug = validate_slug(body.slug, "project")
    project = Project(owner_user_id=user.id, slug=slug, name=(body.name or slug).strip(), description=body.description)
    session.add(project)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, {"code": "project_exists", "message": "you already have a project with that slug"}
        ) from exc
    session.add(ProjectMember(project_id=project.id, user_id=user.id, role="owner"))
    await session.commit()
    project = (
        await session.execute(select(Project).where(Project.id == project.id).options(*PROJECT_OPTIONS))
    ).scalar_one()
    return project_out(project, user)


@router.get("/{owner}/{slug}", response_model=ProjectOut)
async def get_project(owner: str, slug: str, user: OptionalUser, session: DbSession) -> ProjectOut:
    project = await require_project(session, owner, slug, user)
    out = project_out(project, user)
    if out.role is None and not out.brains:
        # nothing public here: a stranger learns nothing, not even that the project exists
        raise HTTPException(404, {"code": "not_found", "message": "no such project"})
    return out


@router.patch("/{owner}/{slug}", response_model=ProjectOut)
async def patch_project(owner: str, slug: str, body: ProjectPatch, user: CurrentUser, session: DbSession) -> ProjectOut:
    project = await require_project(session, owner, slug, user, write=True)
    if body.name is not None:
        project.name = body.name.strip() or project.slug
    if body.description is not None:
        project.description = body.description
    await session.commit()
    return project_out(await require_project(session, owner, slug, user), user)


@router.delete("/{owner}/{slug}", status_code=204)
async def remove_project(owner: str, slug: str, user: SessionUser, session: DbSession) -> None:
    """Delete a project and its brains, for every member. The owner alone, signed in: an access token cannot."""
    project = await require_project(session, owner, slug, user)
    if role_in(project, user) is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such project"})
    require_owner(project, user, "only the owner deletes a project")
    await delete_project(session, project.id)


@router.post("/{owner}/{slug}/brains", response_model=BrainSummary, status_code=201)
async def create_brain(owner: str, slug: str, body: BrainIn, user: CurrentUser, session: DbSession) -> BrainSummary:
    project = await require_project(session, owner, slug, user, write=True)
    if body.visibility == "public":
        require_owner(project, user)
    brain_slug = validate_slug(body.slug, "brain")
    repository = f"{settings.registry_host}/{owner}/{slug}-{brain_slug}"
    brain = Brain(
        project_id=project.id,
        slug=brain_slug,
        description=body.description,
        visibility=body.visibility,
        repository=repository,
    )
    if any(b.slug == brain_slug for b in project.brains):
        raise HTTPException(409, {"code": "brain_exists", "message": "that brain already exists"})
    if body.visibility == "private":
        await require_private_room(session, project.owner_user_id)
    # The name is given out once, ever: another project may spell it too, and a brain that is gone left its tags there.
    session.add(RepositoryName(name=repository))
    session.add(brain)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409,
            {"code": "repository_taken", "message": f"{repository} already names another brain, or one that is gone"},
        ) from exc
    project = await require_project(session, owner, slug, user)
    return brain_summary(next(b for b in project.brains if b.slug == brain_slug), user, project)


@router.get("/{owner}/{slug}/members", response_model=list[MemberOut])
async def list_members(owner: str, slug: str, user: CurrentUser, session: DbSession) -> list[MemberOut]:
    project = await require_project(session, owner, slug, user)
    if project_out(project, user).role is None:
        raise HTTPException(404, {"code": "not_found", "message": "no such project"})
    users = {
        u.id: u
        for u in (
            await session.execute(select(User).where(User.id.in_([m.user_id for m in project.members])))
        ).scalars()
    }
    return [
        MemberOut(
            handle=users[m.user_id].handle or "",
            role=m.role,
            display_name=users[m.user_id].display_name,
            avatar_url=users[m.user_id].avatar_url,
        )
        for m in project.members
        if m.user_id in users
    ]


@router.post("/{owner}/{slug}/members", response_model=MemberOut, status_code=201)
async def add_member(owner: str, slug: str, body: MemberIn, user: CurrentUser, session: DbSession) -> MemberOut:
    project = await require_project(session, owner, slug, user)
    if project.owner_user_id != user.id:
        raise HTTPException(403, {"code": "forbidden", "message": "only the owner changes members"})
    target = (
        await session.execute(select(User).where(User.handle == body.handle.strip().lower()))
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(404, {"code": "no_user", "message": "no user with that handle"})
    if target.id == project.owner_user_id:
        raise HTTPException(409, {"code": "is_owner", "message": "the owner is already a member"})
    member = next((m for m in project.members if m.user_id == target.id), None)
    if member is None:
        member = ProjectMember(project_id=project.id, user_id=target.id, role=body.role)
        session.add(member)
    else:
        member.role = body.role
    await session.commit()
    return MemberOut(
        handle=target.handle or "", role=body.role, display_name=target.display_name, avatar_url=target.avatar_url
    )


@router.delete("/{owner}/{slug}/members/{handle}", status_code=204)
async def remove_member(owner: str, slug: str, handle: str, user: CurrentUser, session: DbSession) -> None:
    project = await require_project(session, owner, slug, user)
    if project.owner_user_id != user.id:
        raise HTTPException(403, {"code": "forbidden", "message": "only the owner changes members"})
    target = (await session.execute(select(User).where(User.handle == handle))).scalar_one_or_none()
    member = next((m for m in project.members if target and m.user_id == target.id), None)
    if member is None or member.role == "owner":
        raise HTTPException(404, {"code": "not_found", "message": "no such member"})
    await session.delete(member)
    await session.commit()


@router.post("/{owner}/{slug}/brains/link", response_model=LinkOut, status_code=201)
async def link_brain(
    owner: str, slug: str, body: LinkIn, request: Request, user: CurrentUser, session: DbSession
) -> LinkOut:
    """Register a brain that lives in a registry empireo does not operate. Read-only: pushes keep going where
    they go today; the page reads what is published there."""
    project = await require_project(session, owner, slug, user, write=True)
    if body.visibility == "public":
        require_owner(project, user)
    repository = body.repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/").strip()
    parts = repository.split("/")
    if len(parts) < 3 or any(not p for p in parts) or not REPOSITORY_RE.fullmatch(repository):
        raise HTTPException(422, {"code": "bad_repository", "message": "a repository is <host>/<namespace>/<name>"})
    host = canonical_host(host_of(repository))
    repository = f"{host}/{('/'.join(parts[1:]))}"
    if hosted_registry(host) or host == settings.registry_host:
        raise HTTPException(
            422, {"code": "hosted_host", "message": "that is the hosted registry: register a hosted brain instead"}
        )
    credential = None
    credential_id = None
    if body.credential_id is not None:
        credential = await session.get(RegistryCredential, body.credential_id)
        if credential is None or credential.user_id != user.id:
            raise HTTPException(404, {"code": "no_credential", "message": "no such credential of yours"})
    try:
        host = normalize_external_host(host)
        await guard_host(host)
    except SsrfRejected as exc:
        detail = {"code": exc.code, "message": exc.message}
        if exc.code == "host_not_allowed":
            detail["allowed"] = settings.external_registry_hosts
        raise HTTPException(422, detail) from exc
    brain_slug = validate_slug(body.slug or parts[-1], "brain")
    if credential is not None:
        if credential.host != host:
            raise HTTPException(
                422, {"code": "credential_host", "message": f"that credential is for {credential.host}, not {host}"}
            )
        credential_id = credential.id
    brain = Brain(
        project_id=project.id,
        slug=brain_slug,
        description=body.description,
        visibility=body.visibility,
        provider="external",
        repository=repository,
        default_tag=body.default_tag or "latest",
        external_credential_id=credential_id,
    )
    session.add(brain)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, {"code": "brain_exists", "message": "that brain or repository is already registered"}
        ) from exc
    await session.refresh(brain)
    brain_id = brain.id
    errors: dict[str, str] = {}
    try:
        await probe_brain(session, brain)
        await session.commit()
    except Exception:  # noqa: BLE001 - linking stands even if the capability probe cannot finish
        logging.getLogger("empireo.registries").info("capability probe failed while linking brain %s", brain_id)
        await session.rollback()
        brain = await session.get(Brain, brain_id)
        if brain is not None:
            brain.external_can_push = False
            await session.commit()
            await session.refresh(brain)
    repository = brain.repository
    try:
        result = await index_brain(
            session, brain, getattr(request.app.state, "token_signing_key", None), wait=False
        )
        errors = dict(result.errors)
    except IndexLockBusy:
        from empireo_api.jobs import queue_index

        await queue_index(repository, None)
        errors = {"index": "index_busy"}
    except RegistryRefused as exc:
        errors = {"access": str(exc)}
    except Exception as exc:  # noqa: BLE001 - the link stands; the index can be retried from the page
        errors = {"index": str(exc)[:300]}
    project = await require_project(session, owner, slug, user)
    return LinkOut(
        **brain_summary(next(b for b in project.brains if b.slug == brain_slug), user, project).model_dump(),
        index_errors=errors,
    )
