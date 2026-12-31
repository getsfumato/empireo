"""Redis locks so two workers never run the same install or the same repository index."""

from __future__ import annotations

import asyncio
import secrets
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager, suppress
from typing import cast

from redis.asyncio import Redis

from empireo_api.settings import settings

_RELEASE = """
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("del", KEYS[1])
else
  return 0
end
"""

_EXTEND = """
if redis.call("get", KEYS[1]) == ARGV[1] then
  return redis.call("pexpire", KEYS[1], ARGV[2])
else
  return 0
end
"""

_ACQUIRE_LEASE = """
local n = redis.call("incr", KEYS[1])
redis.call("expire", KEYS[1], ARGV[1])
return n
"""

_RELEASE_LEASE = """
if redis.call("exists", KEYS[1]) == 0 then
  return 0
end
local n = redis.call("decr", KEYS[1])
if n <= 0 then
  redis.call("del", KEYS[1])
  return 0
end
redis.call("expire", KEYS[1], ARGV[1])
return n
"""

_BEAT_LEASE = """
if redis.call("exists", KEYS[1]) == 1 then
  return redis.call("expire", KEYS[1], ARGV[1])
end
return 0
"""

# Crash safety: a live reader refreshes this; a dead process stops refreshing and the lease expires.
LEASE_TTL_SECONDS = 30

_client: Redis | None = None


def lock_key(kind: str, ident: str) -> str:
    return f"empireo:lock:{kind}:{ident}"


def lease_key(manifest_digest: str) -> str:
    return f"empireo:lease:{manifest_digest}"


async def redis_client() -> Redis:
    global _client
    if _client is None:
        _client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _client


class JobLock:
    """A lock named by kind and id. `ttl_ms` is how long it lives without a refresh."""

    def __init__(self, kind: str, ident: str, ttl_ms: int | None = None) -> None:
        self.kind = kind
        self.ident = ident
        self.key = lock_key(kind, ident)
        self.token = secrets.token_hex(16)
        self.ttl_ms = settings.job_lock_ttl_ms if ttl_ms is None else ttl_ms
        self.lost = False

    async def acquire(self) -> bool:
        client = await redis_client()
        return bool(await client.set(self.key, self.token, nx=True, px=self.ttl_ms))

    async def owned(self) -> bool:
        client = await redis_client()
        return await client.get(self.key) == self.token

    async def extend(self) -> bool:
        """Push the expiry out. False when this token no longer owns the key."""
        client = await redis_client()
        ok = bool(await cast(Awaitable[int], client.eval(_EXTEND, 1, self.key, self.token, str(self.ttl_ms))))
        if not ok:
            self.lost = True
        return ok

    async def release(self) -> None:
        client = await redis_client()
        await cast(Awaitable[int], client.eval(_RELEASE, 1, self.key, self.token))

    async def _heartbeat(self, stop: asyncio.Event) -> None:
        interval = max(self.ttl_ms / 3, 50) / 1000
        while not stop.is_set():
            try:
                await asyncio.wait_for(stop.wait(), interval)
                return
            except TimeoutError:
                if not await self.extend():
                    return

    @asynccontextmanager
    async def hold(self) -> AsyncIterator[bool]:
        """Own the lock until the block exits, refreshing it so a long job does not expire.

        Yields False when another worker already holds it. The caller must not touch the row then.
        """
        self.lost = False
        if not await self.acquire():
            yield False
            return
        stop = asyncio.Event()
        beat = asyncio.create_task(self._heartbeat(stop))
        try:
            yield True
        finally:
            stop.set()
            beat.cancel()
            with suppress(asyncio.CancelledError):
                await beat
            await self.release()


async def lock_held(kind: str, ident: str) -> bool:
    try:
        client = await redis_client()
        return await client.exists(lock_key(kind, ident)) == 1
    except Exception:
        return False


async def acquire_lease(manifest_digest: str) -> None:
    """Hold a refcounted lease so the worker will not evict this install. Best effort without Redis."""
    try:
        client = await redis_client()
        await cast(Awaitable[int], client.eval(_ACQUIRE_LEASE, 1, lease_key(manifest_digest), str(LEASE_TTL_SECONDS)))
    except Exception:
        return


async def release_lease(manifest_digest: str) -> None:
    try:
        client = await redis_client()
        await cast(Awaitable[int], client.eval(_RELEASE_LEASE, 1, lease_key(manifest_digest), str(LEASE_TTL_SECONDS)))
    except Exception:
        return


async def beat_lease(manifest_digest: str) -> None:
    try:
        client = await redis_client()
        await cast(Awaitable[int], client.eval(_BEAT_LEASE, 1, lease_key(manifest_digest), str(LEASE_TTL_SECONDS)))
    except Exception:
        return


class ReaderLease:
    """A refcounted install lease with a heartbeat. `stop` is idempotent."""

    def __init__(self, manifest_digest: str) -> None:
        self.manifest_digest = manifest_digest
        self._stop = asyncio.Event()
        self._beat: asyncio.Task[None] | None = None
        self._held = False

    async def start(self) -> None:
        if self._held:
            return
        await acquire_lease(self.manifest_digest)
        self._held = True
        self._beat = asyncio.create_task(self._heartbeat())

    async def _heartbeat(self) -> None:
        interval = max(LEASE_TTL_SECONDS / 3, 1)
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), interval)
                return
            except TimeoutError:
                await beat_lease(self.manifest_digest)

    async def stop(self) -> None:
        if not self._held:
            return
        self._held = False
        self._stop.set()
        if self._beat is not None:
            self._beat.cancel()
            with suppress(asyncio.CancelledError):
                await self._beat
            self._beat = None
        await release_lease(self.manifest_digest)


@asynccontextmanager
async def hold_lease(manifest_digest: str) -> AsyncIterator[None]:
    """Keep the worker from evicting this install until the block exits."""
    lease = ReaderLease(manifest_digest)
    await lease.start()
    try:
        yield
    finally:
        await lease.stop()


async def locked_idents(kind: str, *, strict: bool = False) -> set[str]:
    """Idents whose lock key currently exists. Empty when Redis cannot be reached, unless `strict`."""
    prefix = f"empireo:lock:{kind}:"
    try:
        client = await redis_client()
        found: set[str] = set()
        async for key in client.scan_iter(match=prefix + "*"):
            found.add(str(key)[len(prefix) :])
        return found
    except Exception:
        if strict:
            raise
        return set()


async def leased_digests() -> set[str]:
    """Manifest digests with a live reader lease. Empty when Redis cannot be reached."""
    prefix = "empireo:lease:"
    try:
        client = await redis_client()
        found: set[str] = set()
        async for key in client.scan_iter(match=prefix + "*"):
            digest = str(key)[len(prefix) :]
            raw = await client.get(key)
            if raw is not None and int(raw) > 0:
                found.add(digest)
        return found
    except Exception:
        return set()


def reset_client() -> None:
    """Tests swap the Redis URL and need a fresh client."""
    global _client
    _client = None
