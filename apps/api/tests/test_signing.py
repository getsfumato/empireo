import os
from datetime import timedelta
from types import SimpleNamespace

import pytest
from empireo_api.db.base import utcnow
from empireo_api.signing import PinnedDraft, describe
from fastapi import HTTPException


async def test_moved_draft_is_rejected_inside_the_fetch():
    async def resolve(repository, tag):
        return SimpleNamespace(digest="another")

    client = PinnedDraft(SimpleNamespace(resolve=resolve), "expected")
    with pytest.raises(HTTPException) as exc:
        await client.resolve("repo", "tag")
    assert exc.value.status_code == 409


@pytest.mark.parametrize("state", ["stale", "expired", "pending", "rejected"])
def test_review_status(state):
    job = SimpleNamespace(id="job", tag="latest", manifest_digest="base")
    brain = SimpleNamespace(repository="repo")
    item = SimpleNamespace(
        confirmation="passkey",
        approved_at=None,
        status="rejected" if state == "rejected" else "pending",
        expires_at=utcnow() + timedelta(hours=-1 if state in ("expired", "rejected") else 1),
        id="item",
        code="code",
        repository="repo",
        draft_digest="draft",
        snapshot="head",
        failure_code=None,
    )
    described = describe((job, brain, "other" if state == "stale" else "base", item))
    assert described["status"] == state
    assert described["failure_code"] is None


def test_failed_promotion_keeps_its_code():
    job = SimpleNamespace(id="job", tag="latest", manifest_digest="base")
    brain = SimpleNamespace(repository="repo")
    item = SimpleNamespace(
        confirmation="ssh",
        approved_at=None,
        status="failed",
        expires_at=utcnow() + timedelta(hours=1),
        id="item",
        code="code",
        repository="repo",
        draft_digest="draft",
        snapshot="head",
        failure_code="EXTERNAL_PROMOTION_RACED",
    )
    described = describe((job, brain, "base", item))
    assert described["status"] == "failed"
    assert described["failure_code"] == "EXTERNAL_PROMOTION_RACED"


async def test_two_jobs_share_a_cold_install(session_factory, monkeypatch):
    import asyncio

    from empireo_api import jobs, locks
    from empireo_api.brains.reader.cache import ensure_install
    from empireo_api.db import BrainInstall

    digest = "sha256:" + "ab" * 32

    async def queued(manifest):
        assert manifest == digest

    async def held(kind, ident):
        return True

    monkeypatch.setattr(locks, "lock_held", held)
    monkeypatch.setattr(jobs, "queue_install", queued)

    async def prepare():
        async with session_factory() as session:
            brain = SimpleNamespace(repository="example.test/org/brain")
            row = await ensure_install(session, brain, "latest", digest, object())
            return row.state

    assert await asyncio.gather(prepare(), prepare()) == ["installing", "installing"]
    async with session_factory() as session:
        assert (await session.get(BrainInstall, digest)).state == "installing"


async def test_hosted_finish_approves_after_indexing_a_detached_brain(session_factory, monkeypatch):
    """Hosted finish() closes the session, then indexes; approval must still land and drop the fence."""
    from datetime import UTC, datetime
    from uuid import uuid4

    from empireo_api import signing
    from empireo_api.brains import indexer
    from empireo_api.brains.indexer import HeadData, IndexResult, SignatureData
    from empireo_api.db import Brain, Project, User
    from empireo_api.db.models import PublicationFence, RuntimeJob, SigningRequest
    from empireo_api.locks import reset_client
    from empireo_api.registry_token.keys import SigningKey
    from empireo_api.settings import settings
    from sqlalchemy import select

    redis_url = os.environ.get("EMPIREO_TEST_REDIS_URL", "redis://localhost:6379/15")
    monkeypatch.setattr(settings, "redis_url", redis_url)
    reset_client()
    monkeypatch.setattr(signing.promotion, "allowed", lambda *_: None)

    draft = "sha256:" + "dd" * 32
    snapshot = "sha256:" + "6f" * 32
    record = "sha256:" + "01" * 32
    repository = f"{settings.registry_host}/alice/facultad-simulacion"

    class Access:
        repository = ""

        class client:
            @staticmethod
            async def resolve(*_):
                return SimpleNamespace(digest=draft)

    monkeypatch.setattr(signing, "hosted_access", lambda *_, **__: Access())
    monkeypatch.setattr(
        signing.SignatureRecord,
        "model_validate",
        lambda *_: SimpleNamespace(digest=record),
    )
    monkeypatch.setattr(
        indexer,
        "fetch_index",
        lambda access, tags: IndexResult(
            heads={
                "latest": HeadData(
                    tag="latest",
                    manifest_digest=draft,
                    snapshot_digest=snapshot,
                    protocol_version=2,
                    schema_versions={},
                    trust_root_digest=None,
                    module_summary={},
                    history_count=1,
                    signatures=[
                        SignatureData("sha256:" + "e5" * 32, snapshot, "SHA256:x", ["commit"], record, "valid")
                    ],
                )
            },
            snapshots={},
            tags=["latest"],
        ),
    )

    async with session_factory() as session:
        user = User(clerk_user_id="sign-finish", handle="signfinish")
        session.add(user)
        await session.flush()
        project = Project(owner_user_id=user.id, slug="facultad", name="Facultad")
        session.add(project)
        await session.flush()
        brain = Brain(
            project_id=project.id,
            slug="simulacion",
            repository=repository,
            draft_repository=repository + "-draft",
            visibility="public",
        )
        session.add(brain)
        await session.flush()
        job = RuntimeJob(
            user_id=user.id,
            brain_id=brain.id,
            tag="latest",
            manifest_digest="sha256:" + "aa" * 32,
            upstream_id=uuid4(),
        )
        session.add(job)
        await session.flush()
        item = SigningRequest(
            code="abcd1234",
            job_id=job.id,
            repository=repository,
            draft_digest=draft,
            snapshot=snapshot,
            summary={},
            status="publishing",
            expires_at=datetime.now(UTC) + timedelta(hours=1),
            confirmation="ssh",
            signature={"placeholder": True},
            dispatched_at=utcnow(),
        )
        session.add(item)
        await session.flush()
        session.add(PublicationFence(request_id=item.id, repository=repository, tag="latest", draft_digest=draft))
        await session.commit()
        user_id, code = user.id, item.code

    async with session_factory() as session:
        user = await session.get(User, user_id)
        await signing.finish(session, user, SigningKey.generate("test"), code)
        request = (await session.execute(select(SigningRequest).where(SigningRequest.code == code))).scalar_one()
        assert request.status == "approved"
        assert await session.get(PublicationFence, repository) is None
    reset_client()
