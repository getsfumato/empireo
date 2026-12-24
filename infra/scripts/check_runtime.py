"""Contract check with an isolated query server and disposable Distribution registry."""

import asyncio
import os
import ssl
import sys
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import httpx
from check_platform import check
from empireo_api.brains.reader import gateway
from empireo_api.registry_token.keys import SigningKey
from empireo_api.settings import settings
from fastapi import HTTPException


async def search(repository: str, digest: str):
    settings.runtime_token = os.environ["VITRUVIO_SERVER_AUTH_TOKEN"]
    settings.registry_host = "localhost:15987"
    settings.pinned_search_url = "https://localhost:18443/v1/search"
    resource = SimpleNamespace(provider="hosted", repository=repository)
    head = SimpleNamespace(tag="stable", manifest_digest=digest)
    key = SigningKey.generate()
    evidence = await gateway.ranked_search(resource, head, key, text="platform", limit=5)
    assert evidence["matches"], evidence
    head.manifest_digest = "sha256:" + "0" * 64
    try:
        await gateway.ranked_search(resource, head, key, text="platform", limit=5)
    except HTTPException as error:
        assert error.status_code == 409 and error.detail == {"code": "MANIFEST_CHANGED"}
    else:
        raise AssertionError("Server accepted a stale digest")


if __name__ == "__main__":
    with TemporaryDirectory() as directory:
        ref, manifest = check(Path(directory))
        # Trust only the ephemeral loopback certificate for this process.
        context = ssl.create_default_context(cafile=sys.argv[1])
        statuses = []

        async def record(response):
            statuses.append(response.status_code)

        client = partial(httpx.AsyncClient, verify=context, event_hooks={"response": [record]})
        with patch.object(httpx, "AsyncClient", client):
            asyncio.run(search(ref, manifest))
        assert statuses == [200, 409], statuses
