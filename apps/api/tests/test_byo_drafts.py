"""BYO draft ingestion and verified promotion (#179)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from empireo_api.brains import byo, retention
from empireo_api.brains.reader import gateway
from empireo_api.db import Brain, BrainHead, Project, User
from empireo_api.db.models import DraftRetention, Entitlement, RuntimeJob
from empireo_api.settings import settings
from fastapi import HTTPException
from sqlalchemy import select

from tests.test_projects import onboard

DIGEST = "sha256:" + "ab" * 32
DRAFT = "sha256:" + "cd" * 32


async def _owner(client, auth, session_factory, plan="runtime"):
    headers = await onboard(client, auth, "alice")
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=headers)).status_code == 201
    async with session_factory() as session:
        user = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
        if plan:
            await session.merge(Entitlement(user_id=user.id, plan=plan, source="manual", capabilities={}))
            await session.commit()
        return headers, user.id


async def _brain(session_factory, owner, *, can_push: bool, slug="book"):
    async with session_factory() as session:
        project = (
            await session.execute(select(Project).where(Project.owner_user_id == owner, Project.slug == "facultad"))
        ).scalar_one()
        brain = Brain(
            project_id=project.id,
            slug=slug,
            provider="external",
            repository="ghcr.io/acme/brain",
            visibility="private",
            external_can_push=can_push,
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


def _runtime(monkeypatch):
    monkeypatch.setattr(settings, "external_runtime_enabled", True)
    monkeypatch.setattr(settings, "pinned_draft_url", "https://runtime.example/v1/ingestions")
    monkeypatch.setattr(settings, "runtime_token", "service")
    monkeypatch.setattr(settings, "draft_source_bucket", "staged")
    monkeypatch.setattr(settings, "draft_idempotency_enabled", True)


async def test_read_only_byo_brains_refuse_ingestion(client, auth, session_factory, monkeypatch):
    _runtime(monkeypatch)
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, can_push=False)
    response = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(uuid4()),
            "media_type": "text/plain",
        },
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "EXTERNAL_WRITE_NOT_GRANTED"


async def test_byo_ingestion_stays_behind_the_runtime_flag(client, auth, session_factory, monkeypatch):
    monkeypatch.setattr(settings, "external_runtime_enabled", False)
    headers, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, can_push=True)
    response = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(uuid4()),
            "media_type": "text/plain",
        },
    )
    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "RUNTIME_UNAVAILABLE"


async def test_byo_ingestion_requires_a_runtime_plan(client, auth, session_factory, monkeypatch):
    _runtime(monkeypatch)
    headers, owner = await _owner(client, auth, session_factory, plan=None)
    await _brain(session_factory, owner, can_push=True)
    response = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(uuid4()),
            "media_type": "text/plain",
        },
    )
    assert response.status_code == 402
    assert response.json()["detail"]["code"] == "runtime_plan_required"


async def test_cross_user_cannot_ingest_a_private_byo_brain(client, auth, session_factory, monkeypatch):
    _runtime(monkeypatch)
    _, owner = await _owner(client, auth, session_factory)
    await _brain(session_factory, owner, can_push=True)
    bob = await onboard(client, auth, "bob")
    response = await client.post(
        "/api/runtime/v1/ingestions",
        headers=bob,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(uuid4()),
            "media_type": "text/plain",
        },
    )
    assert response.status_code == 403


async def test_write_capable_ingest_stages_on_the_empireo_draft_repository(
    client, auth, session_factory, monkeypatch
):
    _runtime(monkeypatch)
    headers, owner = await _owner(client, auth, session_factory)
    brain_id = await _brain(session_factory, owner, can_push=True)
    seen = {}

    async def mirrored(session, brain, tag, digest, key):
        seen["mirrored"] = (brain.repository, tag, digest)

    async def submit(url, resource, head, key, parameters, *, output=None, submission_id=None, registry_auth=None):
        seen["output"] = output
        seen["auth"] = registry_auth
        seen["source"] = resource.repository
        return {"job_id": uuid4().hex}

    monkeypatch.setattr("empireo_api.signing.mirror_external_head", mirrored)
    monkeypatch.setattr(gateway, "submit", submit)
    source_id = uuid4()
    from empireo_api.db.models import DraftSource

    async with session_factory() as session:
        session.add(
            DraftSource(
                id=source_id,
                user_id=owner,
                brain_id=brain_id,
                media_type="text/plain",
                digest=DIGEST,
                bucket="staged",
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await session.commit()
    response = await client.post(
        "/api/runtime/v1/ingestions",
        headers=headers,
        json={
            "owner": "alice",
            "project": "facultad",
            "brain": "book",
            "source_id": str(source_id),
            "media_type": "text/plain",
        },
    )
    assert response.status_code == 202, response.text
    assert seen["output"] == f"{settings.registry_host}/alice/facultad-book-draft"
    assert seen["source"] == "ghcr.io/acme/brain"
    assert seen["auth"] is None
    assert seen["mirrored"][0] == "ghcr.io/acme/brain"
    async with session_factory() as session:
        brain = await session.get(Brain, brain_id)
        assert brain.draft_repository == seen["output"]
        assert brain.repository == "ghcr.io/acme/brain"


async def test_expired_byo_drafts_are_removed_only_from_the_empireo_registry(session_factory, monkeypatch):
    monkeypatch.setattr(settings, "draft_retention_enabled", True)
    removed = []

    def remove(row, key):
        removed.append(row.repository)

    monkeypatch.setattr(retention, "remove_tag", remove)
    async with session_factory() as session:
        user = User(clerk_user_id="user_gc", handle="alice")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="facultad", name="Facultad")
        session.add(project)
        await session.flush()
        brain = Brain(
            project_id=project.id,
            slug="book",
            provider="external",
            repository="ghcr.io/acme/brain",
            draft_repository=f"{settings.registry_host}/alice/facultad-book-draft",
            external_can_push=True,
        )
        session.add(brain)
        await session.flush()
        job = RuntimeJob(user_id=user.id, brain_id=brain.id, tag="latest", manifest_digest=DIGEST, upstream_id=uuid4())
        session.add(job)
        await session.flush()
        session.add(
            DraftRetention(
                job_id=job.id,
                brain_id=brain.id,
                upstream_id=job.upstream_id,
                repository=brain.draft_repository,
                expires_at=datetime.now(UTC) - timedelta(minutes=1),
                next_attempt=datetime.now(UTC) - timedelta(minutes=1),
            )
        )
        await session.commit()
        count = await retention.collect(session, object())
    assert count == 1
    assert removed == [f"{settings.registry_host}/alice/facultad-book-draft"]
    assert all(not name.startswith("ghcr.io/") for name in removed)


def test_review_names_keep_the_cli_on_the_empireo_registry():
    project = SimpleNamespace(slug="facultad", owner=SimpleNamespace(handle="alice"))
    brain = SimpleNamespace(provider="external", slug="book", repository="ghcr.io/acme/brain")
    assert byo.review_repository(project, brain) == f"{settings.registry_host}/alice/facultad-book"
    assert byo.draft_name(project, brain) == f"{settings.registry_host}/alice/facultad-book-draft"


async def test_promotion_marks_stale_raced_and_immutable(monkeypatch):
    from empireo_api import signing

    class Result:
        def __init__(self, digest):
            self.digest = digest

    class Client:
        def __init__(self, digest):
            self.digest = digest

        async def resolve(self, repository, tag):
            return Result(self.digest)

    item = SimpleNamespace(
        status="publishing",
        draft_digest=DRAFT,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        dispatched_at=None,
        failure_code=None,
        repository="ghcr.io/acme/brain",
        confirmation="ssh",
        fingerprint="fp",
        id=uuid4(),
        snapshot="snap",
    )
    job = SimpleNamespace(tag="latest", manifest_digest=DIGEST, upstream_id=uuid4())
    brain = SimpleNamespace(
        provider="external",
        repository="ghcr.io/acme/brain",
        draft_repository="localhost:5050/alice/facultad-book-draft",
        project=SimpleNamespace(owner_user_id=uuid4(), members=[]),
        external_can_push=True,
    )

    async def claim(session, user, condition):
        return (job, brain, DIGEST, item)

    monkeypatch.setattr(signing, "claim", claim)
    monkeypatch.setattr(signing, "can_write", lambda project, user: True)

    async def accesses(session, brain, key, write=False):
        return SimpleNamespace(client=Client(DIGEST), repository=brain.repository), SimpleNamespace(
            client=Client(DRAFT), repository=brain.draft_repository
        )

    monkeypatch.setattr(signing, "_promotion_accesses", accesses)

    class Session:
        async def commit(self):
            return None

        async def get(self, *args, **kwargs):
            return None

        def add(self, row):
            return None

        async def close(self):
            return None

    async def owned():
        return True

    lock = SimpleNamespace(owned=owned, lost=False)

    async def stale_accesses(session, brain, key, write=False):
        return SimpleNamespace(client=Client("sha256:" + "ee" * 32), repository=brain.repository), SimpleNamespace(
            client=Client(DRAFT), repository=brain.draft_repository
        )

    monkeypatch.setattr(signing, "_promotion_accesses", stale_accesses)
    await signing.finish_external(
        Session(), SimpleNamespace(id=uuid4()), object(), "CODE", job, brain, item, SimpleNamespace(digest="sig"), lock
    )
    assert item.status == "stale"

    item.status = "publishing"
    item.dispatched_at = datetime.now(UTC)

    async def raced_accesses(session, brain, key, write=False):
        return SimpleNamespace(client=Client("sha256:" + "ff" * 32), repository=brain.repository), SimpleNamespace(
            client=Client(DRAFT), repository=brain.draft_repository
        )

    monkeypatch.setattr(signing, "_promotion_accesses", raced_accesses)
    recorded = []

    async def measure(*args, **kwargs):
        recorded.append(args[2] if len(args) > 2 else kwargs)

    monkeypatch.setattr(signing, "measure", measure)
    await signing.finish_external(
        Session(), SimpleNamespace(id=uuid4()), object(), "CODE", job, brain, item, SimpleNamespace(digest="sig"), lock
    )
    assert item.status == "failed"
    assert item.failure_code == "EXTERNAL_PROMOTION_RACED"
    assert recorded


def test_immutable_tag_errors_are_classified():
    from empireo_api.registries.providers.ecr import classify_ecr_error

    assert classify_ecr_error(400, b"ImageTagAlreadyExistsException: tag is immutable") == "EXTERNAL_TAG_IMMUTABLE"


def test_hosted_draft_names_are_unchanged():
    project = SimpleNamespace(slug="facultad", owner=SimpleNamespace(handle="alice"))
    brain = SimpleNamespace(
        provider="hosted", slug="book", repository=f"{settings.registry_host}/alice/facultad-book"
    )
    assert byo.draft_name(project, brain) == brain.repository + "-draft"
    assert byo.review_repository(project, brain) == brain.repository


async def test_removing_an_external_brain_marks_its_mirror_gone(session_factory):
    from empireo_api.brains import removal
    from empireo_api.db import RepositoryName

    async with session_factory() as session:
        user = User(clerk_user_id="user_rm", handle="alice")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="facultad", name="Facultad")
        session.add(project)
        await session.flush()
        staging = f"{settings.registry_host}/alice/facultad-book"
        draft = staging + "-draft"
        brain = Brain(
            project_id=project.id,
            slug="book",
            provider="external",
            repository="ghcr.io/acme/brain",
            draft_repository=draft,
            external_can_push=True,
        )
        session.add(brain)
        session.add(RepositoryName(name=staging))
        session.add(RepositoryName(name=draft))
        await session.commit()
        brain_id = brain.id
    async with session_factory() as session:
        await removal.delete_brain(session, brain_id)
        marks = dict((await session.execute(select(RepositoryName.name, RepositoryName.gone_at))).all())
    assert marks[staging] is not None
    assert marks[draft] is not None


async def test_require_write_rechecks_capability():
    project = SimpleNamespace(owner_user_id=uuid4())
    brain = SimpleNamespace(provider="external", external_can_push=False)
    settings.external_runtime_enabled = True
    try:
        with pytest.raises(HTTPException) as caught:
            await byo.require_write(None, project, brain)
        assert caught.value.detail["code"] == "EXTERNAL_WRITE_NOT_GRANTED"
    finally:
        settings.external_runtime_enabled = False
