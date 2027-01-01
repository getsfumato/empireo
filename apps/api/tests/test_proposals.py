from __future__ import annotations

import asyncio

import pytest
from empireo_api.brains.indexer import apply_index
from empireo_api.db import Brain, Proposal
from empireo_api.proposals import planner
from empireo_api.proposals import router as proposals_router
from empireo_api.settings import settings
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from tests.test_index import HEAD, result
from tests.test_projects import onboard

real_plan = planner.plan_proposal
OFFERED = "sha256:" + "08" * 32


@pytest.fixture
async def world(client, auth, session_factory, monkeypatch):
    """alice's public brain with a head; bob's public brain is the source. Planning is faked."""
    alice = await onboard(client, auth, "alice")
    bob = await onboard(client, auth, "bob")
    carol = await onboard(client, auth, "carol")
    for who, h in (("alice", alice), ("bob", bob)):
        await client.post("/api/projects", json={"slug": "facultad"}, headers=h)
        await client.post(
            f"/api/projects/{who}/facultad/brains", json={"slug": "simulacion", "visibility": "public"}, headers=h
        )
    async with session_factory() as session:
        for b in (await session.execute(select(Brain))).scalars():
            await apply_index(session, b, result())
    planned: list[str] = []

    async def fake_plan(session, proposal, key):
        planned.append(str(proposal.id))
        proposal.state = "planned"
        proposal.source_snapshot_digest = OFFERED
        proposal.ancestor_digest = HEAD
        proposal.target_head_digest_at_plan = HEAD
        proposal.plan_summary = {
            "ancestor": HEAD,
            "is_clean": True,
            "is_blocked": False,
            "modules": {
                "semantic": {"added_by_them": 4, "added_by_us": 0, "removed": 0, "incoming": 4, "adopted": False}
            },
            "verdict_counts": {"validated": 4},
            "verdicts": [],
            "offered": {"state": "unsigned", "integrity": True, "findings": [], "signatures": []},
        }
        await session.commit()
        return proposal

    background: list[asyncio.Task] = []

    async def schedule(proposal):
        background.append(asyncio.create_task(planner.plan_in_background(proposal.id, None)))

    monkeypatch.setattr(planner, "plan_proposal", fake_plan)
    monkeypatch.setattr(planner, "schedule_plan", schedule)
    # The router binds the name at import, so the request path has to see the same stand-in.
    monkeypatch.setattr(proposals_router, "schedule_plan", schedule)
    monkeypatch.setattr(planner, "SessionLocal", session_factory)  # background work must see the test database
    return {"alice": alice, "bob": bob, "carol": carol, "planned": planned, "background": background}


async def drain(world):
    for task in list(world["background"]):
        await task


async def test_opening_proposals_is_limited_per_user(client, world, monkeypatch):
    """A signed-in reader cannot fill the disk by opening proposals without bound."""
    from empireo_api.locks import redis_client, reset_client

    monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/15")
    reset_client()
    redis = await redis_client()
    await redis.flushdb()
    bob, carol = world["bob"], world["carol"]
    base = "/api/b/alice/facultad/simulacion/proposals"
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    try:
        opened = 0
        last = None
        for i in range(32):
            last = await client.post(base, json={"title": f"proposal {i}", "source_repository": src}, headers=bob)
            if last.status_code == 201:
                opened += 1
                continue
            break
        assert opened >= 1
        assert last is not None and last.status_code == 429
        assert last.json()["detail"]["code"] == "rate_limited"
        other = await client.post(base, json={"title": "carol still can", "source_repository": src}, headers=carol)
        assert other.status_code == 201
        replan = await client.post(f"{base}/1/plan", headers=bob)
        assert replan.status_code == 429
    finally:
        await redis.flushdb()
        reset_client()


