"""/b/{owner}/{project}/{brain}/proposals: knowledge pull requests."""

from __future__ import annotations

import re
from ipaddress import IPv6Address
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import defer, selectinload

from empireo_api.auth.deps import CurrentUser, DbSession, OptionalUser
from empireo_api.brains.clients import host_of
from empireo_api.db import Brain, Project, Proposal, User
from empireo_api.projects.service import require_brain
from empireo_api.proposals.planner import merge_commands, proposal_budget_allowed, readable_source, schedule_plan
from empireo_api.proposals.schemas import ProposalDetail, ProposalIn, ProposalOut, ProposalState
from empireo_api.registry_token.access import can_read, can_write
from empireo_api.settings import settings
from empireo_api.users.handles import HANDLE_RE

router = APIRouter(prefix="/b/{owner}/{project}/{brain}/proposals", tags=["proposals"])


def _valid_registry_host(host: str) -> bool:
    if not host.startswith("["):
        return re.fullmatch(r"[a-z0-9.-]+(?::[0-9]+)?", host) is not None
    literal = re.fullmatch(r"\[([a-f0-9:]+)\](?::[0-9]+)?", host)
    if literal is None:
        return False
    try:
        IPv6Address(literal[1])
    except ValueError:
        return False
    return True


async def _out(session, p: Proposal) -> ProposalOut:
    handle = None
    if p.opened_by:
        handle = (await session.execute(select(User.handle).where(User.id == p.opened_by))).scalar_one_or_none()
    return ProposalOut(
        id=p.id,
        number=p.number,
        title=p.title,
        body=p.body,
        state=p.state,
        target_branch=p.target_branch,
        source_repository=p.source_repository,
        source_tag=p.source_tag,
        source_snapshot_digest=p.source_snapshot_digest,
        target_head_digest_at_plan=p.target_head_digest_at_plan,
        ancestor_digest=p.ancestor_digest,
        plan_summary=p.plan_summary,
        authenticity=p.authenticity,
        error=p.error,
        opened_by=handle,
        created_at=p.created_at,
        planned_at=p.planned_at,
        closed_at=p.closed_at,
        merged_snapshot_digest=p.merged_snapshot_digest,
    )


async def _load(session, brain_row: Brain, number: int, user: User | None, *, options=()) -> Proposal:
    p = (
        await session.execute(
            select(Proposal)
            .where(Proposal.target_brain_id == brain_row.id, Proposal.number == number)
            .options(*options)
        )
    ).scalar_one_or_none()
    if p is None or not await readable_source(session, p, user):
        raise HTTPException(404, {"code": "not_found", "message": "no such proposal"})
    return p


@router.get("", response_model=list[ProposalOut])
async def list_proposals(
    owner: str, project: str, brain: str, user: OptionalUser, session: DbSession, state: str | None = None
) -> list[ProposalOut]:
    _, row = await require_brain(session, owner, project, brain, user)
    q = select(Proposal).where(Proposal.target_brain_id == row.id).order_by(Proposal.number.desc())
    if state:
        q = q.where(Proposal.state.in_(state.split(",")))
    return [
        await _out(session, p) for p in (await session.execute(q)).scalars() if await readable_source(session, p, user)
    ]


@router.post("", response_model=ProposalOut, status_code=201)
async def open_proposal(
    owner: str, project: str, brain: str, body: ProposalIn, request: Request, user: CurrentUser, session: DbSession
) -> ProposalOut:
    _, row = await require_brain(session, owner, project, brain, user)
    await _require_proposal_budget(user)
    source = body.source_repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/")
    host_part, *parts = source.split("/")
    if (
        len(parts) < 2
        or not _valid_registry_host(host_part)
        or len("/".join(parts)) > 255
        or any(not HANDLE_RE.fullmatch(part) for part in parts)
    ):
        raise HTTPException(422, {"code": "bad_repository", "message": "a repository is <host>/<namespace>/<name>"})
    if source == row.repository and body.source_tag == row.default_tag:
        raise HTTPException(422, {"code": "same_head", "message": "the source is the target's own head"})
    host = host_of(source)
    src = await session.scalar(
        select(Brain)
        .options(selectinload(Brain.project).selectinload(Project.members))
        .where(Brain.repository == source)
    )
    if (src is None and host == settings.registry_host) or (src is not None and not can_read(src, user, src.project)):
        raise HTTPException(404, {"code": "no_source", "message": "no readable brain at that repository"})
    from empireo_api.registries.hosts import host_is_allowed, hosted_registry

    if not hosted_registry(host) and host != settings.registry_host and not host_is_allowed(host):
        raise HTTPException(422, {"code": "host_not_allowed", "message": f"{host} is not an allowed registry"})
    number = (
        await session.execute(
            select(func.coalesce(func.max(Proposal.number), 0)).where(Proposal.target_brain_id == row.id)
        )
    ).scalar_one() + 1
    p = Proposal(
        number=number,
        target_brain_id=row.id,
        target_branch=body.target_branch.strip(),
        title=body.title.strip(),
        body=body.body,
        source_repository=source,
        source_tag=body.source_tag.strip(),
        state="planning",
        opened_by=user.id,
        planning_user_id=user.id,
        plan_attempt=uuid4(),
        external_at_open=src is None,
        source_brain_id=src.id if src else None,
    )
    session.add(p)
    await session.commit()
    await session.refresh(p)
    await schedule_plan(p)
    return await _out(session, p)


