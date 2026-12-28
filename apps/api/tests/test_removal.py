"""Deleting a brain, what is left of it afterwards, and the pause that keeps a collection from meeting a push."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from types import SimpleNamespace

import pytest
from boltzmann.exceptions import ReferenceNotFoundError
from empireo_api import limits, locks
from empireo_api.brains import removal
from empireo_api.db import Brain, BrainHead, BrainInstall, Project, RepositoryName, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import BrainFootprint
from empireo_api.registry_events import pause
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from empireo_api.users.service import close_account
from redis.asyncio import Redis
from redis.exceptions import ConnectionError as RedisDown
from sqlalchemy import select, update

from tests.test_jobs import REDIS_URL
from tests.test_projects import onboard

HOOK = {"Authorization": f"Bearer {settings.registry_hook_secret}"}


def digest(c: str) -> str:
    return "sha256:" + c * 64


@pytest.fixture
async def two(client, auth, session_factory, tmp_path):
    """alice/work has brains `a` and `b`, bob maintains the project; `a` was counted, published and unpacked."""
    alice, bob = await onboard(client, auth, "alice"), await onboard(client, auth, "bob")
    await client.post("/api/projects", json={"slug": "work"}, headers=alice)
    for slug in ("a", "b"):
        r = await client.post("/api/projects/alice/work/brains", json={"slug": slug}, headers=alice)
        assert r.status_code == 201
    r = await client.post(
        "/api/projects/alice/work/members", json={"handle": "bob", "role": "maintainer"}, headers=alice
    )
    assert r.status_code == 201
    copy = tmp_path / "copy"
    copy.mkdir()
    (copy / "blob").write_text("private")
    async with session_factory() as session:
        a = await session.scalar(select(Brain).where(Brain.slug == "a"))
        head = {"manifest_digest": digest("1"), "snapshot_digest": digest("2")}
        session.add(BrainHead(brain_id=a.id, tag="latest", **head))
        session.add(BrainFootprint(brain_id=a.id, blobs={digest("3"): 500}, branches=0, measured_at=utcnow()))
        session.add(
            BrainInstall(
                manifest_digest=digest("1"), repository=a.repository, tag="latest", path=str(copy), state="ready"
            )
        )
        await session.commit()
    return SimpleNamespace(alice=alice, bob=bob, repository=a.repository, copy=copy)


class Registry:
    """Tags of one repository, as Distribution answers for them."""

    prefix = "http"

    def __init__(self, *tags: str, status: int = 202) -> None:
        self.tags, self.status, self.asked = list(tags), status, []

    async def list_tags(self, repository: str) -> list[str]:
        if not self.tags:
            raise ReferenceNotFoundError(repository)
        return self.tags[:2]  # by pages

    def do_request(self, url: str, method: str, headers: dict) -> SimpleNamespace:
        self.asked.append((method, url))
        if self.status == 202:
            self.tags.remove(url.rsplit("/", 1)[1])
        return SimpleNamespace(status_code=self.status)

    def access(self, *given, **more) -> SimpleNamespace:
        self.given = given
        return SimpleNamespace(client=SimpleNamespace(registry=self, list_tags=self.list_tags), repository=given[0])


async def age(session_factory, minutes: int = 11) -> None:
    async with session_factory() as session:
        gone = RepositoryName.gone_at - timedelta(minutes=minutes)
        await session.execute(update(RepositoryName).values(gone_at=gone))
        await session.commit()


async def test_only_the_owner_deletes_a_brain(client, two, auth):
    path = "/api/b/alice/work/a"
    assert (await client.delete(path)).status_code == 401
    assert (await client.delete(path, headers=two.bob)).status_code == 403
    assert (await client.delete(path, headers=await onboard(client, auth, "eve"))).status_code in (403, 404)
    r = await client.post("/api/me/tokens", json={"name": "cli", "scopes": ["registry:write"]}, headers=two.alice)
    token = r.json().get("token") or r.json().get("secret")
    assert (await client.delete(path, headers={"Authorization": f"Bearer {token}"})).status_code in (401, 403)
    assert (await client.get(path, headers=two.alice)).status_code == 200


async def test_a_deleted_brain_is_gone_at_once_and_makes_room(client, two, session_factory):
    async with session_factory() as session:
        owner = await session.scalar(select(User.id).where(User.handle == "alice"))
        assert await limits.storage_bytes(session, owner) == 500
    assert (await client.delete("/api/b/alice/work/a", headers=two.alice)).status_code == 204
    assert (await client.get("/api/b/alice/work/a", headers=two.alice)).status_code == 404
    assert (await client.delete("/api/b/alice/work/a", headers=two.alice)).status_code == 404
    listed = (await client.get("/api/projects/alice/work", headers=two.alice)).json()["brains"]
    assert [b["slug"] for b in listed] == ["b"]
    async with session_factory() as session:
        assert await limits.storage_bytes(session, owner) == 0
        marks = dict((await session.execute(select(RepositoryName.name, RepositoryName.gone_at))).all())
    assert [name for name, gone in marks.items() if gone] == [two.repository]
    # the name is not given out again
    r = await client.post("/api/projects/alice/work/brains", json={"slug": "a"}, headers=two.alice)
    assert r.status_code == 409 and r.json()["detail"]["code"] == "repository_taken"


async def test_a_project_goes_with_its_brains(client, two, session_factory):
    assert (await client.delete("/api/projects/alice/work", headers=two.bob)).status_code == 403
    assert (await client.delete("/api/projects/alice/work", headers=two.alice)).status_code == 204
    assert (await client.get("/api/projects/alice/work", headers=two.alice)).status_code == 404
    async with session_factory() as session:
        assert (await session.scalars(select(Brain.id))).all() == []
        assert all(await session.scalars(select(RepositoryName.gone_at)))


async def test_a_closed_account_leaves_its_repositories_to_be_emptied(client, two, session_factory):
    async with session_factory() as session:
        await close_account(session, await session.scalar(select(User).where(User.handle == "alice")))
        assert (await session.scalars(select(Project.id))).all() == []
        assert all(await session.scalars(select(RepositoryName.gone_at)))


async def test_the_registry_loses_the_tags_of_what_was_deleted_and_nothing_else(
    client, two, session_factory, monkeypatch
):
    registry, key = Registry("latest", "br.x", "v1"), SigningKey.generate()
    monkeypatch.setattr(removal, "hosted_access", registry.access)
    async with session_factory() as session:
        assert await removal.empty_repositories(session, key) == 0
        await client.delete("/api/b/alice/work/a", headers=two.alice)
        # a token given before may still be good
        assert await removal.empty_repositories(session, key) == 0 and registry.asked == []
        await age(session_factory)
        assert await removal.empty_repositories(session, key) == 1
        assert registry.tags == [] and registry.given == (two.repository, key, ("pull", "delete"))
        assert await removal.empty_repositories(session, key) == 0


async def test_a_registry_that_refuses_is_asked_again(client, two, session_factory, monkeypatch):
    registry, key = Registry("latest", status=503), SigningKey.generate()
    monkeypatch.setattr(removal, "hosted_access", registry.access)
    await client.delete("/api/b/alice/work/a", headers=two.alice)
    await age(session_factory)
    async with session_factory() as session:
        assert await removal.empty_repositories(session, key) == 0
        registry.status = 202
        assert await removal.empty_repositories(session, key) == 1


async def test_a_repository_with_a_brain_is_never_emptied(two, session_factory, monkeypatch):
    registry = Registry("latest")
    monkeypatch.setattr(removal, "hosted_access", registry.access)
    async with session_factory() as session:
        await session.execute(update(RepositoryName).values(gone_at=utcnow() - timedelta(days=1)))
        await session.commit()
        assert await removal.empty_repositories(session, SigningKey.generate()) == 0
    assert registry.asked == []


@pytest.fixture
async def redis(monkeypatch):
    monkeypatch.setattr(settings, "redis_url", REDIS_URL)
    locks.reset_client()
    own = Redis.from_url(REDIS_URL)
    await own.delete(pause.KEY)
    yield own
    await own.delete(pause.KEY)
    await own.aclose()
    locks.reset_client()


async def test_the_unpacked_copy_goes_too(client, two, session_factory, redis):
    async with session_factory() as session:
        assert await removal.drop_installs(session) == 0 and two.copy.exists()
        await client.delete("/api/b/alice/work/a", headers=two.alice)
        assert await removal.drop_installs(session) == 1
        assert not two.copy.exists() and await session.get(BrainInstall, digest("1")) is None


async def test_a_copy_another_brain_publishes_stays_and_is_its(client, two, session_factory, redis):
    async with session_factory() as session:
        b = await session.scalar(select(Brain).where(Brain.slug == "b"))
        session.add(BrainHead(brain_id=b.id, tag="v2", manifest_digest=digest("1"), snapshot_digest=digest("2")))
        await session.commit()
        await client.delete("/api/b/alice/work/a", headers=two.alice)
        assert await removal.drop_installs(session) == 0 and two.copy.exists()
        row = await session.get(BrainInstall, digest("1"), populate_existing=True)
        assert (row.repository, row.tag) == (b.repository, "v2")


async def ask(client, method: str) -> int:
    return (await client.get("/internal/oci/authorize", headers={"X-Original-Method": method})).status_code


async def test_a_pause_stops_what_writes_and_nothing_else(client, redis):
    path = "/hooks/registry/pause"
    assert (await client.post(path, params={"do": "start", "holder": "a" * 8})).status_code == 401
    assert await ask(client, "PUT") == 204

    async def does(do: str, holder: str = "a" * 8) -> int:
        return (await client.post(path, params={"do": do, "holder": holder}, headers=HOOK)).status_code

    assert await does("renew") == 409
    assert await does("start") == 204
    assert await does("start", "b" * 8) == 409 and await does("renew", "b" * 8) == 409
    assert await does("end", "b" * 8) == 204  # not its own: nothing changes
    assert [await ask(client, m) for m in ("PUT", "POST", "PATCH", "DELETE", "")] == [403] * 5
    assert [await ask(client, m) for m in ("GET", "HEAD")] == [204] * 2
    assert await does("renew") == 204 and 0 < await redis.pttl(pause.KEY) <= pause.LEASE_MS
    assert await does("end") == 204 and await ask(client, "PUT") == 204


async def test_without_redis_only_reads_go_on(client, monkeypatch):
    async def down():
        raise RedisDown

    monkeypatch.setattr(pause, "redis_client", down)
    assert await ask(client, "GET") == 204 and await ask(client, "PUT") == 403


async def test_a_deadlock_is_tried_again(session_factory):
    from sqlalchemy.exc import DBAPIError

    tries = []

    async def act() -> None:
        tries.append(1)
        await asyncio.sleep(0)
        if len(tries) < 3:
            raise DBAPIError("delete", {}, type("Crossed", (Exception,), {"sqlstate": removal.DEADLOCK})())

    async with session_factory() as session:
        await removal._twice(session, act)
    assert len(tries) == 3
