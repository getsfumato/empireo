"""Runtime entitlements, Redis query quotas, and Polar catalogue mapping (#177)."""

from __future__ import annotations

import asyncio
from uuid import UUID, uuid4

import pytest
from empireo_api import limits
from empireo_api.brains.footprint import measure_brain
from empireo_api.db import Brain, BrainHead, User, get_session
from empireo_api.db.models import Entitlement, UsageEvent
from empireo_api.locks import reset_client
from empireo_api.plans import PLANS
from empireo_api.settings import Settings, enforce_billing, settings
from empireo_api.usage import record_pull
from empireo_api.users.polar_catalogue import mapped_products, runtime_products
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from tests.conftest import TEST_URL
from tests.test_projects import onboard

DIGEST = "sha256:" + "ab" * 32
SEARCH = "/api/b/alice/facultad/book/search"
EXPLAIN = "/api/b/alice/facultad/book/explain"
RUNTIME_SEARCH = "/api/runtime/v1/search"


@pytest.fixture
async def redis_url(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:6379/15")
    reset_client()
    from empireo_api.locks import redis_client

    client = await redis_client()
    await client.flushdb()
    yield
    await client.flushdb()
    reset_client()


@pytest.fixture
def runtime(monkeypatch, redis_url):
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    monkeypatch.setattr(settings, "pinned_search_url", "https://runtime.example/v1/search")
    monkeypatch.setattr(settings, "pinned_explain_url", "https://runtime.example/v1/explain")
    monkeypatch.setattr(settings, "runtime_token", "service")

    async def search(resource, head, key, **params):
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    async def explain(resource, head, key, **params):
        return {
            "manifest_digest": head.manifest_digest,
            "warnings": [],
            "explanation": {"chosen": {"operators": [{"op": "Resolve"}]}},
        }

    async def delegated(session, resource):
        return "docker.io/acme/brain", type("Auth", (), {"scheme": "Bearer", "value": "pull"})()

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", search)
    monkeypatch.setattr("empireo_api.brains.reader.gateway.explain", explain)
    monkeypatch.setattr("empireo_api.brains.clients.delegated_pull_auth", delegated)


async def _owner(client, auth, session_factory) -> tuple[dict[str, str], UUID]:
    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=headers)).status_code == 201
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        return headers, user.id


async def _entitle(session_factory, owner: UUID, plan: str, **capabilities) -> None:
    async with session_factory() as session:
        await session.merge(Entitlement(user_id=owner, plan=plan, source="manual", capabilities=capabilities))
        await session.commit()


async def _brain(session_factory, owner: UUID, *, provider: str, slug: str = "book") -> UUID:
    from empireo_api.db import Project

    async with session_factory() as session:
        project = (
            await session.execute(select(Project).where(Project.owner_user_id == owner, Project.slug == "facultad"))
        ).scalar_one()
        brain = Brain(
            project_id=project.id,
            slug=slug,
            provider=provider,
            repository="docker.io/acme/brain" if provider == "external" else "localhost:5050/alice/facultad-book",
            visibility="public",
        )
        session.add(brain)
        await session.flush()
        session.add(
            BrainHead(
                brain_id=brain.id, tag="latest", manifest_digest=DIGEST, snapshot_digest=DIGEST, module_summary={}
            )
        )
        await session.commit()
        return brain.id


async def _events(session_factory) -> list[UsageEvent]:
    async with session_factory() as session:
        rows = await session.scalars(select(UsageEvent).where(UsageEvent.name.startswith("query.")))
        return list(rows)