@router.get("/{number}", response_model=ProposalDetail)
async def get_proposal(
    owner: str, project: str, brain: str, number: int, user: OptionalUser, session: DbSession
) -> ProposalDetail:
    project_row, row = await require_brain(session, owner, project, brain, user)
    p = await _load(session, row, number, user)
    base = await _out(session, p)
    return ProposalDetail(
        **base.model_dump(),
        plan=p.plan,
        merge_commands=merge_commands(p, row.slug),
        can_act=p.state not in FINISHED and _may_act(project_row, p, user),
    )


@router.get("/{number}/state", response_model=ProposalState)
async def get_proposal_state(
    owner: str, project: str, brain: str, number: int, user: OptionalUser, session: DbSession
) -> ProposalState:
    """The state alone, for a page waiting on a plan: the plan itself can be large and is read once it is done."""
    _, row = await require_brain(session, owner, project, brain, user)
    p = await _load(session, row, number, user, options=[defer(Proposal.plan)])
    return ProposalState(state=p.state)


# a finished proposal takes no more actions: re-plan answers 409 on both, close on a merged one
FINISHED = frozenset({"merged", "closed"})


async def _require_proposal_budget(user: User) -> None:
    allowed = await proposal_budget_allowed(user.id)
    if allowed is None:
        raise HTTPException(503, {"code": "rate_limit_unavailable", "message": "proposal planning is unavailable"})
    if not allowed:
        raise HTTPException(429, {"code": "rate_limited", "message": "too many proposals opened"})


def _may_act(project_row: Project, p: Proposal, user: User | None) -> bool:
    """Re-plan and close belong to the proposal's opener and to the target's writers."""
    return user is not None and (p.opened_by == user.id or can_write(project_row, user))


@router.post("/{number}/plan", response_model=ProposalOut, status_code=202)
async def replan(
    owner: str, project: str, brain: str, number: int, request: Request, user: CurrentUser, session: DbSession
) -> ProposalOut:
    project_row, row = await require_brain(session, owner, project, brain, user)
    p = await _load(session, row, number, user)
    if not _may_act(project_row, p, user):
        raise HTTPException(403, {"code": "forbidden", "message": "only the opener or a maintainer re-plans"})
    if p.state in ("merged", "closed"):
        raise HTTPException(409, {"code": "finished", "message": f"the proposal is {p.state}"})
    await _require_proposal_budget(user)
    p.planning_user_id = user.id
    p.state = "planning"
    p.plan_attempt = uuid4()
    p.error = None
    await session.commit()
    await schedule_plan(p)
    return await _out(session, p)


@router.post("/{number}/close", response_model=ProposalOut)
async def close_proposal(
    owner: str, project: str, brain: str, number: int, user: CurrentUser, session: DbSession
) -> ProposalOut:
    project_row, row = await require_brain(session, owner, project, brain, user)
    p = await _load(session, row, number, user)
    if not _may_act(project_row, p, user):
        raise HTTPException(403, {"code": "forbidden", "message": "only the opener or a maintainer closes"})
    if p.state == "merged":
        raise HTTPException(409, {"code": "finished", "message": "the proposal is merged"})
    from empireo_api.db.base import utcnow

    p.state = "closed"
    p.closed_at = utcnow()
    await session.commit()
    return await _out(session, p)
