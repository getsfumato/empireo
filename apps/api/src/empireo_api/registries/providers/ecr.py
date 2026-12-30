"""AWS ECR adapter: IAM access key → GetAuthorizationToken → 12-hour Basic registry credential.

Private registry hosts follow `<account>.dkr.ecr.<region>.amazonaws.com` (China `.amazonaws.com.cn`,
FIPS `dkr.ecr-fips`, dual-stack `dkr-ecr.<region>.on.aws`). Unauthenticated calls challenge with Basic,
not a Bearer realm. GetAuthorizationToken returns a base64 `AWS:<password>` blob valid for 12 hours.
The IAM secret never leaves this process; only the temporary Basic credential is used on the registry.
STS AssumeRole is out of scope for v1. Repositories must already exist; immutable tags reject overwrite.
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urljoin

from empireo_api.registries import http
from empireo_api.registries.hosts import EcrHost, parse_ecr_host
from empireo_api.registries.http import RegistryHttpError
from empireo_api.registries.providers.base import (
    CapabilityReport,
    DecryptedCredential,
    DelegatedAuth,
    HeadResult,
    NormalizedRef,
    WebhookPushEvent,
)
from empireo_api.registries.providers.oci import (
    _MANIFEST_ACCEPT,
    ProviderError,
    _auth_header,
    _repo_name,
    retry_after_from,
)
from empireo_api.registries.realms import same_registry_endpoint
from empireo_api.registries.ssrf import SsrfRejected, assert_safe_host, assert_safe_url
from empireo_api.settings import settings

log = logging.getLogger("empireo.registries")

REFRESH_BEFORE = timedelta(minutes=30)
MISSING_EXPIRY_TTL = timedelta(hours=1)


@dataclass
class _CachedToken:
    auth: DelegatedAuth
    expires_at: datetime


_CACHE: dict[str, _CachedToken] = {}
_LOCKS: dict[str, asyncio.Lock] = {}


def classify_ecr_error(status: int, body: bytes | str | None = None) -> str | None:
    """Map ECR registry failures to stable Empireo error codes."""
    text = body.decode("utf-8", "replace") if isinstance(body, (bytes, bytearray)) else (body or "")
    lowered = text.lower()
    if status == 404 or "name_unknown" in lowered or "does not exist in the registry" in lowered:
        return "EXTERNAL_REPO_NOT_FOUND"
    if (
        "imagetagalreadyexistsexception" in lowered
        or "tag is immutable" in lowered
        or ("immutable" in lowered and "tag" in lowered)
    ):
        return "EXTERNAL_TAG_IMMUTABLE"
    return None


def reset_token_cache() -> None:
    _CACHE.clear()
    _LOCKS.clear()


def invalidate_credential_cache(credential_id: str) -> None:
    """Drop cached ECR tokens for one stored credential after rotation or delete."""
    prefix = f"{credential_id}:"
    for key in [item for item in _CACHE if item.startswith(prefix)]:
        _CACHE.pop(key, None)
    for key in [item for item in _LOCKS if item.startswith(prefix)]:
        _LOCKS.pop(key, None)


def _cache_secret() -> bytes:
    material = (settings.credential_keys[0] if settings.credential_keys else None) or settings.credential_key
    return (material or "empireo-ecr-cache").encode("utf-8")


def _secret_digest(secret: str) -> str:
    return hmac.new(_cache_secret(), secret.encode("utf-8"), hashlib.sha256).hexdigest()


def _cache_key(parsed: EcrHost, cred: DecryptedCredential) -> str:
    return ":".join(
        [
            cred.credential_id or "",
            cred.owner_id or "",
            cred.username,
            parsed.region,
            parsed.account,
            _secret_digest(cred.secret),
        ]
    )


class EcrProvider:
    id = "ecr"
    supports_custom_host = True
    supports_if_match_tag = False

    def normalize_ref(self, repository: str) -> NormalizedRef:
        raw = repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/")
        host, _, name = raw.partition("/")
        parsed = parse_ecr_host(host)
        if parsed is None or not name:
            raise ProviderError(
                "bad_repository", "an ECR repository is <account>.dkr.ecr.<region>.amazonaws.com/<name>"
            )
        return NormalizedRef(host=parsed.host, repository=f"{parsed.host}/{name}", name=name, connect_host=parsed.host)

    def validate_config(self, host: str, config: dict[str, Any]) -> None:
        parsed = parse_ecr_host(host)
        if parsed is None:
            raise ProviderError("bad_config", "that host is not an Amazon ECR registry")
        extra = set(config) - {"sample_repository", "region"}
        if extra:
            raise ProviderError("bad_config", "ECR config accepts only region and sample_repository")
        region = config.get("region")
        if region is not None and region != parsed.region:
            raise ProviderError("bad_config", "config.region must match the ECR registry host")
        if config:
            sample = config.get("sample_repository")
            if sample is not None and (not isinstance(sample, str) or not sample.strip()):
                raise ProviderError("bad_config", "sample_repository must be a repository name")

    async def authenticate(
        self, ref: NormalizedRef, cred: DecryptedCredential | None, actions: tuple[str, ...]
    ) -> DelegatedAuth:
        del actions
        if cred is None:
            raise ProviderError("auth_failed", "Amazon ECR requires credentials")
        parsed = parse_ecr_host(ref.connect_host)
        if parsed is None:
            raise ProviderError("bad_config", "that host is not an Amazon ECR registry")
        await assert_safe_host(parsed.host)
        return await self._authorization(parsed, cred)

    async def check_capabilities(
        self, host: str, cred: DecryptedCredential, sample_repo: str | None = None
    ) -> CapabilityReport:
        parsed = parse_ecr_host(host)
        if parsed is None:
            return CapabilityReport(False, False, False, None, "bad_config", "unreachable")
        try:
            await assert_safe_host(parsed.host)
            auth = await self._authorization(parsed, cred)
            ping = await self._request("GET", f"https://{parsed.host}/v2/", headers=_auth_header(auth))
        except ProviderError as exc:
            status = "auth_failed" if exc.code in {"auth_failed", "bad_config"} else "unreachable"
            return CapabilityReport(exc.code != "unreachable", False, False, "basic", exc.code, status)
        except SsrfRejected as exc:
            return CapabilityReport(False, False, False, None, exc.code, "unreachable")
        except RegistryHttpError as exc:
            return CapabilityReport(False, False, False, None, exc.code, "unreachable")

        if ping.status_code in {401, 403}:
            return CapabilityReport(True, False, False, "basic", "auth_failed", "auth_failed")
        if ping.status_code != 200:
            mapped = classify_ecr_error(ping.status_code, ping.content)
            return CapabilityReport(True, False, False, "basic", mapped or "unreachable", "unreachable")

        can_pull = False
        can_push = False
        error: str | None = None
        if sample_repo:
            name = _repo_name(sample_repo, parsed.host)
            try:
                can_pull = await self._probe_pull(parsed.host, name, auth)
                can_push = await self._probe_push(parsed.host, name, auth)
            except ProviderError as exc:
                error = exc.code
            except (SsrfRejected, RegistryHttpError) as exc:
                error = getattr(exc, "code", "unreachable")
        if error is not None:
            status = "auth_failed" if error == "auth_failed" else "unreachable"
            if error == "EXTERNAL_REPO_NOT_FOUND":
                status = "active" if can_pull else "unreachable"
            return CapabilityReport(True, can_pull, can_push, "basic", error, status)
        status = "active" if sample_repo else "unverified"
        return CapabilityReport(True, can_pull, can_push, "basic", None, status)

    async def head_manifest(
        self, ref: NormalizedRef, tag: str, auth: DelegatedAuth, etag: str | None = None
    ) -> HeadResult:
        await assert_safe_host(ref.connect_host)
        headers = {"Accept": _MANIFEST_ACCEPT, **_auth_header(auth)}
        if etag:
            headers["If-None-Match"] = etag if etag.startswith('"') or etag.startswith("W/") else f'"{etag}"'
        response = await self._request(
            "HEAD", f"https://{ref.connect_host}/v2/{ref.name}/manifests/{tag}", headers=headers
        )
        if response.status_code == 404:
            raise ProviderError("EXTERNAL_REPO_NOT_FOUND", "that ECR repository does not exist")
        digest = response.headers.get("docker-content-digest")
        return HeadResult(
            digest=digest,
            etag=response.headers.get("etag"),
            status=response.status_code,
            retry_after=retry_after_from(response),
        )

    def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> list[WebhookPushEvent]:
        raise NotImplementedError("Amazon ECR does not share Harbor's webhook signature scheme")

    async def registry_client_auth(self, ref: NormalizedRef, cred: DecryptedCredential) -> tuple[str, str]:
        auth = await self.authenticate(ref, cred, ("pull",))
        decoded = base64.b64decode(auth.value.encode("ascii")).decode("utf-8")
        user, _, password = decoded.partition(":")
        if user != "AWS" or not password:
            raise ProviderError("auth_failed", "Amazon ECR returned an unusable registry credential")
        return user, password

    def classify_write(self, status: int, body: bytes | str | None = None) -> str | None:
        """Map a manifest PUT / PutImage failure. HEAD never carries ImageTagAlreadyExistsException."""
        return classify_ecr_error(status, body)

    async def _authorization(self, parsed: EcrHost, cred: DecryptedCredential) -> DelegatedAuth:
        key = _cache_key(parsed, cred)
        lock = _LOCKS.setdefault(key, asyncio.Lock())
        async with lock:
            cached = _CACHE.get(key)
            now = datetime.now(UTC)
            if cached and cached.expires_at - REFRESH_BEFORE > now:
                return cached.auth
            token, expires_at = await self._get_authorization_token(parsed, cred)
            auth = DelegatedAuth(scheme="Basic", value=token, expires_at=expires_at)
            _CACHE[key] = _CachedToken(auth=auth, expires_at=expires_at)
            return auth

    async def _get_authorization_token(self, parsed: EcrHost, cred: DecryptedCredential) -> tuple[str, datetime]:
        try:
            payload = await asyncio.to_thread(self._call_get_authorization_token, parsed, cred)
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001 - never leak IAM material from botocore
            log.info("ECR GetAuthorizationToken failed: %s", type(exc).__name__)
            raise ProviderError("auth_failed", "Amazon ECR refused the IAM credential") from exc
        data = (payload.get("authorizationData") or [None])[0]
        if not isinstance(data, dict):
            raise ProviderError("auth_failed", "Amazon ECR returned no authorization token")
        token = data.get("authorizationToken")
        if not isinstance(token, str) or not token:
            raise ProviderError("auth_failed", "Amazon ECR returned no authorization token")
        try:
            decoded = base64.b64decode(token.encode("ascii")).decode("utf-8")
        except (ValueError, UnicodeDecodeError) as exc:
            raise ProviderError("auth_failed", "Amazon ECR returned an unreadable authorization token") from exc
        if not decoded.startswith("AWS:"):
            raise ProviderError("auth_failed", "Amazon ECR authorization token is not an AWS Basic credential")
        expires_at = _expiry(data.get("expiresAt"))
        return token, expires_at

    def _call_get_authorization_token(self, parsed: EcrHost, cred: DecryptedCredential) -> dict[str, Any]:
        import boto3  # type: ignore[import-untyped]
        from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]

        client = boto3.client(
            "ecr",
            region_name=parsed.region,
            aws_access_key_id=cred.username,
            aws_secret_access_key=cred.secret,
        )
        try:
            return client.get_authorization_token()
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code") or "")
            log.info("ECR GetAuthorizationToken refused: %s", code or type(exc).__name__)
            raise ProviderError("auth_failed", "Amazon ECR refused the IAM credential") from exc
        except BotoCoreError as exc:
            log.info("ECR GetAuthorizationToken failed: %s", type(exc).__name__)
            raise ProviderError("unreachable", "Amazon ECR could not be reached") from exc

    async def _probe_pull(self, host: str, name: str, auth: DelegatedAuth) -> bool:
        response = await self._request("GET", f"https://{host}/v2/{name}/tags/list?n=1", headers=_auth_header(auth))
        mapped = classify_ecr_error(response.status_code, response.content)
        if mapped == "EXTERNAL_REPO_NOT_FOUND":
            raise ProviderError(mapped, "that ECR repository does not exist")
        if response.status_code in {200}:
            return True
        if response.status_code in {401, 403}:
            return False
        return False

    async def _probe_push(self, host: str, name: str, auth: DelegatedAuth) -> bool:
        started = await self._request("POST", f"https://{host}/v2/{name}/blobs/uploads/", headers=_auth_header(auth))
        mapped = classify_ecr_error(started.status_code, started.content)
        if mapped == "EXTERNAL_REPO_NOT_FOUND":
            raise ProviderError(mapped, "that ECR repository does not exist")
        if started.status_code in {401, 403}:
            return False
        if started.status_code != 202:
            return False
        location = started.headers.get("location")
        if not location:
            raise ProviderError("probe_cancel_failed", "the registry started an upload without a cancel URL")
        cancel = urljoin(f"https://{host}/v2/{name}/blobs/uploads/", location)
        if not same_registry_endpoint(host, cancel):
            raise ProviderError("probe_cancel_failed", "the upload cancel URL left the registry host")
        try:
            await assert_safe_url(cancel, allow_query=True)
            cancelled = await self._request("DELETE", cancel, headers=_auth_header(auth))
        except (SsrfRejected, RegistryHttpError, ProviderError) as exc:
            raise ProviderError("probe_cancel_failed", "the upload session could not be cancelled") from exc
        if cancelled.status_code not in {202, 204}:
            raise ProviderError("probe_cancel_failed", "the upload session could not be cancelled")
        return True

    async def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        try:
            response = await http.request(method, url, **kwargs)
        except SsrfRejected:
            raise
        except RegistryHttpError:
            raise
        except Exception as exc:  # noqa: BLE001 - never leak request details that could include a token
            log.info("registry request failed: %s", type(exc).__name__)
            raise RegistryHttpError("unreachable", "the registry could not be reached") from exc
        # Query and probe calls map 429 to rate_limited. HEAD stays a response so polling can honour Retry-After.
        if response.status_code == 429 and method.upper() != "HEAD":
            raise ProviderError(
                "rate_limited",
                "the registry rate limit was exceeded",
                retry_after=retry_after_from(response),
            )
        return response


def _expiry(value: Any) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=UTC)
    if isinstance(value, (int, float)):
        # AWS may return seconds or milliseconds.
        stamp = float(value)
        if stamp > 10_000_000_000:
            stamp = stamp / 1000.0
        return datetime.fromtimestamp(stamp, tz=UTC)
    return datetime.now(UTC) + MISSING_EXPIRY_TTL
