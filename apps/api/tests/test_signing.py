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
