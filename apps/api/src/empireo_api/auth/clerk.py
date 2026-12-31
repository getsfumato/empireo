"""Clerk session tokens, verified locally.

The web app signs users in with Clerk; what reaches this API is Clerk's session JWT, in the `__session` cookie
(same origin, through the Next rewrite) or an `Authorization: Bearer` header (server components). It is an RS256
token issued by the instance's Frontend API; the keys are published at <issuer>/.well-known/jwks.json. Nothing
here calls Clerk per request: the JWKS is cached and refetched on an unknown `kid` at most once per 30 seconds.
A failed refresh keeps serving the cached keys.
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import jwt

from empireo_api.settings import settings

log = logging.getLogger("empireo.auth")

# Unknown kids and stale-cache retries share this floor so a burst cannot stampede Clerk.
JWKS_REFRESH_MIN_INTERVAL = 30.0


class AuthError(Exception):
    """A request that carries no acceptable session. Mapped to 401 by the API layer."""

    def __init__(self, message: str, code: str = "unauthenticated") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class Claims:
    sub: str
    sid: str | None
    azp: str | None
    exp: int
    raw: dict[str, Any] = field(repr=False)


@dataclass
class ClerkProfile:
    """What the API keeps about a Clerk user. Built from a Backend API user object or a webhook payload."""

    clerk_user_id: str
    username: str | None
    email: str | None
    display_name: str | None
    avatar_url: str | None
    github_login: str | None

    @classmethod
    def from_clerk_user(cls, data: dict[str, Any]) -> ClerkProfile:
        emails = {e.get("id"): e.get("email_address") for e in data.get("email_addresses") or []}
        email = emails.get(data.get("primary_email_address_id")) or next(iter(emails.values()), None)
        names = " ".join(part for part in (data.get("first_name"), data.get("last_name")) if part)
        github = None
        for account in data.get("external_accounts") or []:
            provider = account.get("provider") or ""
            if provider in ("oauth_github", "github"):
                github = account.get("username") or None
        return cls(
            clerk_user_id=data["id"],
            username=(data.get("username") or None),
            email=email,
            display_name=names or data.get("username") or None,
            # Clerk always sends an image; without one of the person's own it is a drawing Clerk made up
            avatar_url=(data.get("image_url") or None) if data.get("has_image", True) else None,
            github_login=github,
        )


class ClerkVerifier:
    def __init__(
        self,
        issuer: str,
        jwks_url: str,
        authorized_parties: list[str],
        leeway: int = 10,
        jwks_ttl: int = 3600,
        jwks_refresh_min_interval: float = JWKS_REFRESH_MIN_INTERVAL,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.issuer = issuer.rstrip("/")
        self.jwks_url = jwks_url
        self.authorized_parties = set(authorized_parties)
        self.leeway = leeway
        self.jwks_ttl = jwks_ttl
        self.jwks_refresh_min_interval = jwks_refresh_min_interval
        self._injected_client = client
        self._client = client
        self._owns_client = client is None
        self._keys: dict[str, Any] = {}
        self._fetched_at = 0.0
        self._attempted_at = 0.0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._refresh_lock: asyncio.Lock | None = None

    def _bind_loop(self) -> asyncio.Lock:
        """Keep the refresh lock and owned HTTP client on the running loop.

        Each worker process has its own verifier. A later loop in the same process gets a fresh lock, because an
        `asyncio.Lock` cannot be awaited from two loops.
        """
        loop = asyncio.get_running_loop()
        if self._loop is not loop or self._refresh_lock is None:
            self._loop = loop
            self._refresh_lock = asyncio.Lock()
            if self._owns_client:
                self._client = None
        return self._refresh_lock

    def _http(self) -> httpx.AsyncClient:
        if self._injected_client is not None:
            return self._injected_client
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=10)
        return self._client

    async def aclose(self) -> None:
        client = self._client if self._owns_client else None
        if self._owns_client:
            self._client = None
        if client is not None and not client.is_closed:
            await client.aclose()

    async def fetch_jwks(self) -> dict[str, Any]:
        self._bind_loop()
        response = await self._http().get(self.jwks_url)
        response.raise_for_status()
        return response.json()

    def load_jwks(self, document: dict[str, Any]) -> None:
        self._keys = {k["kid"]: jwt.PyJWK(k).key for k in document.get("keys", []) if k.get("kid")}
        now = time.monotonic()
        self._fetched_at = now
        self._attempted_at = now

    def _cache_fresh(self) -> bool:
        return bool(self._keys) and not (time.monotonic() - self._fetched_at > self.jwks_ttl)

    def _may_refresh(self) -> bool:
        if not self._keys:
            return True
        return time.monotonic() - self._attempted_at >= self.jwks_refresh_min_interval

    async def _refresh_jwks(self) -> None:
        self._attempted_at = time.monotonic()
        try:
            document = await self.fetch_jwks()
        except Exception:
            if self._keys:
                log.warning("Clerk JWKS refresh failed; serving cached keys")
                return
            raise
        self.load_jwks(document)

    async def key_for(self, kid: str) -> Any:
        if kid in self._keys and self._cache_fresh():
            return self._keys[kid]
        lock = self._bind_loop()
        async with lock:
            if kid in self._keys and self._cache_fresh():
                return self._keys[kid]
            if ((not self._keys) or kid not in self._keys or not self._cache_fresh()) and self._may_refresh():
                await self._refresh_jwks()
        try:
            return self._keys[kid]
        except KeyError:
            raise AuthError("unknown signing key", "unknown_key") from None

    async def verify(
        self,
        token: str,
        *,
        cli_client: str | None = None,
        audience: str | None = None,
        allow_missing_audience: bool = False,
    ) -> Claims:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise AuthError(f"malformed token: {exc}", "malformed") from exc
        if (header.get("typ") == "at+jwt") != (cli_client is not None):
            raise AuthError("wrong token type", "invalid")
        kid = header.get("kid")
        if not kid:
            raise AuthError("token names no key", "malformed")
        key = await self.key_for(kid)
        try:
            payload = jwt.decode(
                token,
                key,
                algorithms=["RS256"],
                issuer=self.issuer,
                leeway=self.leeway,
                audience=audience,
                options={"require": ["exp", "iat", "sub"], "verify_aud": cli_client is not None},
            )
        except jwt.MissingRequiredClaimError as exc:
            # Public Clerk device clients may omit aud. Retry only that specific
            # failure, retaining signature, issuer, lifetime and client checks.
            if not (cli_client and allow_missing_audience and exc.claim == "aud"):
                raise AuthError("missing required claim", "invalid") from exc
            try:
                payload = jwt.decode(
                    token,
                    key,
                    algorithms=["RS256"],
                    issuer=self.issuer,
                    leeway=self.leeway,
                    options={"require": ["exp", "iat", "sub"]},
                )
            except jwt.PyJWTError as retry_error:
                raise AuthError("invalid token", "invalid") from retry_error
            if "aud" in payload:
                raise AuthError("invalid audience", "invalid") from exc
        except jwt.ExpiredSignatureError as exc:
            raise AuthError("session expired", "expired") from exc
        except jwt.PyJWTError as exc:
            raise AuthError(f"invalid token: {exc}", "invalid") from exc
        azp = payload.get("azp")
        if cli_client is not None:
            scope = payload.get("scope")
            if payload.get("client_id") != cli_client or not isinstance(scope, str) or "profile" not in scope.split():
                raise AuthError("wrong CLI client or scope", "invalid")
        elif azp and azp not in self.authorized_parties:
            raise AuthError(f"unauthorized party {azp}", "azp")
        if payload.get("sts") == "pending":
            raise AuthError("session pending", "pending")
        return Claims(sub=payload["sub"], sid=payload.get("sid"), azp=azp, exp=int(payload["exp"]), raw=payload)


class ClerkUsers:
    """The one Backend API call this phase needs: a user's profile, fetched when a session names a user we have
    not seen (the webhook normally arrives first)."""

    def __init__(
        self, secret_key: str, api_url: str = "https://api.clerk.com", client: httpx.AsyncClient | None = None
    ) -> None:
        self.secret_key = secret_key
        self.api_url = api_url.rstrip("/")
        self._client = client

    async def get(self, clerk_user_id: str) -> ClerkProfile | None:
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.get(
                f"{self.api_url}/v1/users/{clerk_user_id}", headers={"Authorization": f"Bearer {self.secret_key}"}
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
            return ClerkProfile.from_clerk_user(response.json())
        finally:
            if client is not self._client:
                await client.aclose()

    async def delete(self, clerk_user_id: str) -> None:
        """Delete the person's identity. One already gone counts as deleted: a retry then ends well."""
        client = self._client or httpx.AsyncClient(timeout=10)
        try:
            response = await client.delete(
                f"{self.api_url}/v1/users/{clerk_user_id}", headers={"Authorization": f"Bearer {self.secret_key}"}
            )
            if response.status_code != 404:
                response.raise_for_status()
        finally:
            if client is not self._client:
                await client.aclose()


def verifier_from_settings() -> ClerkVerifier | None:
    issuer, jwks = settings.clerk_issuer_resolved, settings.clerk_jwks_url_resolved
    if not issuer or not jwks:
        return None
    return ClerkVerifier(issuer, jwks, settings.clerk_authorized_parties, leeway=settings.clerk_leeway_seconds)


def users_from_settings() -> ClerkUsers | None:
    if not settings.clerk_secret_key:
        return None
    return ClerkUsers(settings.clerk_secret_key, settings.clerk_api_url)
