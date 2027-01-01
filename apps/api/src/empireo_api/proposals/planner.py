"""What a proposal would do to the target, computed on a workspace copy of the target's install.

The SDK's fetch writes the offered history (and its signatures) into a layout and its plan reads both
histories; neither touches the install other readers use, because each proposal gets its own copy. The plan,
the offered snapshot's authenticity (stance OFFERED: an unlisted key is attributable, not an impersonation) and a
summary the page can render are stored on the proposal. Nothing here merges: that is the maintainer's CLI.
"""

from __future__ import annotations

import asyncio
import logging
import shlex
import shutil
import tempfile
import time
import traceback
import uuid
from pathlib import Path
from typing import Any

from sqlalchemy import or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from empireo_api.brains.clients import (
    RegistryAccess,
    RegistryRefused,
    access_for,
    external_access,
    host_of,
    hosted_access,
)
from empireo_api.brains.reader.cache import ensure_install, get_install
from empireo_api.brains.reader.sdk import Reader
from empireo_api.brains.reader.service import open_service
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, Proposal, SessionLocal, User
from empireo_api.db.base import utcnow
from empireo_api.db.session import release_session
from empireo_api.locks import redis_client
from empireo_api.proposals.workspace import clone_install, install_digest_of, isolated_writes
from empireo_api.registries.hosts import host_is_allowed, hosted_registry
from empireo_api.registry_token.access import can_read, can_write
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings

log = logging.getLogger("empireo.proposals")


async def readable_source(session: AsyncSession, proposal: Proposal, user: User | None) -> bool:
    """Resolve against current membership, including linked private registries."""
    src = await session.scalar(
        select(Brain)
        .options(selectinload(Brain.project).selectinload(Project.members))
        .where(Brain.repository == proposal.source_repository)
        .execution_options(populate_existing=True)
    )
    if proposal.source_brain_id is None:
        return (
            proposal.external_at_open
            and host_is_allowed(host_of(proposal.source_repository))
            and not hosted_registry(host_of(proposal.source_repository))
        )
    return src is not None and src.id == proposal.source_brain_id and can_read(src, user, src.project)


async def _authorized(session: AsyncSession, proposal: Proposal) -> bool:
    user = await session.get(User, proposal.planning_user_id) if proposal.planning_user_id else None
    target = await session.get(
        Brain,
        proposal.target_brain_id,
        options=[selectinload(Brain.project).selectinload(Project.members)],
        populate_existing=True,
    )
    if user is None or target is None or not can_read(target, user, target.project):
        return False
    if user.id != proposal.opened_by and not can_write(target.project, user):
        return False
    return await readable_source(session, proposal, user)


async def source_access(session: AsyncSession, proposal: Proposal, key: SigningKey | None) -> RegistryAccess:
    """The source may be a hosted brain (read with the API's own token) or an external one (anonymous)."""
    repository = proposal.source_repository
    host = host_of(repository)
    if proposal.external_at_open:
        if hosted_registry(host) or not host_is_allowed(host):
            raise RegistryRefused("host_not_allowed", "invalid external registry")
        return external_access(repository)
    if host == settings.registry_host:
        if key is None:
            raise RegistryRefused("token_key_missing", "the registry token key is not configured")
        return hosted_access(repository, key)
    brain = await session.get(Brain, proposal.source_brain_id, populate_existing=True)
    if brain is None or brain.repository != repository:
        raise RegistryRefused("access_revoked", "source changed")
    return await access_for(session, brain, key)


def _summarize(plan: dict[str, Any], auth: dict[str, Any], titles: dict[str, str]) -> dict[str, Any]:
    def count(value: Any) -> int:
        # the SDK lists the block ids; the page wants how many
        return len(value) if isinstance(value, list | tuple | set | dict) else int(value or 0)

    modules = {
        kind: {
            "added_by_them": count(m.get("added_by_them")),
            "added_by_us": count(m.get("added_by_us")),
            "removed": count(m.get("removed")),
            "incoming": count(m.get("incoming")),
            "adopted": bool(m.get("adopted", False)),
        }
        for kind, m in (plan.get("modules") or {}).items()
    }
    verdicts = []
    counts: dict[str, int] = {}
    for v in (plan.get("incoming") or {}).get("verdicts") or []:
        counts[v.get("status", "?")] = counts.get(v.get("status", "?"), 0) + 1
        verdicts.append(
            {
                "block": v.get("block"),
                "memory_type": v.get("memory_type"),
                "status": v.get("status"),
                "issues": v.get("issues") or [],
                "conflicts_with": v.get("conflicts_with") or [],
                "missing_evidence": v.get("missing_evidence") or {},
                "title": titles.get(str(v.get("block"))),
            }
        )
    signatures = [
        {
            "key": s.get("key"),
            "subject": s.get("subject"),
            "claimed_scopes": s.get("claimed_scopes"),
            "outcome": s.get("outcome"),
        }
        for s in (auth.get("signatures") or [])
    ]
    return {
        "ancestor": plan.get("ancestor"),
        "theirs": plan.get("theirs"),
        "is_noop": plan.get("is_noop"),
        "is_clean": plan.get("is_clean"),
        "is_blocked": plan.get("is_blocked"),
        "collapsed": plan.get("collapsed"),
        "replayable": plan.get("replayable"),
        "modules": modules,
        "verdict_counts": counts,
        "verdicts": verdicts,
        "attribution": plan.get("attribution"),
        "excluded": plan.get("excluded"),
        "withdrawn": plan.get("withdrawn"),
        "cascaded": plan.get("cascaded"),
        "untransferred": plan.get("untransferred"),
        "offered": {
            "state": auth.get("state"),
            "integrity": auth.get("integrity"),
            "required_scopes": auth.get("required_scopes"),
            "findings": [f.get("kind") if isinstance(f, dict) else str(f) for f in (auth.get("findings") or [])],
            "signatures": signatures,
            "trust_root": auth.get("trust_root"),
        },
    }