async def test_open_plan_and_close(client, world):
    bob, carol = world["bob"], world["carol"]
    base = "/api/b/alice/facultad/simulacion/proposals"
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    assert (await client.post(base, json={"title": "x", "source_repository": src})).status_code == 401
    assert (await client.post(base, json={"title": "x", "source_repository": "nope"}, headers=bob)).status_code == 422
    assert (
        await client.post(
            base, json={"title": "x", "source_repository": f"{settings.registry_host}/zed/none"}, headers=bob
        )
    ).status_code == 404
    assert (
        await client.post(base, json={"title": "x", "source_repository": "evil.example/a/b"}, headers=bob)
    ).status_code == 422
    assert (
        await client.post(
            base,
            json={"title": "x", "source_repository": f"{settings.registry_host}/alice/facultad-simulacion"},
            headers=bob,
        )
    ).status_code == 422
    r = await client.post(
        base,
        json={"title": "Apuntes del 8 de septiembre", "body": "clase de colas", "source_repository": src},
        headers=bob,
    )
    assert r.status_code == 201, r.text
    assert r.json()["number"] == 1 and r.json()["state"] == "planning" and r.json()["opened_by"] == "bob"
    await drain(world)
    assert world["planned"]
    detail = (await client.get(f"{base}/1")).json()
    assert detail["state"] == "planned" and detail["plan_summary"]["modules"]["semantic"]["added_by_them"] == 4
    assert "reconcile merge sha256:" in detail["merge_commands"] and "--brain simulacion" in detail["merge_commands"]
    # a page waiting on the plan asks for the state alone
    assert (await client.get(f"{base}/1/state")).json() == {"state": "planned"}
    assert (await client.get(f"{base}/9/state")).status_code == 404
    assert [p["number"] for p in (await client.get(base)).json()] == [1]
    assert (await client.get(f"{base}?state=merged,closed")).json() == []
    # the detail says who may act, by the same rule the endpoints enforce: the opener and the target's writers
    assert detail["can_act"] is False
    assert (await client.get(f"{base}/1", headers=carol)).json()["can_act"] is False
    assert (await client.get(f"{base}/1", headers=bob)).json()["can_act"] is True
    assert (await client.get(f"{base}/1", headers=world["alice"])).json()["can_act"] is True
    # carol is nobody: cannot re-plan or close; bob (opener) can
    assert (await client.post(f"{base}/1/plan", headers=carol)).status_code == 403
    assert (await client.post(f"{base}/1/close", headers=carol)).status_code == 403
    r = await client.post(f"{base}/1/plan", headers=bob)
    assert r.status_code == 202 and r.json()["state"] == "planning"
    await drain(world)
    assert (await client.get(f"{base}/1")).json()["state"] == "planned"
    r = await client.post(f"{base}/1/close", headers=bob)
    assert r.status_code == 200 and r.json()["state"] == "closed"
    # a finished proposal offers no actions, even to its opener
    assert (await client.get(f"{base}/1", headers=bob)).json()["can_act"] is False
    assert (await client.post(f"{base}/1/plan", headers=bob)).status_code == 409


async def test_push_containing_the_offer_merges(client, world, session_factory):
    bob = world["bob"]
    base = "/api/b/alice/facultad/simulacion/proposals"
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    assert (await client.post(base, json={"title": "t", "source_repository": src}, headers=bob)).status_code == 201
    await drain(world)
    # alice pushes a head whose history layer contains the offered snapshot
    res = result()
    res.snapshots[OFFERED] = res.snapshots[HEAD]
    async with session_factory() as session:
        alice_brain = (
            (await session.execute(select(Brain).join(Brain.project).where(Brain.slug == "simulacion"))).scalars().all()
        )
        target = next(b for b in alice_brain if b.repository.endswith("alice/facultad-simulacion"))
        await apply_index(session, target, res)
        p = (await session.execute(select(Proposal))).scalar_one()
        assert p.state == "merged" and p.merged_snapshot_digest == HEAD
    assert (await client.get(f"{base}/1")).json()["state"] == "merged"
    assert (await client.get(f"{base}/1", headers=world["alice"])).json()["can_act"] is False
    assert (await client.post(f"{base}/1/close", headers=bob)).status_code == 409


