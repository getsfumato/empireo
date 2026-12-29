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
        status="rejected" if state == "rejected" else "pending",
        expires_at=utcnow() + timedelta(hours=-1 if state in ("expired", "rejected") else 1),
        id="item",
        code="code",
        repository="repo",
        draft_digest="draft",
        snapshot="head",
    )
    assert describe((job, brain, "other" if state == "stale" else "base", item))["status"] == state
