"""Run the isolated, released CLI against the test API. Only login storage is stubbed."""

import asyncio
import json
import os
import socket

import uvicorn

CLIENT = """
import sys
from vitruvio.cli.commands import empireo
from vitruvio.cli.main import main

origin, token = sys.argv[1], sys.stdin.read()
empireo._inbox = lambda host: (origin + "/api/signing-requests", token, "unused")
raise SystemExit(main(["--json", "empireo", *sys.argv[2:]]))
"""


async def exercise(app, owner_token, other_token, expected):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))

        async def run(token, *args):
            process = await asyncio.create_subprocess_exec(
                os.environ["RELEASED_CLIENT"],
                "-I",
                "-c",
                CLIENT,
                origin,
                *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
            )
            try:
                out, _ = await asyncio.wait_for(process.communicate(token.encode()), timeout=35)
            finally:
                if process.returncode is None:
                    process.kill()
                    await process.wait()
            assert process.returncode == 0
            assert token.encode() not in out
            return json.loads(out)["data"]

        try:
            for _ in range(100):
                if server.started:
                    break
                await asyncio.sleep(0.05)
            assert server.started
            assert await run(owner_token, "signer", "start", "--once") == {"codes": expected}
            assert await run(other_token, "requests") == {"requests": []}
            assert await run(other_token, "signer", "status") == {"status": "unpaired"}
        finally:
            server.should_exit = True
            await task
