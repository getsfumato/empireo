"""Opt-in Docker Desktop integration, using disposable keys, registry and proxy.

Set EMPIREO_TEST_DATABASE_URL to a disposable database and VITRUVIO_TEST_PYTHON
to the interpreter with Vitruvio and SDK 0.11+ installed. Run from repo root.
Set EMPIREO_LONG_TRANSFER=1 to exercise four chunks across three one-minute expiries.
"""

import asyncio
import json
import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path

import pytest
import uvicorn
from empireo_api.db import ProjectMember
from empireo_api.settings import settings
from httpx import AsyncClient
from sqlalchemy import select

from tests.test_registry_token import basic, token_access
from tests.test_registry_token import world as world


@pytest.mark.skipif(
    not os.getenv("VITRUVIO_TEST_PYTHON") or not os.getenv("EMPIREO_TEST_DATABASE_URL"),
    reason="requires an explicit test DB and Vitruvio interpreter on Docker Desktop",
)
async def test_long(app, client, world, session_factory, tmp_path, monkeypatch):
    ttl = 60 if os.getenv("EMPIREO_LONG_TRANSFER") == "1" else 2
    monkeypatch.setattr(settings, "token_ttl_seconds", ttl)

    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True).strip()

    with ExitStack() as stack:

        def run(*args):
            cid = docker("run", "-d", "--rm", *args)
            stack.callback(subprocess.run, ["docker", "rm", "-f", cid], check=False)
            return cid

        (tmp_path / "jwks.json").write_text(json.dumps(app.state.token_signing_key.jwks()))
        (tmp_path / "config.yml").write_text(Path("infra/registry/config.yml").read_text().split("notifications:")[0])
        sock = stack.enter_context(socket.socket())
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
        sockets = [sock]
        mounts = []
        origin = f"http://host.docker.internal:{port}"
        if sys.platform == "linux":
            # Share only the test callback socket, including with rootless Docker.
            local = stack.enter_context(socket.socket(socket.AF_UNIX))
            path = tmp_path / "api.sock"
            local.bind(str(path))
            path.chmod(0o666)  # parent directory is private to pytest
            mounts = ["-v", f"{path}:/tmp/api.sock:ro"]
            origin = "http://unix:/tmp/api.sock:"
            sockets.append(local)
        task = asyncio.create_task(server.serve(sockets=sockets))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    await asyncio.sleep(0.05)
            reg = run(
                "-p",
                "127.0.0.1::5050",
                "-e",
                "REGISTRY_HTTP_ADDR=127.0.0.1:5000",
                "-e",
                f"REGISTRY_AUTH_TOKEN_REALM=http://127.0.0.1:{port}/v2/token",
                "-v",
                f"{tmp_path}/config.yml:/etc/distribution/config.yml:ro",
                "-v",
                f"{tmp_path}/jwks.json:/etc/registry/jwks.json:ro",
                "registry:3",
                "serve",
                "/etc/distribution/config.yml",
            )
            run(
                "--network",
                f"container:{reg}",
                "-v",
                f"{Path.cwd()}/infra/registry/proxy.conf.template:/etc/nginx/templates/default.conf.template:ro",
                "-e",
                f"EMPIREO_AUTH_ORIGIN={origin}",
                "-e",
                "EMPIREO_REGISTRY_ORIGIN=http://127.0.0.1:5000",
                *mounts,
                "nginx:alpine",
            )
            endpoint = docker("port", reg, "5050/tcp")
            await asyncio.sleep(2)
            proc = await asyncio.create_subprocess_exec(
                os.environ["VITRUVIO_TEST_PYTHON"],
                "infra/scripts/slow_upload.py",
                endpoint,
                str(ttl + 1),
                stdin=asyncio.subprocess.PIPE,
            )
            try:
                await asyncio.wait_for(proc.communicate((world["alice"] + "\n").encode()), 240)
                assert proc.returncode == 0
            finally:
                if proc.returncode is None:
                    proc.kill()
                    await proc.wait()
            # Revoke a reader grant after issuance. New grants must stop immediately.
            scope = ["repository:alice/proj-priv:pull"]
            reader = basic("bob", world["bob"])
            previous = (await token_access(client, scope, reader)).json()["token"]
            async with session_factory() as session:
                member = (await session.execute(select(ProjectMember))).scalar_one()
                await session.delete(member)
                await session.commit()
            fresh = (await token_access(client, scope, reader)).json()["token"]
            async with AsyncClient(base_url=f"http://{endpoint}") as http:
                url = "/v2/alice/proj-priv/tags/list"
                denied = await http.get(url, headers={"Authorization": f"Bearer {fresh}"})
                assert denied.status_code == 401
                await asyncio.sleep(ttl)
                expired = await http.get(url, headers={"Authorization": f"Bearer {previous}"})
                assert expired.status_code == 401
        finally:
            server.should_exit = True
            await task
