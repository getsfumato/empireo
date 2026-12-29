"""What an account holds and where its plan stops it (ADR-0016)."""

from __future__ import annotations

import asyncio
import json
from hashlib import sha256
from types import SimpleNamespace
from uuid import UUID

import pytest
from arq import Retry
from boltzmann.exceptions import ReferenceNotFoundError
from empireo_api import jobs, limits
from empireo_api.brains.footprint import Footprint, FootprintError, read_footprint, write_footprint
from empireo_api.db import Brain, PersonalAccessToken, RegistryEvent, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint, Entitlement, UsageEvent
from empireo_api.registry_token.access import Account, grant
from empireo_api.registry_token.scopes import parse_scope
from empireo_api.settings import settings
from sqlalchemy import select

from tests.test_projects import onboard

GB = limits.GB


A, B, C, GONE, SIG, CFG = ("sha256:" + c * 64 for c in "abc123")


def digest_of(content: bytes) -> str:
    return "sha256:" + sha256(content).hexdigest()


class Store:
    """A registry with one repository, as the OCI API answers it."""

    prefix = "http"

    def __init__(self) -> None:
        self.tags: dict[str, str] = {}
        self.manifests: dict[str, bytes] = {}
        self.sizes: dict[str, int] = {}
        self.heads: list[str] = []
        self.broken = False

    def push(self, tag: str | None, layers: dict[str, int], *, field="layers", claimed: int | None = None) -> str:
        listed = [{"digest": d, "size": size if claimed is None else claimed} for d, size in layers.items()]
        content = json.dumps({"schemaVersion": 2, "config": {"digest": CFG}, field: listed}).encode()
        if field == "layers":
            self.sizes.update(layers)
        self.sizes[CFG] = 10
        self.manifests[digest_of(content)] = content
        if tag:
            self.tags[tag] = digest_of(content)
        return digest_of(content)

    async def list_tags(self, repository: str) -> list[str]:
        if not self.tags:
            raise ReferenceNotFoundError(repository)
        return list(self.tags)

    def do_request(self, url: str, method: str, headers: dict) -> SimpleNamespace:
        what = url.rsplit("/", 1)[1]
        if method == "HEAD":
            self.heads.append(what)
            size = self.sizes.get(what)
            status = 500 if self.broken else 200 if size is not None else 404
            return SimpleNamespace(status_code=status, headers={"Content-Length": str(size)})
        content = self.manifests.get(self.tags.get(what, what))
        if content is None:
            # as registry:3 does with a blob asked for as a manifest, and with what is not a digest
            wrong = 500 if what in self.sizes else 404 if len(what) == 71 else 400
            return SimpleNamespace(status_code=wrong)
        return SimpleNamespace(status_code=200, content=content, json=lambda: json.loads(content))

    @property
    def access(self) -> SimpleNamespace:
        client = SimpleNamespace(registry=self, list_tags=self.list_tags)
        return SimpleNamespace(client=client, repository="localhost:5050/alice/p-b")


def test_a_footprint_is_what_the_tags_reach_once_each_at_the_size_the_registry_has():
    store = Store()
    assert read_footprint(store.access, {}) == Footprint({}, 0)
    latest = store.push("latest", {A: 100, B: 200}, claimed=0)
    store.push("br.draft", {A: 100, C: 50})
    store.push("br.same", {A: 100, C: 50})
    store.push(None, {GONE: 7})  # no tag reaches it
    signature = store.push(None, {SIG: 5})
    index = store.push("sha256-refers", {signature: 0}, field="manifests")

    found = read_footprint(store.access, {})
    documents = {latest, store.tags["br.draft"], signature, index}
    blobs = {A: 100, B: 200, C: 50, SIG: 5, CFG: 10}
    assert found.blobs == blobs | {d: len(store.manifests[d]) for d in documents}
    assert found.branches == 2

    # a size that is known is not asked for again
    store.heads.clear()
    assert read_footprint(store.access, found.blobs) == found and store.heads == []