def _planning_root() -> Path | None:
    root = settings.cache_dir / "planning"
    if root.is_symlink() or not root.is_dir():
        return None
    return root


def _discard_workspace(path: Path) -> None:
    import fcntl

    if path.is_symlink() or not path.is_dir():
        return
    lease = path / ".lease"
    # A workspace without a lease is still being created; leave it for the next sweep.
    if lease.is_symlink() or not lease.is_file():
        return
    try:
        with lease.open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            shutil.rmtree(path)
    except (BlockingIOError, FileNotFoundError):
        return


def sweep_abandoned_plans() -> None:
    """Sweep only expired, unlocked workspaces inside the worker-owned directory."""
    root = _planning_root()
    if root is None:
        return
    for path in root.glob("empireo-plan-*"):
        if path.is_symlink() or not path.is_dir():
            continue
        lease = path / ".lease"
        if lease.is_symlink() or not lease.is_file() or time.time() - lease.stat().st_mtime < 86400:
            continue
        _discard_workspace(path)


def discard_idle_plan_workspaces() -> None:
    """Drop unlocked planning workspaces. The worker calls this after a plan finishes."""
    root = _planning_root()
    if root is None:
        return
    for path in root.glob("empireo-plan-*"):
        if path.is_symlink() or not path.is_dir():
            continue
        _discard_workspace(path)


