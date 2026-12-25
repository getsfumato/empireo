"""Opt-in acceptance against an authenticated registry and an isolated query process."""

import asyncio
import json
import os
import subprocess
import time
from dataclasses import asdict
from pathlib import Path

import httpx
import oras.provider
import pytest
from boltzmann.distribution.oras_client import OrasRegistryClient
from boltzmann.ingest.register import RegistrationRequest
from empireo_api.brains.clients import hosted_access
from empireo_api.brains.indexer import apply_index, fetch_index
from empireo_api.brains.reader.service import install, install_root
from empireo_api.db import Brain, BrainInstall
from empireo_api.db.models import UsageEvent
from empireo_api.proposals import planner, router
from empireo_api.registry_token.keys import mint
from empireo_api.settings import settings
from sqlalchemy import select

from tests.test_projects import onboard

pytestmark = pytest.mark.skipif(not os.getenv("CONTRACT_REGISTRY"), reason="requires isolated runtime-contract job")
BASE = "/api/b/alice/project/book"
HOST = "localhost:15988"


@pytest.fixture
def registry(app, tmp_path, monkeypatch):
    for name, value in {
        "registry_host": HOST,
        "registry_insecure": True,
        "cache_dir": tmp_path / "cache",
        "media_dir": tmp_path / "media",
        "runtime_token": os.environ["VITRUVIO_SERVER_AUTH_TOKEN"],
        "runtime_ca_file": Path(os.environ["CONTRACT_CA"]),
        "pinned_search_url": "",
        "pinned_explain_url": "",
    }.items():
        monkeypatch.setattr(settings, name, value)
    jwks = tmp_path / "jwks.json"
    jwks.write_text(json.dumps(app.state.token_signing_key.jwks()))
    config = tmp_path / "registry.json"
    config.write_text(
        json.dumps(
            {
                "version": "0.1",
                "storage": {"filesystem": {"rootdirectory": str(tmp_path / "store")}},
                "http": {"addr": "127.0.0.1:15988"},
                "auth": {
                    "token": {
                        "issuer": settings.token_issuer,
                        "service": settings.token_service,
                        "realm": "http://localhost:15988/token",
                        "jwks": str(jwks),
                        "signingalgorithms": ["EdDSA"],
                    }
                },
            }
        )
    )
    process = subprocess.Popen([os.environ["CONTRACT_REGISTRY"], "serve", str(config)], stdout=subprocess.DEVNULL)
    try:
        for _ in range(50):
            assert process.poll() is None
            try:
                assert httpx.get(f"http://{HOST}/v2/", trust_env=False).status_code == 401
                break
            except httpx.ConnectError:
                time.sleep(0.1)
        else:
            pytest.fail("registry startup timeout")
        yield app.state.token_signing_key
    finally:
        process.terminate()
        process.wait(timeout=10)


async def publish(repository, key, root, *, marker=None):
    from check_platform import PLAIN_TEXT, signed_brain

    token = mint(
        key,
        issuer=settings.token_issuer,
        audience=settings.token_service,
        subject="fixture",
        access=[{"type": "repository", "name": repository.split("/", 1)[1], "actions": ["pull", "push"]}],
        ttl_seconds=120,
    )
    remote = oras.provider.Registry(hostname=HOST, insecure=True, auth_backend="token")
    remote.auth.set_token_auth(token.token)
    client = OrasRegistryClient(insecure=True, registry=remote)
    brain, actor, signer = signed_brain(root)
    request = RegistrationRequest(actor=actor, media_type="text/markdown", normalize_with=PLAIN_TEXT.name)
    brain.register(b"# Platform notes\nMore platform content.\n", request)
    if marker is not None:
        name, sentinels = marker
        registration = brain.register(f"# platform sentinel {name}\n".encode(), request)
        sentinels[name] = str(registration.block_id)
    brain.sign(signer)
    await brain.push(client, repository, "latest")
    brain.register(b"# Proposed addition\n", request)
    brain.sign(signer)
    await brain.push(client, repository, "offer")
    return brain, client


async def snapshot(client, owner, repository):
    async def get(path):
        result = await client.get(BASE + path, headers=owner)
        assert result.status_code == 200, (path, result.status_code)
        return result

    rows = (await get("/modules/canonical/blocks")).json()["rows"]
    item = rows[0]
    output = [rows]
    for path in ("", "/history", "/catalog", "/blocks/" + item["block_id"]):
        output.append((await get(path)).json())
    output.append((await get("/content/" + item["blob"])).content)
    response = await client.post(
        BASE + "/proposals",
        headers=owner,
        json={
            "title": "Contract preview",
            "source_repository": repository,
            "source_tag": "offer",
            "target_branch": "latest",
        },
    )
    assert response.is_success, response.text
    preview = (await get("/proposals/" + str(response.json()["number"]))).json()
    assert preview["state"] == "planned", preview["error"]
    assert preview["plan_summary"]
    output.append(preview["plan_summary"])
    return output