@pytest.mark.parametrize(
    "written",
    [
        '{"Config": {"Digest": "%s"}, "LAYERS": [{"digest": "%s"}]}',
        '{"config": {"digest": "%s"}, "layers": [{"digest": "sha256:abc"}], "Layers": [{"digest": "%s"}]}',
        '{"config": {"digest": "%s"}, "layer\u017f": [{"digest": "%s"}]}',
        '{"config": {"digest": "%s"}, "n": ' + "9" * 5000 + ', "layers": [{"digest": "%s"}]}',
        '{"config": {"digest": "%s"}, "layers": [{"digest": "%s"}], "x": ' + "[" * 5000 + "]" * 5000 + "}",
        '{"config": {"digest": "%s"}, "layers": [{"digest": "\\u0073%s"}], "x": ' + "[" * 5000 + "]" * 5000 + "}",
    ],
)
def test_a_manifest_the_registry_accepts_hides_nothing(written):
    store = Store()
    store.push(None, {A: 100})
    content = (written % (CFG, A.removeprefix("s") if "u0073" in written else A)).encode()
    store.manifests[digest_of(content)] = content
    store.tags["latest"] = digest_of(content)
    assert read_footprint(store.access, {}).blobs == {CFG: 10, A: 100, digest_of(content): len(content)}


def test_the_default_tag_is_not_a_branch():
    store = Store()
    store.push("br.main", {A: 1})
    store.push("br.other", {B: 1})
    assert read_footprint(store.access, {}, "br.main").branches == 1


def test_a_registry_that_does_not_answer_counts_nothing():
    store = Store()
    store.push("latest", {A: 100})
    store.broken = True
    with pytest.raises(FootprintError):
        read_footprint(store.access, {})


async def owner_id(client, headers) -> UUID:
    return UUID((await client.get("/api/me", headers=headers)).json()["id"])


async def new_brain(client, headers, slug: str, visibility: str = "private"):
    body = {"slug": slug, "visibility": visibility}
    return await client.post("/api/projects/alice/p/brains", json=body, headers=headers)


@pytest.fixture
async def alice(client, auth):
    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", json={"slug": "p"}, headers=headers)).status_code == 201
    return headers


@pytest.fixture
def billed(monkeypatch):
    monkeypatch.setattr(settings, "billing_enabled", True)


async def hold(session_factory, brain: str, blobs: dict[str, int], branches: int = 0, at=None) -> None:
    async with session_factory() as session:
        await write_footprint(session, UUID(brain), Footprint(blobs, branches), at or utcnow())


async def give(session_factory, user: UUID, plan: str, source: str = "polar", **capabilities) -> None:
    async with session_factory() as session:
        await session.merge(Entitlement(user_id=user, plan=plan, source=source, capabilities=capabilities))
        await session.commit()


async def test_private_brains_stop_at_the_plan(client, alice, session_factory, billed):
    assert [(await new_brain(client, alice, s)).status_code for s in ("a", "b")] == [201, 201]
    refused = await new_brain(client, alice, "c")
    assert (refused.status_code, refused.json()["detail"]["code"]) == (402, "private_brains_limit")
    # a public one is not counted, and does not become private either
    assert (await new_brain(client, alice, "c", "public")).status_code == 201
    hide = {"json": {"visibility": "private"}, "headers": alice}
    assert (await client.patch("/api/b/alice/p/c", **hide)).status_code == 402
    # what is already private can be saved, and one that is published leaves its place
    assert (await client.patch("/api/b/alice/p/a", **hide)).status_code == 200
    show = {"json": {"visibility": "public"}, "headers": alice}
    assert (await client.patch("/api/b/alice/p/a", **show)).status_code == 200
    assert (await client.patch("/api/b/alice/p/c", **hide)).status_code == 200

    await give(session_factory, await owner_id(client, alice), "registry")
    assert (await new_brain(client, alice, "d")).status_code == 201


async def test_two_private_brains_at_once_take_one_place(client, alice, billed):
    assert (await new_brain(client, alice, "a")).status_code == 201
    both = await asyncio.gather(new_brain(client, alice, "b"), new_brain(client, alice, "c"))
    assert sorted(r.status_code for r in both) == [201, 402]


async def test_with_billing_off_nothing_is_refused(client, alice, session_factory):
    made = [(await new_brain(client, alice, s)).json() for s in ("a", "b", "c")]
    await hold(session_factory, made[0]["id"], {"sha256:a": 99 * GB})
    assert await granted(session_factory) == ["pull", "push"]


async def granted(session_factory, name: str = "alice/p-a") -> list[str]:
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        account = Account(user, PersonalAccessToken(scopes=["registry:write"]))
        return await grant(session, account, parse_scope(f"repository:{name}:pull,push"))


