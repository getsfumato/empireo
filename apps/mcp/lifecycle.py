"""Loopback acceptance client for the disposable test issuer only."""

import asyncio
import json
import os
import sys
from urllib.parse import parse_qs, urlsplit

import httpx
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata

RESOURCE = os.environ["MCP_RESOURCE"]
CALLBACK = "http://127.0.0.1:19873/callback"
TOOLS = {
    "list_projects",
    "list_brains",
    "get_brain",
    "get_state",
    "get_block",
    "get_relations",
    "resolve",
    "list_blocks",
    "get_history",
    "get_content",
    "search",
    "explain",
}


class Storage:
    tokens = None

    async def get_tokens(self):
        return self.tokens

    async def set_tokens(self, tokens):
        self.tokens = tokens

    async def get_client_info(self):
        return OAuthClientInformationFull(
            client_id="fixture", redirect_uris=[CALLBACK], token_endpoint_auth_method="none"
        )

    async def set_client_info(self, info):
        raise AssertionError("Expected a pre-registered client")


async def run():
    assert RESOURCE.startswith("http://127.0.0.1:")
    async with httpx.AsyncClient(trust_env=False) as browser:
        challenge = await browser.post(RESOURCE, json={})
        assert challenge.status_code == 401 and "resource_metadata" in challenge.headers["www-authenticate"]

        async def redirect(url):
            nonlocal params
            assert url.startswith(os.environ["MCP_CLERK_ISSUER"] + "/authorize?")
            response = await browser.get(url)
            assert response.status_code == 302
            params = parse_qs(urlsplit(response.headers["location"]).query)

        async def callback():
            return params["code"][0], params["state"][0]

        params = {}
        auth = OAuthClientProvider(
            RESOURCE,
            OAuthClientMetadata(redirect_uris=[CALLBACK], scope="profile", token_endpoint_auth_method="none"),
            Storage(),
            redirect,
            callback,
        )
        async with (
            httpx.AsyncClient(auth=auth, trust_env=False) as http,
            streamable_http_client(RESOURCE, http_client=http) as (read, write, _),
            ClientSession(read, write) as session,
        ):
            assert (await session.initialize()).protocolVersion == "2025-11-25"
            tools = (await session.list_tools()).tools
            assert {t.name for t in tools} == TOOLS and all(t.annotations.readOnlyHint for t in tools)
            hosted = sys.argv[3] == "hosted"
            owner = {"owner": "alice", "project": "project" if hosted else "facultad"}
            brain = {**owner, "brain": "book" if hosted else "simulacion", "tag": "latest"}
            block = {**brain, "block_id": sys.argv[1]}
            calls = {
                "list_projects": {},
                "list_brains": owner,
                "get_brain": brain,
                "get_state": brain,
                "get_block": block,
                "get_relations": block,
                "resolve": block,
                "list_blocks": {**brain, "memory_type": "canonical" if hosted else "semantic"},
                "get_history": brain,
                "get_content": {**brain, "digest": sys.argv[2], "size": 4},
                "search": {**brain, "text": "platform"},
                "explain": {**brain, "text": "platform"},
            }
            for name, args in calls.items():
                result = await session.call_tool(name, args)
                if not hosted and name in ("search", "explain"):
                    assert result.isError and "503" in result.content[0].text
                else:
                    assert not result.isError, (name, result.content)
                    assert "credential_id" not in str(result.content)
                    if name == "search":
                        assert "block_id" in str(result.content)
                    if name == "explain":
                        assert "operators" in str(result.content)
                    if name == "resolve" and not hosted:
                        assert "original-repo" in str(result.content) and "original-error" in str(result.content)
                    if name == "list_projects":
                        assert owner["project"] in str(result.content)
                    if name == "list_brains":
                        assert brain["brain"] in str(result.content)
            for op in ("get_state", "get_brain"):
                for tag in ("missing", "null"):
                    missing = await session.call_tool(op, {**brain, "tag": tag})
                    assert missing.isError and "404" in missing.content[0].text
                assert not (await session.call_tool(op, {k: v for k, v in brain.items() if k != "tag"})).isError
            assert (await session.call_tool("get_block", {**block, "brain": "../bad"})).isError
            assert (await session.call_tool("ingest", {})).isError
            print("REVOKE", flush=True)
            await asyncio.to_thread(sys.stdin.readline)
            denied = await session.call_tool("get_brain", brain)
            assert denied.isError and "404" in denied.content[0].text
            print(json.dumps(sorted(TOOLS)), flush=True)


if __name__ == "__main__":
    asyncio.run(run())
