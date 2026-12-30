"""Loopback BYO MCP checks: search, explain, drafts, and no signing."""

import asyncio
import json
import os
from uuid import uuid4

import httpx
from lifecycle import TOOLS
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

RESOURCE = os.environ["MCP_RESOURCE"]
DRAFT_TOOLS = TOOLS | {
    "ingest_documents",
    "ingestion_status",
    "request_signature",
    "signature_request_status",
}


async def with_session(token, run):
    headers = {"Authorization": "Bearer " + token}
    async with (
        httpx.AsyncClient(headers=headers, trust_env=False) as http,
        streamable_http_client(RESOURCE, http_client=http) as (read, write, _),
        ClientSession(read, write) as session,
    ):
        await session.initialize()
        return await run(session)


def text_of(result):
    return " ".join(getattr(part, "text", str(part)) for part in result.content)


async def search_and_explain(session, slug):
    args = {"owner": "alice", "project": "facultad", "brain": slug, "text": "platform"}
    for name in ("search", "explain"):
        result = await session.call_tool(name, args)
        assert not result.isError, (name, slug, text_of(result))
        body = text_of(result)
        assert "manifest_digest" in body, (name, slug, body)


async def run():
    assert RESOURCE.startswith("http://127.0.0.1:")
    public = os.environ["PUBLIC_BRAIN"]
    private = os.environ["PRIVATE_BRAIN"]
    readonly = os.environ["READONLY_BRAIN"]
    writable = os.environ["WRITABLE_BRAIN"]

    async def as_owner(session):
        tools = {tool.name for tool in (await session.list_tools()).tools}
        assert tools == DRAFT_TOOLS
        assert "sign" not in tools and "approve" not in tools
        await search_and_explain(session, public)
        await search_and_explain(session, private)
        refused = await session.call_tool(
            "ingest_documents",
            {
                "owner": "alice",
                "project": "facultad",
                "brain": readonly,
                "request_id": str(uuid4()),
                "text": "Read only",
            },
        )
        assert refused.isError and "403" in text_of(refused), text_of(refused)
        accepted = await session.call_tool(
            "ingest_documents",
            {
                "owner": "alice",
                "project": "facultad",
                "brain": writable,
                "request_id": str(uuid4()),
                "text": "Write capable",
            },
        )
        assert not accepted.isError, text_of(accepted)
        job = json.loads(accepted.content[0].text)
        assert job["job_id"] and job["status"] == "queued"
        status = await session.call_tool("ingestion_status", {"job_id": job["job_id"]})
        assert not status.isError, text_of(status)
        review = await session.call_tool("request_signature", {"job_id": job["job_id"]})
        # Agents can ask for a human review. They never sign, and an unfinished draft is not signed.
        assert review.isError and "409" in text_of(review), text_of(review)
        return job["job_id"]

    async def as_stranger(session):
        denied = await session.call_tool(
            "search",
            {"owner": "alice", "project": "facultad", "brain": private, "text": "platform"},
        )
        assert denied.isError and "404" in text_of(denied), text_of(denied)
        hidden = await session.call_tool(
            "explain",
            {"owner": "alice", "project": "facultad", "brain": private, "text": "platform"},
        )
        assert hidden.isError and "404" in text_of(hidden), text_of(hidden)

    job_id = await with_session(os.environ["DRAFT"], as_owner)
    await with_session(os.environ["STRANGER"], as_stranger)
    print(job_id, flush=True)


if __name__ == "__main__":
    asyncio.run(run())
