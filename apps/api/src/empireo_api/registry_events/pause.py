"""Pushes stop while the registry collects garbage: it deletes what no manifest names, and a push in progress is exactly
that. The proxy asks for every request (registry_token/router.py), so no token issued before gets around it.

The pause is a lease in Redis. The collection renews it, and stops if it was lost (infra/registry/collect.sh).
"""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from redis.exceptions import RedisError

from empireo_api.locks import _EXTEND, _RELEASE, redis_client
from empireo_api.registry_events.router import require_hook_secret

router = APIRouter(tags=["hooks"])

KEY = "empireo:registry:paused"
LEASE_MS = 120_000
READS = frozenset({"GET", "HEAD", "OPTIONS"})


async def refuses(method: str) -> bool:
    """Whether a request to the registry waits. Without Redis nobody knows, so what writes is refused; a read never."""
    if method.upper() in READS:
        return False
    try:
        return bool(await (await redis_client()).exists(KEY))
    except RedisError:
        return True


@router.post("/hooks/registry/pause", status_code=204, dependencies=[Depends(require_hook_secret)])
async def pause(
    request: Request, holder: Annotated[str, Query(min_length=8, max_length=64)], do: Literal["start", "renew", "end"]
) -> None:
    client = await redis_client()
    if do == "start":
        held = await client.set(KEY, holder, nx=True, px=LEASE_MS)
    elif do == "renew":
        held = await client.eval(_EXTEND, 1, KEY, holder, str(LEASE_MS))  # type: ignore[misc]
    else:
        await client.eval(_RELEASE, 1, KEY, holder)  # type: ignore[misc]
        return
    if not held:
        raise HTTPException(409, {"code": "pause_not_held", "message": "another collection holds it, or it ran out"})
