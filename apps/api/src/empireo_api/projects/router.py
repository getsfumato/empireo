"""Projects: the web's grouping of brains, and who may push to them."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from empireo_api.auth.deps import ApiUser as CurrentUser
from empireo_api.auth.deps import DbSession
from empireo_api.auth.deps import OptionalApiUser as OptionalUser
from empireo_api.brains.clients import RegistryRefused, host_of
from empireo_api.brains.indexer import index_brain
from empireo_api.db import Brain, Project, ProjectMember, RegistryCredential, User
from empireo_api.projects.schemas import (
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
from empireo_api.projects.service import PROJECT_OPTIONS, brain_summary, project_out, require_project, validate_slug
from empireo_api.settings import settings

router = APIRouter(prefix="/projects", tags=["projects"])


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


@router.post("/{owner}/{slug}/brains", response_model=BrainSummary, status_code=201)
async def create_brain(owner: str, slug: str, body: BrainIn, user: CurrentUser, session: DbSession) -> BrainSummary:
    project = await require_project(session, owner, slug, user, write=True)
    if body.visibility == "public" and project.owner_user_id != user.id:
        raise HTTPException(403, {"code": "forbidden", "message": "only the owner can make a brain public"})
    brain_slug = validate_slug(body.slug, "brain")
    repository = f"{settings.registry_host}/{owner}/{slug}-{brain_slug}"
    brain = Brain(
        project_id=project.id,
        slug=brain_slug,
        description=body.description,
        visibility=body.visibility,
        repository=repository,
    )
    session.add(brain)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise HTTPException(
            409, {"code": "brain_exists", "message": "that brain or repository already exists"}
        ) from exc
    project = await require_project(session, owner, slug, user)
    return brain_summary(next(b for b in project.brains if b.slug == brain_slug))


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
    if body.visibility == "public" and project.owner_user_id != user.id:
        raise HTTPException(403, {"code": "forbidden", "message": "only the owner can make a brain public"})
    repository = body.repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/")
    parts = repository.split("/")
    if len(parts) < 3 or any(not p for p in parts):
        raise HTTPException(422, {"code": "bad_repository", "message": "a repository is <host>/<namespace>/<name>"})
    host = host_of(repository)
    if host == settings.registry_host:
        raise HTTPException(
            422, {"code": "hosted_host", "message": "that is the hosted registry: register a hosted brain instead"}
        )
    if host not in settings.external_registry_hosts:
        raise HTTPException(
            422,
            {
                "code": "host_not_allowed",
                "message": f"{host} is not an allowed external registry",
                "allowed": settings.external_registry_hosts,
            },
        )
    brain_slug = validate_slug(body.slug or parts[-1], "brain")
    credential_id = None
    if body.credential_id is not None:
        credential = await session.get(RegistryCredential, body.credential_id)
        if credential is None or credential.user_id != user.id:
            raise HTTPException(404, {"code": "no_credential", "message": "no such credential of yours"})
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
    errors: dict[str, str] = {}
    try:
        result = await index_brain(session, brain, getattr(request.app.state, "token_signing_key", None))
        errors = dict(result.errors)
    except RegistryRefused as exc:
        errors = {"access": str(exc)}
    except Exception as exc:  # noqa: BLE001 - the link stands; the index can be retried from the page
        errors = {"index": str(exc)[:300]}
    project = await require_project(session, owner, slug, user)
    return LinkOut(
        **brain_summary(next(b for b in project.brains if b.slug == brain_slug)).model_dump(), index_errors=errors
    )
