"""Run an isolated MCP process against the test Empireo API and a PKCE fixture."""

import asyncio
import base64
import hashlib
import os
import secrets
import socket
import time
from pathlib import Path
from urllib.parse import parse_qs, urlencode

import httpx
import jwt
import pytest
import uvicorn
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from empireo_api.auth.mcp import READ_ROUTES
from empireo_api.settings import settings
from fastapi import Request
from fastapi.responses import RedirectResponse

from tests.test_projects import onboard
from tests.test_reader import BLOB, BLOCK
from tests.test_reader import installed as reader_fixture  # noqa: F401


@pytest.fixture
def credential_key(monkeypatch):
    monkeypatch.setattr(settings, "credential_key", Fernet.generate_key().decode())
    monkeypatch.setattr(settings, "credential_keys", [])


def keypair(tmp_path, monkeypatch):
    key = Ed25519PrivateKey.generate()
    public = tmp_path / "read.pub"
    public.write_bytes(
        key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    )
    monkeypatch.setattr(settings, "mcp_public_key_file", public)
    return key


async def test_read_boundary(app, client, auth, tmp_path, monkeypatch):
    key = keypair(tmp_path, monkeypatch)
    await onboard(client, auth, "alice")
    for method, route in READ_ROUTES:
        assert method.lower() in app.openapi()["paths"][route]

    def headers(target, ttl=25, sub="user_alice"):
        now = int(time.time())
        token = jwt.encode(
            dict(sub=sub, iss="empireo-mcp", aud="empireo-api-read", iat=now, exp=now + ttl, target=target),
            key,
            algorithm="EdDSA",
        )
        return {"Authorization": "Bearer empireo_mcp_" + token}

    path = "/api/projects/index"
    assert (await client.get(path, headers=headers("GET " + path))).is_success
    assert ("POST", "/api/b/{owner}/{project}/{brain}/search") in READ_ROUTES
    assert ("POST", "/api/b/{owner}/{project}/{brain}/explain") in READ_ROUTES
    for h in (headers("GET " + path, -1), headers("GET " + path, 100), headers("GET /api/me")):
        assert (await client.get(path, headers=h)).status_code == 401
    assert (await client.get(path, headers=headers("GET " + path, sub="unknown"))).status_code == 403
    assert (
        await client.post("/api/projects", headers=headers("POST /api/projects"), json={"slug": "oops"})
    ).status_code == 401


@pytest.mark.skipif(not os.getenv("MCP_TEST_PYTHON"), reason="requires standalone MCP environment")
async def test_lifecycle(app, client, auth, signer, tmp_path, monkeypatch, reader_fixture):  # noqa: F811
    fake, owner = reader_fixture
    resolve = fake.resolve

    def custom_record(block_id):
        row = resolve(block_id)
        row["payload"].update(repository="original-repo", error="original-error")
        return row

    monkeypatch.setattr(fake, "resolve", custom_record)
    await onboard(client, auth, "reader1")
    project = "/api/projects/alice/facultad/members"
    assert (
        await client.patch("/api/b/alice/facultad/simulacion", headers=owner, json={"visibility": "private"})
    ).is_success
    assert (await client.post(project, headers=owner, json={"handle": "reader1", "role": "reader"})).is_success
    await exercise_mcp(app, client, signer, tmp_path, monkeypatch, owner, project, BLOCK, BLOB, False)


