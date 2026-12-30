from datetime import timedelta

from empireo_api import paired_signers
from empireo_api.brains.indexer import apply_index
from empireo_api.db import Brain, PersonalAccessToken, User
from empireo_api.db.base import utcnow
from empireo_api.db.models import RuntimeJob, SigningRequest
from empireo_api.settings import settings
from empireo_api.tokens.service import mint
from sqlalchemy import select, update

from tests.test_index import result
from tests.test_projects import onboard

BASE = "/api/cli/signer"


async def test_signer_notification_lifecycle(app, client, auth, session_factory, monkeypatch):
    origin = "https://example.test"
    monkeypatch.setattr(settings, "public_api_url", origin + "/api")
    alice = {**await onboard(client, auth, "alice"), "origin": origin}
    bob = {**await onboard(client, auth, "bob"), "origin": origin}
    await client.post("/api/projects", headers=alice, json={"slug": "sample"})
    await client.post("/api/projects/alice/sample/brains", headers=alice, json={"slug": "demo"})
    login, another = mint(), mint()
    cli = {"Authorization": "Bearer " + login.plain}
    other = {"Authorization": "Bearer " + another.plain}
    async with session_factory() as session:
        uid = await session.scalar(select(User.id).where(User.handle == "alice"))
        for token in (login, another):
            session.add(
                PersonalAccessToken(
                    user_id=uid,
                    client="cli",
                    name="test",
                    prefix=token.prefix,
                    token_hash=token.token_hash,
                    scopes=["api:write", "registry:write"],
                )
            )
        brain = await session.scalar(select(Brain).where(Brain.slug == "demo"))
        brain.draft_repository = "example.test/draft"
        indexed = result()
        await apply_index(session, brain, indexed)
        for i in range(54):
            job = RuntimeJob(
                user_id=uid,
                brain_id=brain.id,
                tag="latest",
                manifest_digest=indexed.heads["latest"].manifest_digest if i != 51 else "stale",
            )
            session.add(job)
            await session.flush()
            session.add(
                SigningRequest(
                    job_id=job.id,
                    repository=brain.repository,
                    code=f"{i:016X}",
                    snapshot="snapshot",
                    draft_digest="draft",
                    summary={},
                    expires_at=utcnow() + timedelta(hours=-1 if i == 52 else 1),
                    status="rejected" if i == 53 else "pending",
                )
            )
        await session.commit()
    assert (await client.post(BASE + "/pair", headers=alice)).status_code == 401

    async def begin():
        started = await client.post(BASE + "/pair", headers=cli)
        assert started.headers["cache-control"] == "private, no-store"
        return {"code": started.json()["code"]}

    async def confirm(body, headers):
        return await client.post(BASE + "/confirm", headers=headers, json=body)

    first = await begin()
    with monkeypatch.context() as patch:
        patch.setattr(paired_signers, "utcnow", lambda: utcnow() + timedelta(minutes=6))
        assert (await confirm(first, alice)).status_code == 404
    code = await begin()
    assert (await confirm(first, alice)).status_code == 404
    assert (await confirm(code, bob)).status_code == 404
    assert (await confirm(code, {**alice, "origin": "https://other.test"})).status_code == 403
    assert (await confirm(code, alice)).is_success
    assert (await confirm(code, alice)).status_code == 404
    status = (await client.get(BASE + "/status", headers=cli)).json()
    assert status["pairing"] and not status["pending"]

    async def poll(headers=cli, **params):
        return await client.get(BASE + "/poll", headers=headers, params={"pairing": status["pairing"], **params})

    assert (await poll(other)).status_code == 403
    import os

    if os.getenv("RELEASED_CLIENT"):
        from tests.released_signer import exercise

        async with session_factory() as session:
            bob_id = await session.scalar(select(User.id).where(User.handle == "bob"))
            device = mint()
            session.add(
                PersonalAccessToken(
                    user_id=bob_id,
                    client="cli",
                    name="other",
                    prefix=device.prefix,
                    token_hash=device.token_hash,
                    scopes=["api:write", "registry:write"],
                )
            )
            await session.commit()
        await exercise(app, login.plain, device.plain, [f"{i:016X}" for i in range(51)])
    page = (await poll()).json()
    assert page == {"codes": [f"{i:016X}" for i in range(50)], "more": True}
    assert (await poll(after=page["codes"][-1])).json() == {"codes": [f"{50:016X}"], "more": False}
    async with session_factory() as session:
        await session.execute(update(SigningRequest).values(status="rejected"))
        await session.commit()

    async def disconnect(_):
        assert (await client.delete(BASE + "/pair", headers=cli)).is_success

    with monkeypatch.context() as patch:
        from types import SimpleNamespace

        patch.setattr(paired_signers, "asyncio", SimpleNamespace(sleep=disconnect))
        assert (await poll(wait=1)).status_code == 403
    assert (await confirm(await begin(), alice)).is_success
    assert (await poll()).status_code == 403
    status = (await client.get(BASE + "/status", headers=cli)).json()
    assert (await poll(wait=0)).json() == {"codes": [], "more": False}
    async with session_factory() as session:
        await session.execute(update(PersonalAccessToken).values(revoked_at=utcnow()))
        await session.commit()
    assert (await poll()).status_code == 401