def _isolated_plan(install_path: Path, source: RegistryAccess, tag: str) -> dict[str, Any]:
    import fcntl

    root = settings.cache_dir / "planning"
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if root.is_symlink():
        raise ValueError("invalid planning directory")
    with tempfile.TemporaryDirectory(dir=root, prefix="empireo-plan-") as scratch:
        workspace = Path(scratch) / "layout"
        digest = install_digest_of(install_path)
        if digest is not None:
            (Path(scratch) / ".install").write_text(digest, encoding="utf-8")
        with (Path(scratch) / ".lease").open("xb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            clone_install(install_path, workspace)
            with isolated_writes(workspace, install_path):
                return _plan_blocking(workspace, source, tag)


async def proposal_budget_allowed(user_id: Any) -> bool | None:
    """True when this user may open or re-plan. None means the limiter store is unavailable."""
    try:
        client = await redis_client()
        key = f"empireo:proposal:open:{user_id}"
        count = await client.incr(key)
        if count == 1:
            await client.expire(key, 60)
        return int(count) <= settings.proposal_open_max_per_minute
    except Exception:
        return None


def _plan_blocking(workspace: Path, source: RegistryAccess, tag: str) -> dict[str, Any]:
    service = open_service(workspace, projection=False)
    brain = service.brain
    fetched = asyncio.run(brain.fetch(source.client, source.repository, tag))
    theirs = str(fetched.digest)
    if fetched.digest in brain.reachable_history():
        return {"theirs": theirs, "contained": True}
    decision = brain.plan_reconcile(fetched.digest)
    plan = decision.model_dump(mode="json")
    plan["excluded"] = {k.value: list(map(str, v)) for k, v in decision.excluded.items()}
    plan.update(theirs=theirs, is_clean=decision.is_clean, is_blocked=decision.is_blocked, is_noop=decision.is_noop)
    offered = type(brain)(brain.store, actor=brain.actor, snapshot=fetched.snapshot, policy=brain.policy)
    auth = service.auth_status(offered=fetched.digest, integrity=offered.verify())
    titles: dict[str, str] = {}
    for v in (plan.get("incoming") or {}).get("verdicts") or []:
        block = str(v.get("block"))
        try:
            payload = Reader(offered).resolve(block)["payload"]
        except Exception:  # noqa: BLE001 - a title is a nicety
            continue
        for key in ("label", "title", "name", "statement", "record_type"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                titles[block] = value if len(value) <= 160 else value[:157] + "…"
                break
    return {"theirs": theirs, "contained": False, "plan": plan, "auth": auth, "summary": _summarize(plan, auth, titles)}


async def _claim_attempt(session: AsyncSession, proposal: Proposal) -> uuid.UUID | None:
    """Use the attempt claimed when planning started, or claim one for a legacy planning row."""
    if proposal.plan_attempt is not None:
        return proposal.plan_attempt
    attempt = uuid.uuid4()
    claimed = await session.execute(
        update(Proposal)
        .where(Proposal.id == proposal.id, Proposal.state == "planning", Proposal.plan_attempt.is_(None))
        .values(plan_attempt=attempt, updated_at=utcnow())
    )
    await session.commit()
    await session.refresh(proposal)
    if claimed.rowcount == 1:
        return attempt
    if proposal.state != "planning":
        return None
    return proposal.plan_attempt


async def _commit_attempt(
    session: AsyncSession,
    proposal: Proposal,
    attempt: uuid.UUID,
    requester: uuid.UUID | None,
    **values: Any,
) -> bool:
    """Write only while this attempt still owns the planning row. Zero rows means discard the result."""
    requester_ok = (
        Proposal.planning_user_id.is_(None)
        if requester is None
        else or_(Proposal.planning_user_id == requester, Proposal.planning_user_id.is_(None))
    )
    written = await session.execute(
        update(Proposal)
        .where(
            Proposal.id == proposal.id,
            Proposal.state == "planning",
            Proposal.plan_attempt == attempt,
            requester_ok,
        )
        .values(updated_at=utcnow(), **values)
    )
    await session.commit()
    await session.refresh(proposal)
    if written.rowcount == 1:
        return True
    discard_idle_plan_workspaces()
    return False


async def plan_proposal(session: AsyncSession, proposal: Proposal, key: SigningKey | None) -> Proposal:
    """Blocking work in a thread; the proposal row carries the outcome. The worker serializes plans."""
    await session.refresh(proposal)
    if proposal.state != "planning":
        return proposal
    requester = proposal.planning_user_id
    attempt = await _claim_attempt(session, proposal)
    if attempt is None:
        return proposal

    async def still_current() -> bool:
        # Close and replan can race a worker even when job execution is serialized.
        await session.refresh(proposal)
        return (
            proposal.state == "planning"
            and proposal.plan_attempt == attempt
            and proposal.planning_user_id in (requester, None)
        )

    async def fail(code: str = "access_revoked", message: str = "proposal access changed") -> Proposal:
        if not await still_current():
            discard_idle_plan_workspaces()
            return proposal
        if code != "access_revoked" and not await _authorized(session, proposal):
            code, message = "access_revoked", "proposal access changed"
        await _commit_attempt(
            session, proposal, attempt, requester, state="failed", error={"code": code, "message": message}
        )
        return proposal

    if not await _authorized(session, proposal):
        return await fail()
    brain = await session.get(
        Brain, proposal.target_brain_id, options=[selectinload(Brain.heads)], populate_existing=True
    )
    head = (
        next((h for h in brain.heads if h.branch == proposal.target_branch or h.tag == proposal.target_branch), None)
        if brain
        else None
    )
    if brain is None or head is None:
        return await fail("no_target_head", "the target branch has nothing published")
    # Authorization refreshes the identity map, including the mutable BrainHead row.
    tag, manifest, snapshot = head.tag, head.manifest_digest, head.snapshot_digest
    initial = await ensure_install(session, brain, tag, manifest, key)
    install: BrainInstall | None = initial
    install_state = initial.state
    install_path = getattr(initial, "path", None)
    install_error = getattr(initial, "error", None)
    proposal_id, source_tag = proposal.id, proposal.source_tag
    if install_state != "ready":
        from empireo_api.jobs import run_install

        await release_session(session)
        await run_install(manifest)
        if not await still_current():
            discard_idle_plan_workspaces()
            return proposal
        if not await _authorized(session, proposal):
            return await fail()
        install = await get_install(session, manifest)
        if install is not None:
            await session.refresh(install)
            install_state, install_path, install_error = install.state, install.path, install.error
        else:
            install_state, install_path, install_error = None, None, None
    if install_state != "ready":
        if install_state == "installing":
            from empireo_api.jobs import queue_plan

            await queue_plan(str(proposal_id), defer_by=5)
            return proposal
        message = (install_error or {}).get("message", "the target could not be installed") if install_error else (
            "the target could not be installed" if install_state else "no install"
        )
        return await fail("target_not_installed", message)
    try:
        source = await source_access(session, proposal, key)
    except RegistryRefused as exc:
        return await fail(exc.code, str(exc))
    if not await _authorized(session, proposal):
        return await fail()
    await release_session(session)
    try:
        from empireo_api.locks import hold_lease

        async with hold_lease(manifest):
            outcome = await asyncio.to_thread(_isolated_plan, Path(install_path), source, source_tag)
    except Exception as exc:  # noqa: BLE001
        frames = [(Path(f.filename).name, f.name, f.lineno) for f in traceback.extract_tb(exc.__traceback__)]
        log.warning("planning proposal %s failed (%s) at %s", proposal_id, type(exc).__name__, frames)
        return await fail("plan_failed", "planning failed")
    if not await still_current():
        discard_idle_plan_workspaces()
        return proposal
    if not await _authorized(session, proposal):
        return await fail()
    current = (
        await session.execute(
            select(BrainHead.tag, BrainHead.manifest_digest, BrainHead.snapshot_digest)
            .where(
                BrainHead.brain_id == proposal.target_brain_id,
                (BrainHead.branch == proposal.target_branch) | (BrainHead.tag == proposal.target_branch),
            )
            .order_by(BrainHead.tag)
            .limit(1)
            .with_for_update()
        )
    ).first()
    if current != (tag, manifest, snapshot):
        from empireo_api.jobs import queue_plan

        if await still_current():
            await session.commit()
            await queue_plan(str(proposal.id), defer_by=5)
        else:
            discard_idle_plan_workspaces()
        return proposal
    values: dict[str, Any] = {
        "source_snapshot_digest": outcome["theirs"],
        "target_head_digest_at_plan": snapshot,
        "error": None,
        "planned_at": utcnow(),
    }
    if outcome["contained"]:
        values.update(state="merged", merged_snapshot_digest=snapshot, closed_at=utcnow())
    else:
        values.update(
            plan=outcome["plan"],
            authenticity=outcome["auth"],
            plan_summary=outcome["summary"],
            ancestor_digest=outcome["summary"].get("ancestor"),
            state="blocked" if outcome["summary"].get("is_blocked") else "planned",
        )
    await _commit_attempt(session, proposal, attempt, requester, **values)
    return proposal


async def plan_in_background(proposal_id: Any, key: SigningKey | None) -> None:
    async with SessionLocal() as session:
        proposal = await session.get(Proposal, proposal_id)
        if proposal is None:
            return
        try:
            await plan_proposal(session, proposal, key)
        except Exception:  # noqa: BLE001
            log.exception("proposal %s", proposal_id)


async def schedule_plan(proposal: Proposal) -> None:
    """Enqueue the plan. The worker loads the signing key itself."""
    from empireo_api.jobs import queue_plan

    await queue_plan(str(proposal.id))


def plain_title(title: str) -> str:
    """A proposal title as words any shell takes literally inside the reason. Titles are chosen by whoever opens the
    proposal, and the commands are pasted into POSIX shells, cmd.exe or PowerShell, whose quoting rules differ: only
    letters, digits, spaces and . , : # _ - ( ) are kept (anything else becomes a space), and shlex.join still quotes
    the reason as one argument."""
    kept = "".join(c if c.isalnum() or c in " .,:#_-()" else " " for c in title)
    return " ".join(kept.split())


def merge_commands(proposal: Proposal, brain_slug: str) -> str:
    theirs = proposal.source_snapshot_digest or "<offered snapshot>"
    cli = ["vitruvio", "--brain", brain_slug]
    reason = f"PR #{proposal.number}: {plain_title(proposal.title)}"
    commands = [
        [*cli, "dist", "fetch", proposal.source_repository, "--tag", proposal.source_tag, "--no-reconcile"],
        [*cli, "reconcile", "plan", theirs],
        [*cli, "reconcile", "merge", theirs, "--reason", reason],
        [*cli, "dist", "push"],
    ]
    return "\n".join(shlex.join(command) for command in commands)


async def mark_merged(session: AsyncSession, brain: Brain, snapshots: set[str], head_digest: str) -> int:
    """Called by the indexer after a push: every open proposal whose offered snapshot the new history contains."""
    rows = (
        await session.execute(
            select(Proposal).where(
                Proposal.target_brain_id == brain.id, Proposal.state.in_(("open", "planning", "planned", "blocked"))
            )
        )
    ).scalars()
    n = 0
    for p in rows:
        if p.source_snapshot_digest and p.source_snapshot_digest in snapshots:
            p.state = "merged"
            p.merged_snapshot_digest = head_digest
            p.closed_at = utcnow()
            n += 1
    if n:
        await session.commit()
    return n