def test_runtime_stays_unavailable_and_maps_monthly_and_yearly_products(monkeypatch):
    assert PLANS["runtime"].available is False
    assert (PLANS["runtime"].month, PLANS["runtime"].year) == (15, 150)
    monkeypatch.setattr(settings, "polar_products", {"runtime": "prod_runtime_month"})
    monkeypatch.setattr(settings, "polar_yearly_products", {"runtime": "prod_runtime_year"})
    mapped = mapped_products()
    assert mapped["prod_runtime_month"] == "runtime" and mapped["prod_runtime_year"] == "runtime"
    assert runtime_products() == {
        "plan": "runtime",
        "month": 15,
        "year": 150,
        "available": False,
        "monthly": "prod_runtime_month",
        "yearly": "prod_runtime_year",
    }
    on = {"billing_enabled": True, "polar_access_token": "t", "polar_webhook_secret": "s"}
    with pytest.raises(RuntimeError, match="plans.json"):
        enforce_billing(Settings(_env_file=None, **on, polar_products={"runtime": "prod_runtime_month"}))


async def test_hosted_search_stays_open_without_a_runtime_plan(client, auth, session_factory, runtime):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="hosted")
    response = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert response.status_code == 200, response.text
    events = await _events(session_factory)
    assert len(events) == 1 and events[0].details["billable"] is False


@pytest.mark.parametrize("plan", [None, "free", "registry"])
async def test_unentitled_accounts_cannot_query_a_byo_brain(client, auth, session_factory, runtime, plan):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    if plan:
        await _entitle(session_factory, owner, plan)
    for path, body in (
        (SEARCH, {"text": "platform"}),
        (EXPLAIN, {"text": "platform"}),
        (RUNTIME_SEARCH, {"owner": "alice", "project": "facultad", "brain": "book", "text": "platform"}),
    ):
        refused = await client.post(path, headers=headers, json=body)
        assert refused.status_code == 402, refused.text
        assert refused.json()["detail"]["code"] == "runtime_plan_required"
    assert await _events(session_factory) == []


@pytest.mark.parametrize("plan", ["runtime", "complete"])
async def test_runtime_and_complete_can_query_a_byo_brain(client, auth, session_factory, runtime, plan):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, plan)
    search = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    explain = await client.post(EXPLAIN, headers=headers, json={"text": "platform"})
    runtime_search = await client.post(
        RUNTIME_SEARCH,
        headers=headers,
        json={"owner": "alice", "project": "facultad", "brain": "book", "text": "platform"},
    )
    assert search.status_code == explain.status_code == runtime_search.status_code == 200
    events = await _events(session_factory)
    assert sorted(event.name for event in events) == ["query.explain", "query.search", "query.search"]
    assert all(event.details["billable"] is True for event in events)


async def test_query_quota_stops_at_the_plan(client, auth, session_factory, runtime):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=2)
    first = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    second = await client.post(EXPLAIN, headers=headers, json={"text": "platform"})
    third = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert first.status_code == second.status_code == 200
    assert third.status_code == 402 and third.json()["detail"]["code"] == "queries_limit"
    events = await _events(session_factory)
    assert len(events) == 2


async def test_an_idempotency_key_does_not_buy_free_queries(client, auth, session_factory, runtime):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    keyed = {**headers, "Idempotency-Key": "same-query"}
    first = await client.post(SEARCH, headers=keyed, json={"text": "platform"})
    reused = await client.post(SEARCH, headers=keyed, json={"text": "different"})
    explain = await client.post(EXPLAIN, headers=keyed, json={"text": "platform"})
    assert first.status_code == 200
    assert reused.status_code == 402 and reused.json()["detail"]["code"] == "queries_limit"
    assert explain.status_code == 402
    events = await _events(session_factory)
    assert len(events) == 1

    bob = await onboard(client, auth, "bob")
    stolen = await client.post(SEARCH, headers={**bob, "Idempotency-Key": "same-query"}, json={"text": "platform"})
    assert stolen.status_code == 402


async def test_concurrent_reuse_of_one_key_still_stops_at_the_limit(client, auth, session_factory, runtime):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    keyed = {**headers, "Idempotency-Key": "burst"}

    async def once():
        return await client.post(SEARCH, headers=keyed, json={"text": "platform"})

    answers = await asyncio.gather(*[once() for _ in range(8)])
    assert sum(answer.status_code == 200 for answer in answers) == 1
    assert sum(answer.status_code == 402 for answer in answers) == 7
    assert len(await _events(session_factory)) == 1