async def exercise_mcp(app, client, signer, tmp_path, monkeypatch, owner, project, block_id, blob, hosted):
    private = tmp_path / "read.key"
    private.write_bytes(
        keypair(tmp_path, monkeypatch).private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    resource = "http://127.0.0.1:19872/mcp"
    challenges = {}

    @app.get("/.well-known/jwks.json")
    async def jwks():
        return signer.jwks

    @app.get("/.well-known/oauth-authorization-server")
    async def metadata():
        return dict(
            issuer=origin,
            authorization_endpoint=origin + "/authorize",
            token_endpoint=origin + "/token",
            response_types_supported=["code"],
            code_challenge_methods_supported=["S256"],
            scopes_supported=["profile"],
        )

    @app.get("/authorize")
    async def authorize(request: Request):
        q = request.query_params
        assert q["client_id"] == "fixture" and q["code_challenge_method"] == "S256"
        assert q["redirect_uri"] == "http://127.0.0.1:19873/callback" and q["resource"] == resource
        code = secrets.token_urlsafe(24)
        challenges[code] = q["code_challenge"]
        return RedirectResponse(q["redirect_uri"] + "?" + urlencode({"state": q["state"], "code": code}), 302)

    @app.post("/token")
    async def exchange(request: Request):
        form = parse_qs((await request.body()).decode())
        digest = hashlib.sha256(form["code_verifier"][0].encode()).digest()
        assert base64.urlsafe_b64encode(digest).decode().rstrip("=") == challenges.pop(form["code"][0])
        now = int(time.time())
        access = jwt.encode(
            dict(
                sub="user_reader1",
                iss=origin,
                aud=[resource],
                client_id="fixture",
                scope="profile",
                iat=now,
                exp=now + 120,
            ),
            signer.private_pem,
            algorithm="RS256",
            headers={"typ": "at+jwt", "kid": signer.kid},
        )
        return {"access_token": access, "token_type": "Bearer", "expires_in": 120, "scope": "profile"}

    api = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
    task = asyncio.create_task(api.serve(sockets=[sock]))
    env = dict(
        MCP_API_ORIGIN=origin,
        MCP_CLERK_ISSUER=origin,
        MCP_RESOURCE=resource,
        MCP_CLIENT_IDS="fixture",
        MCP_SIGNING_KEY_FILE=str(private),
    )

    async def start(*args, **kwargs):
        return await asyncio.create_subprocess_exec(
            os.environ["MCP_TEST_PYTHON"], *args, cwd=Path(__file__).resolve().parents[2] / "mcp", env=env, **kwargs
        )

    mcp = await start("-m", "uvicorn", "server:create_server", "--factory", "--port", "19872", "--no-access-log")
    agent = None
    try:
        async with httpx.AsyncClient(trust_env=False) as probe:
            for _ in range(100):
                try:
                    if (await probe.get(resource)).status_code == 401:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            else:
                pytest.fail("MCP startup timed out")
            metadata = await probe.get(resource.removesuffix("/mcp") + "/.well-known/oauth-protected-resource/mcp")
            assert metadata.status_code == 200
            assert metadata.json()["authorization_servers"] == [origin]
            assert metadata.json()["resource"] == resource
        now = int(time.time())
        payload = dict(
            sub="user_alice", iss=origin, aud=resource, client_id="fixture", scope="profile", iat=now, exp=now + 120
        )

        def signed(**override):
            return jwt.encode(
                {**payload, **override},
                signer.private_pem,
                algorithm="RS256",
                headers={"typ": "at+jwt", "kid": signer.kid},
            )

        async with httpx.AsyncClient(trust_env=False) as probe:
            for token in (
                signed(aud=origin),
                signed(aud=[resource, origin]),
                signed(client_id="foreign"),
                signed(exp=now - 1),
                signed(scope="other"),
                signer.token(),
            ):
                assert (await probe.post(resource, headers={"Authorization": "Bearer " + token})).status_code == 401
        if inspector := os.getenv("MCP_INSPECTOR"):
            process = await asyncio.create_subprocess_exec(
                inspector,
                "--cli",
                resource,
                "--transport",
                "http",
                "--header",
                "Authorization: Bearer " + signed(),
                "--method",
                "tools/list",
                stdout=asyncio.subprocess.PIPE,
            )
            output, _ = await asyncio.wait_for(process.communicate(), timeout=45)
            assert process.returncode == 0 and b"list_projects" in output and b"get_history" in output
        agent = await start(
            "lifecycle.py",
            block_id,
            blob,
            "hosted" if hosted else "offline",
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
        )
        assert await asyncio.wait_for(agent.stdout.readline(), 30) == b"REVOKE\n"
        assert (await client.delete(project + "/reader1", headers=owner)).is_success
        agent.stdin.write(b"ok\n")
        assert await asyncio.wait_for(agent.wait(), 20) == 0
        if not hosted:
            from unittest.mock import AsyncMock

            from empireo_api import mcp_drafts

            mcp.terminate()
            await mcp.wait()
            monkeypatch.setattr(mcp_drafts, "redis_client", AsyncMock())
            monkeypatch.setattr(settings, "mcp_draft_public_key_file", settings.mcp_public_key_file)
            env.update(MCP_DRAFTS_ENABLED="1", MCP_DRAFT_SIGNING_KEY_FILE=str(private), MCP_WEB_ORIGIN=origin)
            mcp = await start(
                "-m", "uvicorn", "server:create_server", "--factory", "--port", "19872", "--no-access-log"
            )
            async with httpx.AsyncClient(trust_env=False) as probe:
                for _ in range(100):
                    try:
                        if (await probe.get(resource)).status_code == 401:
                            break
                    except httpx.ConnectError:
                        pass
                    await asyncio.sleep(0.1)
            env.update(
                PROFILE=signed(exp=int(time.time()) + 9), DRAFT=signed(scope="profile drafts:write signatures:request")
            )
            agent = await start("draft_lifecycle.py")
            assert await asyncio.wait_for(agent.wait(), 30) == 0
    finally:
        for proc in (mcp, agent):
            if proc and proc.returncode is None:
                proc.terminate()
                await proc.wait()
        api.should_exit = True
        await task


async def test_compact_discovery(client, auth, session_factory):
    from empireo_api.db import Brain, Project
    from sqlalchemy import select

    owner = await onboard(client, auth, "alice")
    visitor = await onboard(client, auth, "visitor")
    assert (await client.post("/api/projects", headers=owner, json={"slug": "sample"})).is_success
    async with session_factory() as session:
        project = await session.scalar(select(Project))
        for i in range(60):
            session.add(
                Brain(
                    project_id=project.id,
                    slug=f"book{i:02}",
                    description="x" * 1500,
                    visibility="public" if i == 0 else "private",
                    repository=f"localhost:5050/alice/book{i:02}",
                )
            )
        await session.commit()
    assert len((await client.get("/api/projects", headers=owner)).content) > 65536
    assert (await client.get("/api/projects/index", headers=owner)).json() == [{"owner": "alice", "slug": "sample"}]
    path = "/api/projects/alice/sample/brains"
    page = await client.get(path, headers=owner, params={"limit": 2, "offset": 45})
    assert [b["slug"] for b in page.json()] == ["book45", "book46"]
    assert [b["slug"] for b in (await client.get(path, headers=visitor)).json()] == ["book00"]


async def test_delegated_draft_boundary(client, reader_fixture, monkeypatch, tmp_path, session_factory):  # noqa: F811
    import json
    from uuid import UUID

    from empireo_api import mcp_drafts
    from empireo_api.brains.reader import runtime
    from empireo_api.db.models import RuntimeJob

    from tests.test_reader import _expired_draft

    _, owner = reader_fixture
    _, sent, _ = await _expired_draft(client, monkeypatch, owner)
    key = keypair(tmp_path, monkeypatch)
    monkeypatch.setattr(settings, "mcp_draft_public_key_file", settings.mcp_public_key_file)
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    monkeypatch.setattr(runtime, "put_draft", lambda *args: None)
    seen = set()

    class Once:
        async def set(self, name, value, *, ex, nx):
            if name in seen:
                return False
            seen.add(name)
            return True

    async def once():
        return Once()

    monkeypatch.setattr(mcp_drafts, "redis_client", once)

    def call(op, data, **override):
        path = "/api/mcp/drafts/" + op
        payload = json.dumps(data).encode()
        now = int(time.time())
        claims = dict(
            sub="user_alice",
            iss="empireo-mcp",
            aud="empireo-api-drafts",
            client_id="test",
            scope=mcp_drafts.SCOPES[op],
            iat=now,
            exp=now + 28,
            target="POST " + path,
            body=hashlib.sha256(payload).hexdigest(),
            jti=secrets.token_hex(16),
        )
        token = jwt.encode({**claims, **override}, key, algorithm="EdDSA")
        return client.post(
            path,
            content=payload,
            headers={"Content-Type": "application/json", "Authorization": "Bearer empireo_mcp_" + token},
        )

    doc = dict(
        request_id="1082ba1e-1fb2-41b6-9c84-de4ab4a030a7",
        owner="alice",
        project="facultad",
        brain="simulacion",
        text="Hello",
    )
    op = "ingest_documents"
    for override in (
        dict(scope="profile"),
        dict(aud="empireo-api-read"),
        dict(body="bad"),
        dict(target="POST /api/projects"),
    ):
        assert (await call(op, doc, **override)).status_code == 401
    assert not sent
    send = httpx.AsyncHTTPTransport.handle_async_request
    attempts = []

    async def lost_ack(self, request):
        if request.method == "POST":
            attempts.append(request.headers["Idempotency-Key"])
            if len(attempts) == 1:
                raise httpx.ReadTimeout("Lost response")
        return await send(self, request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", lost_ack)
    pending = await call(op, doc)
    assert pending.json()["retry_same_request"]
    assert (await call(op, {**doc, "text": "Changed"})).status_code == 409
    response = await call(op, doc, jti="test-once")
    assert attempts == [pending.json()["job_id"]] * 2
    assert response.status_code == 200, response.text
    assert (await call(op, doc, jti="test-once")).status_code == 401
    body = {"job_id": response.json()["job_id"]}
    async with session_factory() as session:
        job = await session.get(RuntimeJob, UUID(body["job_id"]))
        upstream = json.loads(sent[0].content)
        assert upstream["config"]["actor"] == {"kind": "agent", "id": "empireo/mcp/" + job.mcp_actor}
        assert upstream["sign_with"] == [] and upstream["publish"] == "draft"
    assert (await call("ingestion_status", body)).json()["status"] == "queued"
    assert (await call("request_signature", body)).status_code == 409
    for op in ("ingestion_status", "request_signature", "signature_request_status"):
        assert (await call(op, body, client_id="other")).status_code == 404


@pytest.mark.skipif(not os.getenv("MCP_TEST_PYTHON"), reason="requires standalone MCP environment")
async def test_mcp_byo_search_explain_and_writes(
    app, client, auth, signer, session_factory, credential_key, monkeypatch, tmp_path
):
    """A real MCP process searches BYO brains and stages drafts without signing."""
    from uuid import UUID, uuid4

    from empireo_api import mcp_drafts
    from empireo_api.brains.reader import gateway, runtime
    from empireo_api.db import Brain, User
    from empireo_api.db.models import RuntimeJob, SigningRequest
    from sqlalchemy import select

    from tests.fake_registry import REGISTRY
    from tests.test_byo_drafts import _runtime as draft_runtime
    from tests.test_external import SECRET, _ok_runtime, _runtime, _seed

    source = Path(__file__).resolve().parents[2] / "mcp" / "server.py"
    text = source.read_text()
    assert "MCP_API_ORIGIN" in text
    assert "ghcr.io" not in text and "docker.io" not in text and "vitruvio.runtime" not in text
    assert "async def sign(" not in text and "async def approve(" not in text

    _runtime(monkeypatch)
    draft_runtime(monkeypatch)
    captured = []
    _ok_runtime(monkeypatch, captured)
    monkeypatch.setattr(settings, "draft_upload_endpoint", "https://s3.example")
    monkeypatch.setattr(settings, "draft_upload_access_key", "test")
    monkeypatch.setattr(settings, "draft_upload_secret_key", "test")
    monkeypatch.setattr(runtime, "put_draft", lambda *args: None)

    async def redis_once():
        client_redis = type("Once", (), {})()
        seen: set[str] = set()

        async def set_(name, value, *, ex, nx):
            if name in seen:
                return False
            seen.add(name)
            return True

        client_redis.set = set_
        return client_redis

    monkeypatch.setattr(mcp_drafts, "redis_client", redis_once)

    async def mirrored(session, brain, tag, digest, key):
        return None

    original_submit = gateway.submit

    async def submit(url, resource, head, key, parameters, *, output=None, submission_id=None, registry_auth=None):
        if parameters.get("publish") == "draft":
            assert parameters["sign_with"] == []
            return {"job_id": uuid4().hex}
        return await original_submit(
            url,
            resource,
            head,
            key,
            parameters,
            output=output,
            submission_id=submission_id,
            registry_auth=registry_auth,
        )

    async def draft_status(job, output):
        return {"status": "queued"}

    monkeypatch.setattr("empireo_api.signing.mirror_external_head", mirrored)
    monkeypatch.setattr(gateway, "submit", submit)
    monkeypatch.setattr(gateway, "draft_status", draft_status)

    alice = await onboard(client, auth, "alice")
    await onboard(client, auth, "bob")
    assert (await client.post("/api/projects", json={"slug": "facultad"}, headers=alice)).status_code == 201
    REGISTRY.realm_hosts["registry-1.docker.io"] = "auth.docker.io"
    REGISTRY.expected_basic["ghcr.io"] = ("alex", SECRET)
    cred = (
        await client.post(
            "/api/me/registry-credentials",
            json={"host": "ghcr.io", "username": "alex", "token": SECRET, "provider": "ghcr"},
            headers=alice,
        )
    ).json()
    await _seed(session_factory, repository="docker.io/acme/public", visibility="public", slug="public")
    await _seed(
        session_factory,
        repository="ghcr.io/acme/secret",
        visibility="private",
        credential_id=cred["id"],
        slug="secret",
    )
    writable_id = await _seed(
        session_factory,
        repository="ghcr.io/acme/writable",
        visibility="private",
        credential_id=cred["id"],
        slug="writable",
    )
    async with session_factory() as session:
        writable = await session.get(Brain, writable_id)
        writable.external_can_push = True
        readonly = await session.scalar(select(Brain).where(Brain.slug == "secret"))
        readonly.external_can_push = False
        await session.commit()

    # The MCP process signs API calls with the same key the API already trusts.
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

    signing_key = Ed25519PrivateKey.generate()
    public = tmp_path / "mcp.pub"
    public.write_bytes(
        signing_key.public_key().public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
        )
    )
    monkeypatch.setattr(settings, "mcp_public_key_file", public)
    monkeypatch.setattr(settings, "mcp_draft_public_key_file", public)
    key_file = tmp_path / "mcp.key"
    key_file.write_bytes(
        signing_key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )

    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
    resource = "http://127.0.0.1:19874/mcp"

    @app.get("/.well-known/jwks.json")
    async def jwks():
        return signer.jwks

    api = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
    task = asyncio.create_task(api.serve(sockets=[sock]))
    env = dict(
        os.environ,
        MCP_API_ORIGIN=origin,
        MCP_CLERK_ISSUER=origin,
        MCP_RESOURCE=resource,
        MCP_CLIENT_IDS="fixture",
        MCP_SIGNING_KEY_FILE=str(key_file),
        MCP_DRAFTS_ENABLED="1",
        MCP_DRAFT_SIGNING_KEY_FILE=str(key_file),
        MCP_WEB_ORIGIN=origin,
        PUBLIC_BRAIN="public",
        PRIVATE_BRAIN="secret",
        READONLY_BRAIN="secret",
        WRITABLE_BRAIN="writable",
    )
    now = int(time.time())

    def token(sub, scope):
        return jwt.encode(
            dict(sub=sub, iss=origin, aud=resource, client_id="fixture", scope=scope, iat=now, exp=now + 120),
            signer.private_pem,
            algorithm="RS256",
            headers={"typ": "at+jwt", "kid": signer.kid},
        )

    env["DRAFT"] = token("user_alice", "profile drafts:write signatures:request")
    env["STRANGER"] = token("user_bob", "profile")
    mcp = await asyncio.create_subprocess_exec(
        os.environ["MCP_TEST_PYTHON"],
        "-m",
        "uvicorn",
        "server:create_server",
        "--factory",
        "--port",
        "19874",
        "--no-access-log",
        cwd=Path(__file__).resolve().parents[2] / "mcp",
        env=env,
    )
    agent = None
    try:
        async with httpx.AsyncClient(trust_env=False) as probe:
            for _ in range(100):
                try:
                    if (await probe.get(resource)).status_code == 401:
                        break
                except httpx.ConnectError:
                    pass
                await asyncio.sleep(0.1)
            else:
                pytest.fail("MCP startup timed out")
        agent = await asyncio.create_subprocess_exec(
            os.environ["MCP_TEST_PYTHON"],
            "byo_lifecycle.py",
            cwd=Path(__file__).resolve().parents[2] / "mcp",
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(agent.communicate(), 45)
        assert agent.returncode == 0, stderr.decode() or stdout.decode()
        job_id = UUID(stdout.decode().strip())
        async with session_factory() as session:
            job = await session.get(RuntimeJob, job_id)
            owner = (await session.execute(select(User).where(User.handle == "alice"))).scalar_one()
            assert job is not None and job.user_id == owner.id and job.brain_id == writable_id
            assert job.mcp_actor
            assert await session.scalar(select(SigningRequest).where(SigningRequest.job_id == job_id)) is None
    finally:
        for proc in (mcp, agent):
            if proc and proc.returncode is None:
                proc.terminate()
                await proc.wait()
        api.should_exit = True
        await task
