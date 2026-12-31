"""Redis locks so two workers never run the same install or the same repository index."""

from __future__ import annotations

import asyncio
import secrets
import time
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
redis.call("zremrangebyscore", KEYS[1], "-inf", ARGV[2])
redis.call("zadd", KEYS[1], ARGV[3], ARGV[1])
redis.call("expire", KEYS[1], ARGV[4])
return 1
"""

_RELEASE_LEASE = """
redis.call("zrem", KEYS[1], ARGV[1])
redis.call("zremrangebyscore", KEYS[1], "-inf", ARGV[2])
if redis.call("zcard", KEYS[1]) == 0 then
  redis.call("del", KEYS[1])
end
return 1
"""

_BEAT_LEASE = """
redis.call("zremrangebyscore", KEYS[1], "-inf", ARGV[2])
if redis.call("zscore", KEYS[1], ARGV[1]) then
  redis.call("zadd", KEYS[1], ARGV[3], ARGV[1])
  redis.call("expire", KEYS[1], ARGV[4])
  return 1
end
return 0
"""

_LEASED = """
redis.call("zremrangebyscore", KEYS[1], "-inf", ARGV[1])
return redis.call("zcard", KEYS[1])
"""

_TOKEN_HELD = """
redis.call("zremrangebyscore", KEYS[1], "-inf", ARGV[2])
local score = redis.call("zscore", KEYS[1], ARGV[1])
if not score then
  return 0
end
if tonumber(score) <= tonumber(ARGV[2]) then
  return 0
end
return 1
"""

# Crash safety: a live reader refreshes this; a dead process stops refreshing and the lease expires.
LEASE_TTL_SECONDS = 30
_LEASE_KEY_TTL_SECONDS = LEASE_TTL_SECONDS + 5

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


def _lease_window() -> tuple[str, str, str]:
    now = time.time()
    return str(now), str(now + LEASE_TTL_SECONDS), str(_LEASE_KEY_TTL_SECONDS)


async def acquire_lease(manifest_digest: str, token: str) -> bool:
    """Hold a lease named by `token`. False when Redis cannot be reached."""
    try:
        client = await redis_client()
        now, expiry, key_ttl = _lease_window()
        await cast(
            Awaitable[int],
            client.eval(_ACQUIRE_LEASE, 1, lease_key(manifest_digest), token, now, expiry, key_ttl),
        )
        return True
    except Exception:
        return False


async def release_lease(manifest_digest: str, token: str) -> None:
    """Drop only this holder's token. Another reader's lease stays."""
    try:
        client = await redis_client()
        now, _, _ = _lease_window()
        await cast(Awaitable[int], client.eval(_RELEASE_LEASE, 1, lease_key(manifest_digest), token, now))
    except Exception:
        return


async def beat_lease(manifest_digest: str, token: str) -> bool | None:
    """Renew this holder. True when renewed, False when the token is gone, None on a Redis error."""
    try:
        client = await redis_client()
        now, expiry, key_ttl = _lease_window()
        return bool(
            await cast(
                Awaitable[int],
                client.eval(_BEAT_LEASE, 1, lease_key(manifest_digest), token, now, expiry, key_ttl),
            )
        )
    except Exception:
        return None


async def lease_held(manifest_digest: str) -> bool:
    """True when at least one unexpired holder remains. False when Redis cannot be reached."""
    try:
        client = await redis_client()
        now, _, _ = _lease_window()
        return int(await cast(Awaitable[int], client.eval(_LEASED, 1, lease_key(manifest_digest), now))) > 0
    except Exception:
        return False


async def lease_token_held(manifest_digest: str, token: str) -> bool:
    """True when this holder's own token is still present and unexpired."""
    try:
        client = await redis_client()
        now, _, _ = _lease_window()
        return bool(
            await cast(
                Awaitable[int],
                client.eval(_TOKEN_HELD, 1, lease_key(manifest_digest), token, now),
            )
        )
    except Exception:
        return False


async def _hold_install_lock(manifest_digest: str) -> JobLock | None:
    """Take the per-digest install lock. Wait until it is free; do not give up after a short timeout.

    None means Redis could not be reached, so the caller cannot coordinate with eviction.
    """
    lock = JobLock("install", manifest_digest)
    while True:
        try:
            if await lock.acquire():
                return lock
        except Exception:
            return None
        await asyncio.sleep(0.05)


class ReaderLease:
    """An owner-token install lease with a heartbeat. `stop` is idempotent."""

    def __init__(self, manifest_digest: str) -> None:
        self.manifest_digest = manifest_digest
        self.token = secrets.token_hex(16)
        self._stop = asyncio.Event()
        self._beat: asyncio.Task[None] | None = None
        self._held = False

    async def start(self) -> None:
        if self._held:
            return
        acquired = False
        lock: JobLock | None = None
        pending: asyncio.Task[bool] | None = None
        try:
            # Register the lease and start renewing it before waiting on the install lock.
            pending = asyncio.create_task(acquire_lease(self.manifest_digest, self.token))
            acquired = await asyncio.shield(pending)
            if acquired:
                self._held = True
                self._beat = asyncio.create_task(self._heartbeat())
            lock = await _hold_install_lock(self.manifest_digest)
            if acquired and not await lease_token_held(self.manifest_digest, self.token):
                acquired = await acquire_lease(self.manifest_digest, self.token)
                if not acquired:
                    await self._abandon_start(False)
            if not acquired:
                return
        except asyncio.CancelledError:
            if pending is not None and not pending.done():
                with suppress(Exception):
                    acquired = await pending
            elif pending is not None and pending.done() and not pending.cancelled():
                with suppress(Exception):
                    acquired = bool(pending.result())
            self._held = False
            raise
        finally:
            await self._release_start_lock(lock)
            task = asyncio.current_task()
            if task is not None and task.cancelling():
                await self._abandon_start(acquired)
                raise asyncio.CancelledError

    async def _release_start_lock(self, lock: JobLock | None) -> None:
        """Release the install lock even if start() is cancelled more than once."""
        if lock is None:
            return
        release = asyncio.create_task(lock.release())
        while not release.done():
            try:
                await asyncio.shield(release)
            except asyncio.CancelledError:
                continue
        await release

    async def _abandon_start(self, acquired: bool) -> None:
        self._held = False
        if self._beat is not None:
            self._beat.cancel()
            with suppress(asyncio.CancelledError):
                await self._beat
            self._beat = None
        if acquired:
            release = asyncio.create_task(release_lease(self.manifest_digest, self.token))
            while not release.done():
                try:
                    await asyncio.shield(release)
                except asyncio.CancelledError:
                    continue
            await release

    async def _heartbeat(self) -> None:
        base = max(LEASE_TTL_SECONDS / 3, 1)
        interval = base
        while not self._stop.is_set():
            try:
                await asyncio.wait_for(self._stop.wait(), interval)
                return
            except TimeoutError:
                renewed = await beat_lease(self.manifest_digest, self.token)
                if renewed is False:
                    return
                interval = 0.2 if renewed is None else base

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
        await asyncio.shield(release_lease(self.manifest_digest, self.token))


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
            if await lease_held(digest):
                found.add(digest)
        return found
    except Exception:
        return set()


def reset_client() -> None:
    """Tests swap the Redis URL and need a fresh client."""
    global _client
    _client = None