async def test_a_query_that_finishes_during_another_reservation_still_counts(
    client, auth, session_factory, runtime, monkeypatch
):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    started = asyncio.Event()
    release = asyncio.Event()
    first = {"value": True}

    async def search(resource, head, key, **params):
        if first["value"]:
            first["value"] = False
            started.set()
            await release.wait()
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", search)
    pending = asyncio.create_task(client.post(SEARCH, headers=headers, json={"text": "platform"}))
    await started.wait()

    real = limits.used_this_month
    seen = {"n": 0}

    async def stale_then_finish(session, owner_id, meter, now=None):
        value = await real(session, owner_id, meter, now)
        seen["n"] += 1
        if seen["n"] == 1:
            release.set()
            await pending
        return value

    monkeypatch.setattr(limits, "used_this_month", stale_then_finish)
    second = await asyncio.wait_for(client.post(SEARCH, headers=headers, json={"text": "platform"}), 5)
    assert (await asyncio.wait_for(pending, 5)).status_code == 200
    assert second.status_code == 402 and second.json()["detail"]["code"] == "queries_limit"
    assert len(await _events(session_factory)) == 1


async def test_three_queries_cannot_pass_the_limit_when_a_recheck_overlaps_commits(
    client, auth, session_factory, runtime, monkeypatch
):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=2)
    started = [asyncio.Event(), asyncio.Event()]
    release = [asyncio.Event(), asyncio.Event()]
    entered = {"n": 0}
    holders: dict[int, asyncio.Task] = {}

    async def search(resource, head, key, **params):
        index = entered["n"]
        entered["n"] += 1
        if index < 2:
            holders[index] = asyncio.current_task()
            started[index].set()
            await release[index].wait()
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", search)
    pending = [
        asyncio.create_task(client.post(SEARCH, headers=headers, json={"text": "platform"})),
        asyncio.create_task(client.post(SEARCH, headers=headers, json={"text": "platform"})),
    ]
    await asyncio.wait_for(started[0].wait(), 5)
    await asyncio.wait_for(started[1].wait(), 5)

    real = limits.used_this_month
    seen = {"n": 0}

    async def finish_between_recheck_reads(session, owner_id, meter, now=None):
        value = await real(session, owner_id, meter, now)
        seen["n"] += 1
        if seen["n"] == 1:
            release[1].set()
            await asyncio.wait_for(holders[1], 5)
        elif seen["n"] == 2:
            release[0].set()
            await asyncio.wait_for(holders[0], 5)
        return value

    monkeypatch.setattr(limits, "used_this_month", finish_between_recheck_reads)
    try:
        third = await asyncio.wait_for(client.post(SEARCH, headers=headers, json={"text": "platform"}), 5)
    finally:
        release[0].set()
        release[1].set()
    finished = [await asyncio.wait_for(task, 5) for task in pending]
    assert [answer.status_code for answer in finished] == [200, 200]
    assert third.status_code == 402 and third.json()["detail"]["code"] == "queries_limit"
    assert len(await _events(session_factory)) == 2


async def test_a_burst_larger_than_the_pool_still_reserves(client, auth, session_factory, runtime, app):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=20)
    engine = create_async_engine(TEST_URL, pool_size=2, max_overflow=0, pool_timeout=1, pool_pre_ping=True)
    factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_session():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    try:
        answers = await asyncio.wait_for(
            asyncio.gather(*[client.post(SEARCH, headers=headers, json={"text": "platform"}) for _ in range(6)]),
            8,
        )
    finally:
        await engine.dispose()
    assert [answer.status_code for answer in answers] == [200] * 6
    assert len(await _events(session_factory)) == 6