async def test_a_push_stops_when_storage_is_full_and_a_pull_does_not(client, alice, session_factory, billed):
    a, b = [(await new_brain(client, alice, s)).json()["id"] for s in ("a", "b")]
    half = GB // 2
    await hold(session_factory, a, {"sha256:a": half, "sha256:shared": half - 1})
    await hold(session_factory, b, {"sha256:shared": half - 1})
    assert await granted(session_factory) == ["pull", "push"]  # the shared blob is there once
    await hold(session_factory, b, {"sha256:shared": half - 1, "sha256:b": 1}, branches=2)
    assert await granted(session_factory) == ["pull"]
    holding = (await client.get("/api/b/alice/p/b", headers=alice)).json()["holding"]
    assert holding == {"branches": 2, "branch_limit": None, "storage_full": True}

    held = (await client.get("/api/me/billing", headers=alice)).json()
    assert (held["plan"], held["source"]) == ("free", None)
    assert held["held"] == {
        "storage": GB,
        "storage_limit": GB,
        "pays_over": False,
        "over_price": None,
        "private_brains": 2,
        "private_brains_limit": 2,
        "brains": [
            {"project": "p", "brain": "a", "bytes": GB - 1, "branches": 0},
            {"project": "p", "brain": "b", "bytes": half, "branches": 2},
        ],
    }

    user = await owner_id(client, alice)
    # a paid plan sells more instead, and an account can be given more than its plan
    await give(session_factory, user, "registry")
    await hold(session_factory, a, {"sha256:a": 30 * GB}, branches=9)
    assert await granted(session_factory) == ["pull", "push"]
    holding = (await client.get("/api/b/alice/p/a", headers=alice)).json()["holding"]
    assert holding == {"branches": 9, "branch_limit": 5, "storage_full": False}
    await give(session_factory, user, "free", source="manual", storage_gb=40)
    assert await granted(session_factory) == ["pull", "push"]


async def test_only_who_can_push_reads_what_a_brain_holds(client, alice, auth):
    await new_brain(client, alice, "a", "public")
    bob = await onboard(client, auth, "bob")
    assert (await client.get("/api/b/alice/p/a", headers=bob)).json()["holding"] is None
    assert (await client.get("/api/b/alice/p/a")).json()["holding"] is None


async def test_an_older_count_does_not_replace_a_newer_one(client, alice, session_factory):
    brain = (await new_brain(client, alice, "a")).json()["id"]
    before, after = utcnow(), utcnow()
    await hold(session_factory, brain, {"sha256:a": 2}, at=after)
    await hold(session_factory, brain, {"sha256:a": 1}, at=before)
    async with session_factory() as session:
        assert (await session.get(BrainFootprint, UUID(brain))).blobs == {"sha256:a": 2}


async def test_the_day_is_recorded_once_and_shows_in_no_other_meter(client, alice, session_factory, monkeypatch):
    a, b = [(await new_brain(client, alice, s)).json()["id"] for s in ("a", "b")]
    await hold(session_factory, a, {"sha256:a": 70}, branches=3)
    asked = []

    async def queue(repository):
        asked.append(repository)

    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "queue_stale_measure", queue)
    noon = utcnow().replace(hour=12)
    async with session_factory() as session:
        assert await limits.record_holdings(session, noon) == 0  # b was never counted: the account waits
    monkeypatch.setattr(limits, "utcnow", lambda: noon)
    assert await jobs.job_record_holdings({}) == 0
    monkeypatch.setattr(limits, "utcnow", lambda: noon.replace(hour=23))
    assert [await jobs.job_record_holdings({}), await jobs.job_record_holdings({})] == [1, 0]
    assert len(asked) == 3 and all(r.endswith("/alice/p-b") for r in asked)
    async with session_factory() as session:
        events = {e.name: e for e in await session.scalars(select(UsageEvent))}
        assert (await session.get(Brain, UUID(b))) is not None
    assert {name: e.quantity for name, e in events.items()} == {"registry.storage_snapshot": 70, "registry.branches": 3}
    body = (await client.get("/api/me/billing", headers=alice)).json()
    assert body["brains"] == [] and body["since"] is None and all(m["quantity"] == 0 for m in body["meters"])


async def test_a_count_that_fails_leaves_the_one_before(client, alice, session_factory, monkeypatch):
    brain = (await new_brain(client, alice, "a")).json()
    await hold(session_factory, brain["id"], {"sha256:a": 70})

    async def fail(*_):
        raise FootprintError("away")

    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "measure_brain", fail)
    with pytest.raises(Retry):
        await jobs.job_measure({"job_try": 1}, brain["repository"])
    await jobs.job_measure({"job_try": jobs.MEASURE_TRIES}, brain["repository"])
    async with session_factory() as session:
        assert (await session.get(BrainFootprint, UUID(brain["id"]))).blobs == {"sha256:a": 70}