def test_merge_commands_name_the_brain():
    p = Proposal(
        number=3,
        title="x",
        source_repository="localhost:5050/bob/facultad-simulacion",
        source_tag="latest",
        source_snapshot_digest=OFFERED,
    )
    text = proposals_router.merge_commands(p, "simulacion")
    assert text.splitlines()[0].startswith(
        "vitruvio --brain simulacion dist fetch localhost:5050/bob/facultad-simulacion --tag latest --no-reconcile"
    )
    assert "reconcile merge sha256:" in text and "PR #3" in text


async def test_private_source_controls_results_on_a_public_target(client, world, session_factory):
    base = "/api/b/alice/facultad/simulacion/proposals"
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    response = await client.post(base, json={"title": "proposal", "source_repository": src}, headers=world["carol"])
    assert response.status_code == 201
    await drain(world)
    assert (await client.get(f"{base}/1")).status_code == 200
    async with session_factory() as session:
        proposal = await session.scalar(select(Proposal))
        assert proposal.planning_user_id == proposal.opened_by
        assert await planner._authorized(session, proposal)
        source = await session.get(Brain, proposal.source_brain_id)
        source.visibility = "private"
        await session.commit()
        assert not await planner._authorized(session, proposal)
        proposal.state = "planning"
        await session.commit()
        denied = await real_plan(session, proposal, None)
        assert denied.state == "failed"
        assert denied.error["code"] == "access_revoked"
    for headers in ({}, world["alice"], world["carol"]):
        assert (await client.get(base, headers=headers)).json() == []
        assert (await client.get(f"{base}/1", headers=headers)).status_code == 404
        assert (await client.get(f"{base}/1/state", headers=headers)).status_code == 404
    assert (await client.post(f"{base}/1/plan", headers=world["alice"])).status_code == 404
    assert (await client.get(f"{base}/1", headers=world["bob"])).status_code == 200


async def test_external_source_never_borrows_a_later_link(world, session_factory, monkeypatch):
    monkeypatch.setattr(settings, "external_registry_hosts", ["example.org"])
    async with session_factory() as session:
        brain = await session.scalar(select(Brain))
        brain.repository = "example.org/test/one"
        brain.visibility = "private"
        await session.commit()
        proposal = Proposal(source_repository=brain.repository, external_at_open=True)
        assert await planner.readable_source(session, proposal, None)
        proposal.external_at_open = False
        assert not await planner.readable_source(session, proposal, None)


def test_worker_sweeps_only_abandoned_plans(tmp_path, monkeypatch):
    import fcntl
    import os

    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    old = tmp_path / "planning" / "empireo-plan-old"
    old.mkdir(parents=True)
    marker = old / ".lease"
    with marker.open("xb") as lease:
        os.utime(marker, (0, 0))
        fcntl.flock(lease, fcntl.LOCK_EX)
        planner.sweep_abandoned_plans()
        assert old.is_dir()
    planner.sweep_abandoned_plans()
    assert not old.exists()


def test_worker_discards_idle_plan_workspaces(tmp_path, monkeypatch):
    import fcntl

    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    idle = tmp_path / "planning" / "empireo-plan-idle"
    busy = tmp_path / "planning" / "empireo-plan-busy"
    idle.mkdir(parents=True)
    busy.mkdir(parents=True)
    (idle / ".lease").write_bytes(b"")
    with (busy / ".lease").open("xb") as lease:
        fcntl.flock(lease, fcntl.LOCK_EX)
        planner.discard_idle_plan_workspaces()
        assert not idle.exists()
        assert busy.is_dir()
    planner.discard_idle_plan_workspaces()
    assert not busy.exists()


@pytest.fixture
async def pending_proposal(client, world, monkeypatch):
    from unittest.mock import AsyncMock

    monkeypatch.setattr(proposals_router, "schedule_plan", AsyncMock())
    monkeypatch.setattr(planner, "source_access", AsyncMock())
    src = f"{settings.registry_host}/bob/facultad-simulacion"
    response = await client.post(
        "/api/b/alice/facultad/simulacion/proposals",
        json={"title": "proposal", "source_repository": src},
        headers=world["carol"],
    )
    assert response.status_code == 201