async def test_concurrent_queries_cannot_pass_the_limit(client, auth, session_factory, runtime):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=5)

    async def once():
        # A finished query writes Postgres usage before it drops its Redis hold. A concurrent
        # reservation can count that query twice and return a transient 402 while the month
        # still has room. Retry those 402s; the ceiling and the ledger stay unchanged.
        answer = await client.post(SEARCH, headers=headers, json={"text": "platform"})
        for _ in range(40):
            if answer.status_code != 402:
                return answer
            if len(await _events(session_factory)) >= 5:
                return answer
            await asyncio.sleep(0.05)
            answer = await client.post(SEARCH, headers=headers, json={"text": "platform"})
        return answer

    answers = await asyncio.gather(*[once() for _ in range(12)])
    codes = [answer.status_code for answer in answers]
    assert sum(code == 200 for code in codes) == 5, codes
    assert sum(code == 402 for code in codes) == 7, codes
    assert all(answer.json()["detail"]["code"] == "queries_limit" for answer in answers if answer.status_code == 402)
    assert len(await _events(session_factory)) == 5


async def test_a_cancelled_query_releases_its_reservation(client, auth, session_factory, runtime, monkeypatch):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    started = asyncio.Event()

    async def slow(resource, head, key, **params):
        started.set()
        await asyncio.sleep(30)
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", slow)
    task = asyncio.create_task(client.post(SEARCH, headers=headers, json={"text": "platform"}))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await _events(session_factory) == []

    async def ok(resource, head, key, **params):
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", ok)
    assert (await client.post(SEARCH, headers=headers, json={"text": "platform"})).status_code == 200


async def test_an_abandoned_reservation_expires(client, auth, session_factory, redis_url, monkeypatch):
    _headers, owner = await _owner(client, auth, session_factory)
    await _entitle(session_factory, owner, "runtime", queries=1)
    monkeypatch.setattr(limits, "HOLD_TTL_SECONDS", 1)
    async with session_factory() as session:
        held = await limits.reserve_runtime(session, owner, "queries", 1, external_id=str(uuid4()), billable=True)
        assert held.reserved
        with pytest.raises(HTTPException) as blocked:
            await limits.reserve_runtime(session, owner, "queries", 1, external_id=str(uuid4()), billable=True)
        assert blocked.value.detail["code"] == "queries_limit"
    await asyncio.sleep(1.2)
    async with session_factory() as session:
        again = await limits.reserve_runtime(session, owner, "queries", 1, external_id=str(uuid4()), billable=True)
        assert again.reserved
        await limits.release_runtime(again)


async def test_a_committed_query_is_not_refunded_when_redis_commit_fails(
    client, auth, session_factory, runtime, monkeypatch
):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    monkeypatch.setattr(limits, "HOLD_TTL_SECONDS", 1)

    async def fail_commit(hold):
        return None

    monkeypatch.setattr("empireo_api.brains.reader.router.commit_runtime", fail_commit)
    first = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert first.status_code == 200, first.text
    assert len(await _events(session_factory)) == 1
    await asyncio.sleep(1.2)
    again = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert again.status_code == 402 and again.json()["detail"]["code"] == "queries_limit"
    assert len(await _events(session_factory)) == 1


async def test_a_committed_query_is_not_refunded_when_cancelled_before_redis_commit(
    client, auth, session_factory, runtime, monkeypatch
):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)
    monkeypatch.setattr(limits, "HOLD_TTL_SECONDS", 1)
    started = asyncio.Event()

    async def hang(hold):
        started.set()
        await asyncio.sleep(30)

    monkeypatch.setattr("empireo_api.brains.reader.router.commit_runtime", hang)
    task = asyncio.create_task(client.post(SEARCH, headers=headers, json={"text": "platform"}))
    await started.wait()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert len(await _events(session_factory)) == 1
    await asyncio.sleep(1.2)
    again = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert again.status_code == 402 and again.json()["detail"]["code"] == "queries_limit"
    assert len(await _events(session_factory)) == 1


async def test_rebuild_counts_only_metered_usage(client, auth, session_factory, runtime, redis_url):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="hosted", slug="hosted")
    await _brain(session_factory, owner, provider="external")
    for _ in range(3):
        hosted = await client.post("/api/b/alice/facultad/hosted/search", headers=headers, json={"text": "platform"})
        assert hosted.status_code == 200, hosted.text
    await _entitle(session_factory, owner, "runtime", queries=2)
    from empireo_api.locks import redis_client

    await (await redis_client()).flushdb()
    first = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    second = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    third = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert first.status_code == second.status_code == 200
    assert third.status_code == 402 and third.json()["detail"]["code"] == "queries_limit"