async def test_drafts_are_counted_with_their_brain(client, alice, session_factory, monkeypatch):
    from empireo_api.brains import footprint
    from empireo_api.registry_token.keys import SigningKey

    brain = (await new_brain(client, alice, "a")).json()
    source, drafts = brain["repository"], brain["repository"] + "-draft"
    async with session_factory() as session:
        (await session.get(Brain, UUID(brain["id"]))).draft_repository = drafts
        await session.commit()
    held = {source: Footprint({"sha256:a": 70}, 2), drafts: Footprint({"sha256:a": 70, "sha256:b": 5}, 1)}
    asked = []

    def read(access, known, default_tag="latest"):
        asked.append((access.repository, known))
        return held[access.repository]

    monkeypatch.setattr(footprint, "read_footprint", read)
    monkeypatch.setattr(jobs, "SessionLocal", session_factory)
    monkeypatch.setattr(jobs, "signing_key", SigningKey.generate)
    await jobs.job_measure({}, drafts)  # a push of a draft counts its brain again
    assert asked == [(source, {}), (drafts, {"sha256:a": 70})]
    async with session_factory() as session:
        row = await session.get(BrainFootprint, UUID(brain["id"]))
        assert row.blobs == {"sha256:a": 70, "sha256:b": 5} and row.branches == 2


async def test_every_manifest_pushed_is_counted_even_one_that_is_not_indexed(client, app):
    def event(ident, media):
        return {"id": ident, "action": "push", "target": {"mediaType": media, "repository": "alice/p-a", "digest": A}}

    sent = [event("1", "application/octet-stream"), event("2", "application/vnd.oci.image.index.v1+json")]
    secret = {"Authorization": f"Bearer {settings.registry_hook_secret}"}
    await client.post("/hooks/registry", json={"events": sent[:1]}, headers=secret)
    assert app.state.measure_calls == []
    await client.post("/hooks/registry", json={"events": sent}, headers=secret)
    assert app.state.measure_calls == [f"{settings.registry_host}/alice/p-a"] and app.state.reindex_calls == []


async def test_the_address_of_who_pushed_is_not_kept(client, session_factory):
    media = "application/vnd.oci.image.manifest.v1+json"
    target = {"mediaType": media, "repository": "alice/p-a", "digest": A, "tag": "latest"}
    event = {"id": "1", "action": "push", "target": target, "request": {"addr": "192.0.2.7", "useragent": "x"}}
    secret = {"Authorization": f"Bearer {settings.registry_hook_secret}"}
    await client.post("/hooks/registry", json={"events": [event]}, headers=secret)
    async with session_factory() as session:
        assert "request" not in (await session.get(RegistryEvent, "1")).raw


async def test_a_plan_that_does_not_speak_of_storage_has_what_everybody_has(client, alice, session_factory, billed):
    brain = (await new_brain(client, alice, "a")).json()["id"]
    await give(session_factory, await owner_id(client, alice), "runtime", source="manual")
    await hold(session_factory, brain, {"sha256:a": GB})
    assert await granted(session_factory) == ["pull"]
    assert (await client.get("/api/me/billing", headers=alice)).json()["held"]["storage_limit"] == GB


async def test_saving_and_closing_at_once_do_not_wait_for_each_other(client, alice, session_factory, billed):
    from empireo_api.users.service import close_account

    await new_brain(client, alice, "a", "public")
    async with session_factory() as holding, session_factory() as closing:
        user = await holding.scalar(select(User.id).with_for_update())
        body = {"visibility": "private", "description": "x"}
        saving = asyncio.create_task(client.patch("/api/b/alice/p/a", json=body, headers=alice))
        await asyncio.sleep(0.3)
        # the save waits for the account's row without holding the brain's
        await holding.execute(select(Brain).with_for_update(nowait=True))
        await holding.rollback()
        assert (await saving).status_code == 200
        await close_account(closing, await closing.get(User, user))


async def test_a_closed_account_leaves_no_id_in_the_ledger(client, alice, session_factory):
    from empireo_api.users.service import close_account

    brain = (await new_brain(client, alice, "a")).json()["id"]
    await hold(session_factory, brain, {"sha256:a": 70})
    user = await owner_id(client, alice)
    async with session_factory() as session:
        assert await limits.record_holdings(session) == 1
        await close_account(session, await session.get(User, user))
    async with session_factory() as session:
        event = await session.scalar(select(UsageEvent))
        assert (event.user_id, event.quantity) == (None, 70) and str(user) not in event.external_id
