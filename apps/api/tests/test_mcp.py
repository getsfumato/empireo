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
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from empireo_api.auth.mcp import READ_ROUTES
from empireo_api.settings import settings
from fastapi import Request
from fastapi.responses import RedirectResponse

from tests.test_projects import onboard
from tests.test_reader import BLOB, BLOCK
from tests.test_reader import installed as reader_fixture  # noqa: F401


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