async def test_private_contract(app, signer, client, auth, registry, session_factory, monkeypatch, tmp_path):
    owner = await onboard(client, auth, "alice")
    reader = await onboard(client, auth, "reader1")
    project = "/api/projects/alice/project"
    assert (await client.post("/api/projects", headers=owner, json={"slug": "project"})).is_success
    assert (
        await client.post(project + "/brains", headers=owner, json={"slug": "book", "visibility": "private"})
    ).is_success
    async with session_factory() as session:
        brain = (await session.execute(select(Brain))).scalar_one()
        ref = brain.repository
        offered, publisher = await publish(ref, registry, tmp_path)
        access = hosted_access(ref, registry)
        index = await asyncio.to_thread(fetch_index, access, ["latest"])
        await apply_index(session, brain, index)
        digest = index.heads["latest"].manifest_digest
        result = await asyncio.to_thread(install, access, "latest", digest)
        root = install_root(ref, digest)
        fields = asdict(result)
        fields.pop("warnings", None)
        session.add(BrainInstall(repository=ref, tag="latest", path=str(root), state="ready", **fields))
        await session.commit()

    async def schedule(proposal):
        async with session_factory() as db:
            await planner.plan_proposal(db, await db.merge(proposal), registry)

    monkeypatch.setattr(router, "schedule_plan", schedule)
    before = await snapshot(client, owner, ref)

    async def query(user, operation="search"):
        return await client.post(BASE + "/" + operation, headers=user, json={"text": "platform"})

    for op in ("search", "explain"):
        assert (await query(owner, op)).status_code == 503
        monkeypatch.setattr(settings, "pinned_" + op + "_url", "https://localhost:18443/v1/" + op)
        assert (await query(reader, op)).status_code == 404

    assert (
        await client.post(project + "/members", headers=owner, json={"handle": "reader1", "role": "reader"})
    ).is_success
    one, two, plan = await asyncio.gather(query(owner), query(reader), query(reader, "explain"))
    for response in (one, two, plan):
        assert response.is_success, response.text
        assert response.headers["cache-control"] == "private, no-store"
    assert plan.json()["manifest_digest"] == digest
    assert plan.json()["explanation"]["chosen"]["operators"]
    assert one.json()["matches"] == two.json()["matches"]
    assert "SEMANTIC_RANKING_UNAVAILABLE" in one.json()["warnings"]
    assert len(one.json()["matches"]) >= 2
    local = """
import json,sys
from pathlib import Path
from vitruvio.kernel import resolve
from vitruvio.runtime import BrainService
service = BrainService(resolve(brain=Path(sys.argv[1]),actor_id="test@example.org"))
print(json.dumps([m["block_id"] for m in service.search(text="platform")["matches"]]))
"""
    if os.getenv("CONTRACT_PYTHON"):
        command = [os.environ["CONTRACT_PYTHON"], "-c", local, str(root / "brain")]
    else:
        command = [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{root}:/fixture:ro",
            "--entrypoint",
            "sh",
            "query-contract",
            "-ec",
            'cp -R /fixture/brain /tmp/local && python -c "$1" /tmp/local',
            "sh",
            local,
        ]
    ranking = json.loads(subprocess.check_output(command))
    assert ranking == [m["block_id"] for m in one.json()["matches"]]
    with monkeypatch.context() as rotated:
        rotated.setattr(settings, "runtime_token", "obsolete")
        assert (await query(owner)).status_code == 502
    for operation in ("search", "explain"):
        response = await client.post(
            "/api/runtime/v1/" + operation,
            headers=owner,
            json={"owner": "alice", "project": "project", "brain": "book", "text": "platform"},
        )
        assert response.is_success and response.json()["manifest_digest"] == digest
    after = await snapshot(client, owner, ref)
    # Reading an install updates its last-use timestamp.
    for value in (before, after):
        value[1]["install"].pop("updated_at", None)
    assert before == after
    hosted = bool(os.getenv("MCP_TEST_PYTHON"))
    if hosted:
        from tests.test_mcp import exercise_mcp

        row = before[0][0]
        await exercise_mcp(
            app, client, signer, tmp_path, monkeypatch, owner, project + "/members", row["block_id"], row["blob"], True
        )
    else:
        assert (await client.delete(project + "/members/reader1", headers=owner)).is_success
    assert (await query(reader)).status_code == 404
    await offered.push(publisher, ref, "latest")
    for operation in ("search", "explain"):
        moved = await query(owner, operation)
        assert moved.status_code == 409 and moved.json()["detail"]["code"] == "MANIFEST_CHANGED"
    async with session_factory() as db:
        events = (await db.scalars(select(UsageEvent))).all()
        assert sorted(event.name for event in events) == ["query.explain"] * (2 + hosted) + ["query.search"] * (
            3 + hosted
        )
        assert all(event.details["billable"] is False for event in events)


async def test_two_private_owners(client, auth, registry, session_factory, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "pinned_search_url", "https://localhost:18443/v1/search")
    owners = {}
    digests = {}
    sentinels = {}
    for name in ("alpha", "beta"):
        headers = owners[name] = await onboard(client, auth, name)
        assert (await client.post("/api/projects", headers=headers, json={"slug": "private"})).is_success
        assert (
            await client.post(
                f"/api/projects/{name}/private/brains", headers=headers, json={"slug": "book", "visibility": "private"}
            )
        ).is_success
        async with session_factory() as session:
            book = await session.scalar(select(Brain).where(Brain.repository.like(f"%/{name}/%")))
            folder = tmp_path / name
            folder.mkdir()
            await publish(book.repository, registry, folder, marker=(name, sentinels))
            access = hosted_access(book.repository, registry)
            index = await asyncio.to_thread(fetch_index, access, ["latest"])
            await apply_index(session, book, index)
            digests[name] = index.heads["latest"].manifest_digest
            await session.commit()
    assert digests["alpha"] != digests["beta"]

    async def read(user, name):
        response = await client.post(
            f"/api/b/{name}/private/book/search", headers=owners[user], json={"text": "platform"}
        )
        if user == name:
            assert response.status_code == 200, response.text
            assert response.json()["manifest_digest"] == digests[name]
            matches = {m["block_id"] for m in response.json()["matches"]}
            assert matches.intersection(sentinels.values()) == {sentinels[name]}
        else:
            assert response.status_code == 404
            assert digests[name] not in response.text

    for _ in range(2):
        await asyncio.gather(*(read(user, name) for user in owners for name in owners))