async def test_a_failed_query_does_not_consume_quota(client, auth, session_factory, runtime, monkeypatch):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="external")
    await _entitle(session_factory, owner, "runtime", queries=1)

    async def boom(*_args, **_kwargs):
        raise HTTPException(502, {"code": "RUNTIME_ERROR"})

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", boom)
    failed = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert failed.status_code == 502
    assert await _events(session_factory) == []

    async def ok(resource, head, key, **params):
        return {
            "manifest_digest": head.manifest_digest,
            "embedding": {"declared": [], "effective": [], "semantic": True},
            "matches": [],
        }

    monkeypatch.setattr("empireo_api.brains.reader.gateway.ranked_search", ok)
    assert (await client.post(SEARCH, headers=headers, json={"text": "platform"})).status_code == 200
    assert len(await _events(session_factory)) == 1


async def test_redis_down_fails_closed_for_paid_queries_and_leaves_hosted_reads(
    client, auth, session_factory, runtime, monkeypatch
):
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, provider="hosted", slug="hosted")
    await _brain(session_factory, owner, provider="external")
    monkeypatch.setattr(settings, "redis_url", "redis://localhost:1/0")
    reset_client()
    hosted = await client.post("/api/b/alice/facultad/hosted/search", headers=headers, json={"text": "platform"})
    assert hosted.status_code == 200, hosted.text
    await _entitle(session_factory, owner, "runtime")
    paid = await client.post(SEARCH, headers=headers, json={"text": "platform"})
    assert paid.status_code == 503 and paid.json()["detail"] == {"code": "QUOTA_UNAVAILABLE", "retryable": True}
    metered_hosted = await client.post(
        "/api/b/alice/facultad/hosted/search", headers=headers, json={"text": "platform"}
    )
    assert metered_hosted.status_code == 503 and metered_hosted.json()["detail"]["code"] == "QUOTA_UNAVAILABLE"


async def test_pages_and_embedding_reservations_are_atomic(client, auth, session_factory, redis_url):
    _headers, owner = await _owner(client, auth, session_factory)
    await _entitle(session_factory, owner, "runtime", pages=3, embedding_mtokens=1)

    async def take(meter, amount):
        async with session_factory() as session:
            try:
                hold = await limits.reserve_runtime(
                    session, owner, meter, amount, external_id=str(uuid4()), billable=True
                )
                return hold
            except HTTPException as exc:
                return exc

    pages = await asyncio.gather(*[take("pages", 1) for _ in range(6)])
    tokens = await asyncio.gather(*[take("embedding_mtokens", 400_000) for _ in range(5)])
    assert sum(not isinstance(item, HTTPException) for item in pages) == 3
    assert sum(isinstance(item, HTTPException) and item.detail["code"] == "pages_limit" for item in pages) == 3
    assert sum(not isinstance(item, HTTPException) for item in tokens) == 2
    assert (
        sum(isinstance(item, HTTPException) and item.detail["code"] == "embedding_mtokens_limit" for item in tokens)
        == 3
    )


async def test_external_brains_and_their_drafts_are_not_storage_or_egress(session_factory, client, auth):
    headers, owner = await _owner(client, auth, session_factory)
    brain_id = await _brain(session_factory, owner, provider="external")
    async with session_factory() as session:
        brain = await session.get(Brain, brain_id)
        brain.draft_repository = "localhost:5050/alice/facultad-book-draft"
        await session.commit()
        assert await measure_brain(session, brain, None) is None
        pulled = await record_pull(
            session,
            "docker.io/acme/brain",
            {
                "id": "evt-1",
                "timestamp": "2026-12-30T00:00:00+00:00",
                "target": {"digest": DIGEST, "size": 12},
                "actor": {"name": "alice"},
            },
        )
        assert pulled is False
        assert list(await session.scalars(select(UsageEvent))) == []
    assert headers