@pytest.mark.parametrize("change", ["closed", "replanned"])
async def test_revocation_during_install_preserves_newer_state(pending_proposal, session_factory, monkeypatch, change):
    from types import SimpleNamespace

    async with session_factory() as session:
        proposal = await session.scalar(select(Proposal))

        async def install(*args):
            async with session_factory() as concurrent:
                latest = await concurrent.get(Proposal, proposal.id)
                source = await concurrent.get(Brain, latest.source_brain_id, options=[selectinload(Brain.project)])
                source.visibility = "private"
                if change == "closed":
                    latest.state = "closed"
                else:
                    latest.planning_user_id = source.project.owner_user_id
                await concurrent.commit()
            return SimpleNamespace(state="ready", path="/unused")

        monkeypatch.setattr(planner, "ensure_install", install)
        await real_plan(session, proposal, None)
        await session.refresh(proposal)
        assert proposal.error is None
        assert proposal.state == ("closed" if change == "closed" else "planning")
        if change == "replanned":
            assert proposal.planning_user_id != proposal.opened_by


@pytest.mark.parametrize("outcome", ["success", "failure"])
async def test_same_requester_second_plan_discards_first_attempt(
    pending_proposal, client, world, session_factory, monkeypatch, outcome
):
    """A retry by the same requester must not keep the in-flight attempt's result."""
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    monkeypatch.setattr(
        planner, "ensure_install", AsyncMock(return_value=SimpleNamespace(state="ready", path="/unused"))
    )
    loop = asyncio.get_running_loop()
    async with session_factory() as session:
        proposal = await session.scalar(select(Proposal))

        async def replan():
            response = await client.post(
                "/api/b/alice/facultad/simulacion/proposals/1/plan",
                headers=world["carol"],
            )
            assert response.status_code == 202
            assert response.json()["state"] == "planning"

        def compute(*args):
            asyncio.run_coroutine_threadsafe(replan(), loop).result(timeout=5)
            if outcome == "failure":
                raise RuntimeError("stale plan")
            return {
                "theirs": OFFERED,
                "contained": False,
                "plan": {"modules": {}},
                "auth": {"state": "unsigned"},
                "summary": {"is_blocked": False, "ancestor": HEAD},
            }

        monkeypatch.setattr(planner, "_isolated_plan", compute)
        await real_plan(session, proposal, None)
        await session.refresh(proposal)
        assert proposal.state == "planning"
        assert proposal.plan is None
        assert proposal.plan_summary is None
        assert proposal.error is None
        assert proposal.planned_at is None
        assert proposal.source_snapshot_digest is None


@pytest.mark.parametrize("changed", ["snapshot", "manifest", "removed", None])
async def test_planning_rechecks_target_before_marking_merged(pending_proposal, session_factory, monkeypatch, changed):
    from types import SimpleNamespace
    from unittest.mock import AsyncMock

    queued = AsyncMock()
    monkeypatch.setattr("empireo_api.jobs.queue_plan", queued)
    monkeypatch.setattr(
        planner, "ensure_install", AsyncMock(return_value=SimpleNamespace(state="ready", path="/unused"))
    )
    loop = asyncio.get_running_loop()
    async with session_factory() as session:
        proposal = await session.scalar(select(Proposal))

        async def move_target():
            async with session_factory() as concurrent:
                target = await concurrent.get(Brain, proposal.target_brain_id, options=[selectinload(Brain.heads)])
                head = target.heads[0]
                if changed == "snapshot":
                    head.snapshot_digest = "sha256:" + "12" * 32
                elif changed == "manifest":
                    head.manifest_digest = "sha256:" + "13" * 32
                elif changed == "removed":
                    target.heads.clear()
                await concurrent.commit()

        def compute(*args):
            asyncio.run_coroutine_threadsafe(move_target(), loop).result(timeout=5)
            return {"theirs": OFFERED, "contained": True}

        monkeypatch.setattr(planner, "_isolated_plan", compute)
        await real_plan(session, proposal, None)
        await session.refresh(proposal)
        if changed:
            assert proposal.state == "planning"
            assert proposal.merged_snapshot_digest is None
            assert proposal.target_head_digest_at_plan is None
            queued.assert_awaited_once_with(str(proposal.id), defer_by=5)
        else:
            assert proposal.state == "merged"
            assert proposal.merged_snapshot_digest == proposal.target_head_digest_at_plan == HEAD
            queued.assert_not_awaited()


