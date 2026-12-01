"""Redis locks so two workers never run the same install or the same repository index."""

from __future__ import annotations

import secrets

from redis.asyncio import Redis

from empireo_api.settings import settings

_RELEASE = """
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("del", KEYS[1])
else
  return 0
end
"""

_client: Redis | None = None


def lock_key(kind: str, ident: str) -> str:
    return f"empireo:lock:{kind}:{ident}"


def open_key(manifest_digest: str) -> str:
    return f"empireo:open:{manifest_digest}"


async def redis_client() -> Redis:
    global _client
    if _client is None:
        _client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


class JobLock:
    """A lock named by kind and id. `ttl_ms` is how long it lives without a refresh."""

    def __init__(self, kind: str, ident: str, ttl_ms: int | None = None) -> None:
        self.key = lock_key(kind, ident)
        self.token = secrets.token_hex(16)
        self.ttl_ms = settings.job_lock_ttl_ms if ttl_ms is None else ttl_ms

    async def acquire(self) -> bool:
        client = await redis_client()
        return bool(await client.set(self.key, self.token, nx=True, px=self.ttl_ms))

    async def owned(self) -> bool:
        client = await redis_client()
        return await client.get(self.key) == self.token

    async def release(self) -> None:
        client = await redis_client()
        await client.eval(_RELEASE, 1, self.key, self.token)


async def lock_held(kind: str, ident: str) -> bool:
    try:
        client = await redis_client()
        return await client.exists(lock_key(kind, ident)) == 1
    except Exception:
        return False


async def note_open(manifest_digest: str) -> None:
    """Tell the worker this process is reading the install. Best effort: reads still work without Redis."""
    try:
        client = await redis_client()
        await client.set(open_key(manifest_digest), "1", ex=120)
    except Exception:
        return


async def open_digests() -> set[str]:
    try:
        client = await redis_client()
        found: set[str] = set()
        async for key in client.scan_iter(match="empireo:open:*"):
            found.add(str(key).rsplit(":", 1)[-1])
        return found
    except Exception:
        return set()


def reset_client() -> None:
    """Tests swap the Redis URL and need a fresh client."""
    global _client
    _client = None
