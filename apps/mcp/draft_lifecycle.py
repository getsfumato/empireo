"""Loopback SDK smoke test for the optional draft service."""

import asyncio
import os
from uuid import uuid4

import httpx
from lifecycle import TOOLS
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run():
    resource = os.environ["MCP_RESOURCE"]
    assert resource.startswith("http://127.0.0.1:")
    for mode in ("PROFILE", "DRAFT"):
        headers = {"Authorization": "Bearer " + os.environ[mode]}
        async with (
            httpx.AsyncClient(headers=headers, trust_env=False) as http,
            streamable_http_client(resource, http_client=http) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            await session.initialize()
            tools = {t.name: t for t in (await session.list_tools()).tools}
            assert set(tools) == TOOLS | {
                "ingest_documents",
                "ingestion_status",
                "request_signature",
                "signature_request_status",
            }
            assert not tools["request_signature"].annotations.readOnlyHint
            for name in set(tools) - TOOLS:
                args = {"job_id": str(uuid4())}
                if name == "ingest_documents":
                    args = dict(
                        request_id=str(uuid4()), owner="alice", project="facultad", brain="missing", text="Example"
                    )
                result = await session.call_tool(name, args)
                assert result.isError and ("Consent required" if mode == "PROFILE" else "HTTP 404") in str(
                    result.content
                ), result
            if mode == "PROFILE":
                http.headers["Authorization"] = "Bearer " + os.environ["DRAFT"]
                await asyncio.sleep(10)
                refreshed = await session.call_tool("list_projects", {})
                assert not refreshed.isError, refreshed


if __name__ == "__main__":
    asyncio.run(run())