async def test_private_link_denied_before_credentials(client, world, session_factory, monkeypatch):
    from unittest.mock import Mock

    from empireo_api.brains import clients
    from empireo_api.db import RegistryCredential

    repo = "ghcr.io/alice/private"
    async with session_factory() as session:
        source = await session.scalar(
            select(Brain)
            .options(selectinload(Brain.project))
            .where(Brain.repository.startswith(f"{settings.registry_host}/alice/"))
        )
        credential = RegistryCredential(
            user_id=source.project.owner_user_id, host="ghcr.io", username="alice", token_ciphertext=b"unused"
        )
        session.add(credential)
        await session.flush()
        source.provider = "external"
        source.repository = repo
        source.external_credential_id = credential.id
        source.visibility = "private"
        await session.commit()

    decrypt = Mock(side_effect=AssertionError("unexpected credential access"))
    monkeypatch.setattr(clients, "decrypt", decrypt)
    response = await client.post(
        "/api/b/bob/facultad/simulacion/proposals",
        headers=world["bob"],
        json={"title": "proposal", "source_repository": repo},
    )
    assert response.status_code == 404
    assert not world["background"]
    decrypt.assert_not_called()


def test_merge_reason_is_one_literal_argument():
    import shlex

    title = """a 'quoted' "title" with $(text) and `text`
second line"""
    proposal = Proposal(
        number=7, title=title, source_repository="ghcr.io/a/b", source_tag="latest", source_snapshot_digest=OFFERED
    )
    plain = "PR #7: a quoted title with (text) and text second line"
    assert "--reason " + shlex.quote(plain) in planner.merge_commands(proposal, "brain")
    args = shlex.split(planner.merge_commands(proposal, "brain"))
    assert args[args.index("--reason") + 1 :] == [plain, "vitruvio", "--brain", "brain", "dist", "push"]


def test_merge_reason_has_nothing_cmd_exe_acts_on():
    proposal = Proposal(
        number=8,
        title="x & calc | y % z ^ ! < >",
        source_repository="ghcr.io/a/b",
        source_tag="latest",
        source_snapshot_digest=OFFERED,
    )
    reason_line = planner.merge_commands(proposal, "brain").splitlines()[2]
    assert not set("&|%^!<>") & set(reason_line)


@pytest.mark.parametrize(
    ("repo", "tag"), [("ghcr.io/a/invalid name", "latest"), ("ghcr.io/a/b", "bad/tag"), ("ghcr.io/a/b", "-bad")]
)
async def test_invalid_source_reference(client, world, repo, tag):
    response = await client.post(
        "/api/b/bob/facultad/simulacion/proposals",
        headers=world["bob"],
        json={"title": "proposal", "source_repository": repo, "source_tag": tag},
    )
    assert response.status_code == 422
    assert not world["background"]


@pytest.mark.parametrize("host", ["[::1]:5050", "[2001:db8::1]"])
async def test_configured_ipv6_registry(client, world, monkeypatch, host):
    monkeypatch.setattr(settings, "external_registry_hosts", [host])
    response = await client.post(
        "/api/b/bob/facultad/simulacion/proposals",
        headers=world["bob"],
        json={"title": "proposal", "source_repository": f"{host}/alice/example"},
    )
    assert response.status_code == 201
    assert response.json()["source_repository"] == f"{host}/alice/example"
    await drain(world)
    assert world["planned"]


@pytest.mark.parametrize("host", ["[::1]:5050", "[:::]:5050", "[::1]:invalid", "[::1]extra"])
async def test_invalid_or_unapproved_ipv6_registry(client, world, monkeypatch, host):
    monkeypatch.setattr(settings, "external_registry_hosts", [] if host == "[::1]:5050" else [host])
    response = await client.post(
        "/api/b/bob/facultad/simulacion/proposals",
        headers=world["bob"],
        json={"title": "proposal", "source_repository": f"{host}/alice/example"},
    )
    assert response.status_code == 422
    assert not world["background"]
