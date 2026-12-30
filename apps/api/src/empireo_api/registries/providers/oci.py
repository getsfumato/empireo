"""Generic OCI Distribution v2 adapter: Bearer token-realm challenge, with Basic fallback."""

from __future__ import annotations

import base64
import json
import logging
import re
from collections.abc import Mapping
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from empireo_api.registries import http
from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.http import RegistryHttpError
from empireo_api.registries.providers.base import (
    CapabilityReport,
    DecryptedCredential,
    DelegatedAuth,
    HeadResult,
    NormalizedRef,
    WebhookPushEvent,
)
from empireo_api.registries.realms import realm_may_receive_credentials, same_registry_endpoint
from empireo_api.registries.ssrf import SsrfRejected, assert_safe_host, assert_safe_url, connect_host

log = logging.getLogger("empireo.registries")

_CHALLENGE_PARAM = re.compile(r'(\w+)=("(?:\\.|[^"\\])*"|[^,\s]+)')
_MANIFEST_ACCEPT = ", ".join(
    [
        "application/vnd.oci.image.manifest.v1+json",
        "application/vnd.oci.image.index.v1+json",
        "application/vnd.docker.distribution.manifest.v2+json",
        "application/vnd.docker.distribution.manifest.list.v2+json",
    ]
)


class ProviderError(Exception):
    def __init__(self, code: str, message: str, *, retry_after: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after = retry_after


def parse_challenge(header: str | None) -> tuple[str, dict[str, str]]:
    if not header:
        return "", {}
    scheme, _, rest = header.strip().partition(" ")
    params: dict[str, str] = {}
    for match in _CHALLENGE_PARAM.finditer(rest):
        raw = match.group(2)
        if raw.startswith('"') and raw.endswith('"'):
            raw = raw[1:-1]
        params[match.group(1).lower()] = raw
    return scheme.lower(), params


def _basic_value(username: str, secret: str) -> str:
    token = base64.b64encode(f"{username}:{secret}".encode()).decode("ascii")
    return token


def _retry_after_seconds(value: str | None) -> int | None:
    if not value:
        return None
    try:
        seconds = int(value.strip())
    except ValueError:
        return None
    return seconds if seconds > 0 else None


def retry_after_from(response: Any) -> int | None:
    headers = getattr(response, "headers", None) or {}
    getter = getattr(headers, "get", None)
    raw = getter("retry-after") if callable(getter) else None
    return _retry_after_seconds(raw)


def _auth_header(auth: DelegatedAuth) -> dict[str, str]:
    if auth.scheme.lower() == "bearer":
        return {"Authorization": f"Bearer {auth.value}"}
    return {"Authorization": f"Basic {auth.value}"}


def _repo_name(sample_repo: str, host: str) -> str:
    name = sample_repo.strip().strip("/")
    prefix = host + "/"
    if name.startswith(prefix):
        name = name[len(prefix) :]
    if name.startswith("registry-1.docker.io/"):
        name = name.split("/", 1)[1]
    return name


def _token_grants_push(token: str) -> bool | None:
    """Read an unsigned JWT payload for a push grant. None means the token is not a JWT we can inspect."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    padded = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")))
    except (ValueError, json.JSONDecodeError):
        return None
    access = payload.get("access")
    if isinstance(access, list):
        actions: list[str] = []
        for item in access:
            if isinstance(item, dict):
                actions.extend(str(a) for a in item.get("actions") or [])
        return "push" in actions or "*" in actions
    scope = payload.get("scope") or payload.get("scopes")
    if isinstance(scope, str):
        return "push" in scope.split()
    return None


class OciProvider:
    id = "oci"
    supports_custom_host = True
    supports_if_match_tag = False

    def normalize_ref(self, repository: str) -> NormalizedRef:
        raw = repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/")
        host, _, name = raw.partition("/")
        if not host or not name:
            raise ProviderError("bad_repository", "a repository is <host>/<namespace>/<name>")
        canonical = canonical_host(host)
        return NormalizedRef(
            host=canonical,
            repository=f"{canonical}/{name}",
            name=name,
            connect_host=connect_host(canonical),
        )

    def validate_config(self, host: str, config: dict[str, Any]) -> None:
        if config:
            extra = set(config) - {"sample_repository", "token_realm_hosts"}
            if extra:
                raise ProviderError("bad_config", "generic OCI credentials take no provider-specific secrets in config")
            realms = config.get("token_realm_hosts")
            if realms is not None and (
                not isinstance(realms, list) or any(not isinstance(item, str) or not item.strip() for item in realms)
            ):
                raise ProviderError("bad_config", "token_realm_hosts must be a list of hostnames")
        canonical_host(host)

    async def authenticate(
        self, ref: NormalizedRef, cred: DecryptedCredential | None, actions: tuple[str, ...]
    ) -> DelegatedAuth:
        await assert_safe_host(ref.connect_host)
        ping = await self._request("GET", f"https://{ref.connect_host}/v2/")
        if ping.status_code == 200:
            if cred is None:
                return DelegatedAuth(scheme="Bearer", value="")
            return DelegatedAuth(scheme="Basic", value=_basic_value(cred.username, cred.secret))
        if ping.status_code != 401:
            raise ProviderError("unreachable", "the registry did not accept a /v2/ probe")
        scheme, params = parse_challenge(ping.headers.get("www-authenticate"))
        if scheme == "basic":
            if cred is None:
                raise ProviderError("auth_failed", "the registry requires credentials")
            return DelegatedAuth(scheme="Basic", value=_basic_value(cred.username, cred.secret))
        if scheme != "bearer" or "realm" not in params:
            raise ProviderError("auth_failed", "the registry challenge is not Bearer or Basic")
        # A /v2/ challenge may name a wider scope than the caller asked for. Honour the requested actions.
        scope = f"repository:{ref.name}:{','.join(actions)}"
        token = await self._exchange(
            params["realm"], params.get("service"), scope, cred, ref.host, cred.config if cred else {}
        )
        return DelegatedAuth(scheme="Bearer", value=token)

    async def check_capabilities(
        self, host: str, cred: DecryptedCredential, sample_repo: str | None = None
    ) -> CapabilityReport:
        canonical = canonical_host(host)
        dial = connect_host(canonical)
        try:
            await assert_safe_host(dial)
            ping = await self._request("GET", f"https://{dial}/v2/")
        except SsrfRejected as exc:
            return CapabilityReport(False, False, False, None, exc.code, "unreachable")
        except RegistryHttpError as exc:
            return CapabilityReport(False, False, False, None, exc.code, "unreachable")
        except ProviderError as exc:
            status = "auth_failed" if exc.code in {"auth_failed", "untrusted_realm"} else "unreachable"
            return CapabilityReport(exc.code != "unreachable", False, False, None, exc.code, status)

        scheme, params = parse_challenge(ping.headers.get("www-authenticate"))
        auth_scheme = scheme or ("none" if ping.status_code == 200 else None)
        try:
            auth = await self._auth_for_ping(dial, ping, cred, sample_repo, ("pull",))
        except ProviderError as exc:
            status = "auth_failed" if exc.code in {"auth_failed", "untrusted_realm"} else "unreachable"
            return CapabilityReport(exc.code != "unreachable", False, False, auth_scheme, exc.code, status)
        except SsrfRejected as exc:
            return CapabilityReport(True, False, False, auth_scheme, exc.code, "unreachable")

        if ping.status_code not in {200, 401}:
            return CapabilityReport(True, False, False, auth_scheme, "unreachable", "unreachable")

        can_pull = False
        can_push = False
        error: str | None = None
        if sample_repo:
            name = _repo_name(sample_repo, canonical)
            try:
                can_pull = await self._probe_pull(dial, name, cred, ping)
                can_push = await self._probe_push(dial, name, cred, ping)
            except SsrfRejected as exc:
                error = exc.code
            except (ProviderError, RegistryHttpError) as exc:
                error = getattr(exc, "code", "unreachable")
        if error is not None:
            status = "auth_failed" if error == "auth_failed" else "unreachable"
        elif sample_repo:
            status = "active"
        else:
            # /v2/ answered, but pull and push were not probed, so capabilities stay unverified.
            status = "unverified"
        return CapabilityReport(True, can_pull, can_push, auth_scheme or auth.scheme, error, status)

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
        digest = response.headers.get("docker-content-digest")
        return HeadResult(
            digest=digest,
            etag=response.headers.get("etag"),
            status=response.status_code,
            retry_after=retry_after_from(response),
        )

    def verify_webhook(self, headers: Mapping[str, str], body: bytes, secret: str) -> list[WebhookPushEvent]:
        from empireo_api.registries.webhook_auth import hmac_push_events

        return hmac_push_events(headers, body, secret)

    async def registry_client_auth(self, ref: NormalizedRef, cred: DecryptedCredential) -> tuple[str, str]:
        del ref
        return cred.username, cred.secret

    async def _auth_for_ping(
        self,
        dial: str,
        ping: Any,
        cred: DecryptedCredential | None,
        sample_repo: str | None,
        actions: tuple[str, ...],
    ) -> DelegatedAuth:
        if ping.status_code == 200:
            if cred is None:
                return DelegatedAuth(scheme="Bearer", value="")
            return DelegatedAuth(scheme="Basic", value=_basic_value(cred.username, cred.secret))
        scheme, params = parse_challenge(ping.headers.get("www-authenticate"))
        if scheme == "basic":
            if cred is None:
                raise ProviderError("auth_failed", "the registry requires credentials")
            return DelegatedAuth(scheme="Basic", value=_basic_value(cred.username, cred.secret))
        if scheme != "bearer" or "realm" not in params:
            raise ProviderError("auth_failed", "the registry challenge is not Bearer or Basic")
        name = _repo_name(sample_repo, canonical_host(dial)) if sample_repo else ""
        scope = params.get("scope")
        if name:
            scope = f"repository:{name}:{','.join(actions)}"
        token = await self._exchange(
            params["realm"], params.get("service"), scope, cred, canonical_host(dial), cred.config if cred else {}
        )
        return DelegatedAuth(scheme="Bearer", value=token)

    async def _exchange(
        self,
        realm: str,
        service: str | None,
        scope: str | None,
        cred: DecryptedCredential | None,
        registry_host: str,
        config: dict[str, Any],
    ) -> str:
        await assert_safe_url(realm, allow_query=True)
        parts = urlsplit(realm)
        query = dict(parse_qsl(parts.query, keep_blank_values=True))
        if service:
            query["service"] = service
        if scope:
            query["scope"] = scope
        url = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))
        headers: dict[str, str] = {}
        auth = None
        if cred is not None:
            if not realm_may_receive_credentials(registry_host, realm, config):
                raise ProviderError(
                    "untrusted_realm",
                    "the registry named a token host that is not trusted for this credential",
                )
            auth = (cred.username, cred.secret)
        response = await self._request("GET", url, headers=headers, auth=auth)
        if response.status_code in {401, 403}:
            raise ProviderError("auth_failed", "the registry refused the credential")
        if response.status_code != 200:
            raise ProviderError("unreachable", "the token realm did not return a token")
        try:
            payload = response.json()
        except ValueError as exc:
            raise ProviderError("auth_failed", "the token realm returned an unreadable body") from exc
        token = payload.get("token") or payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise ProviderError("auth_failed", "the token realm returned no token")
        return token

    async def _probe_pull(self, dial: str, name: str, cred: DecryptedCredential, ping: Any) -> bool:
        auth = await self._auth_for_ping(dial, ping, cred, name, ("pull",))
        response = await self._request(
            "GET",
            f"https://{dial}/v2/{name}/tags/list?n=1",
            headers=_auth_header(auth),
        )
        if response.status_code in {200, 404}:
            return True
        if response.status_code in {401, 403}:
            return False
        return False

    async def _probe_push(self, dial: str, name: str, cred: DecryptedCredential, ping: Any) -> bool:
        scheme, _params = parse_challenge(ping.headers.get("www-authenticate"))
        if scheme == "bearer":
            try:
                push_auth = await self._auth_for_ping(dial, ping, cred, name, ("pull", "push"))
            except ProviderError:
                return False
            granted = _token_grants_push(push_auth.value)
            if granted is False:
                return False
            auth = push_auth
        else:
            auth = await self._auth_for_ping(dial, ping, cred, name, ("pull", "push"))
        started = await self._request(
            "POST",
            f"https://{dial}/v2/{name}/blobs/uploads/",
            headers=_auth_header(auth),
        )
        if started.status_code in {401, 403}:
            return False
        if started.status_code == 404:
            raise ProviderError("repo_not_found", "that repository does not exist on the registry")
        if started.status_code != 202:
            return False
        location = started.headers.get("location")
        if not location:
            log.info("upload session on %s returned no Location to cancel", dial)
            raise ProviderError("probe_cancel_failed", "the registry started an upload without a cancel URL")
        cancel = urljoin(f"https://{dial}/v2/{name}/blobs/uploads/", location)
        if not same_registry_endpoint(dial, cancel):
            log.info("upload session cancel refused for host %s", dial)
            raise ProviderError("probe_cancel_failed", "the upload cancel URL left the registry host")
        try:
            await assert_safe_url(cancel, allow_query=True)
            cancelled = await self._request("DELETE", cancel, headers=_auth_header(auth))
        except (SsrfRejected, RegistryHttpError, ProviderError) as exc:
            log.info("upload session cancel did not complete for host %s", dial)
            raise ProviderError("probe_cancel_failed", "the upload session could not be cancelled") from exc
        if cancelled.status_code not in {202, 204}:
            log.info("upload session cancel on %s returned %s", dial, cancelled.status_code)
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
        # Query, probe and token calls map 429 to rate_limited. HEAD stays a response so polling can
        # read Retry-After and back off without treating the limit as an unreachable registry.
        if response.status_code == 429 and method.upper() != "HEAD":
            raise ProviderError(
                "rate_limited",
                "the registry rate limit was exceeded",
                retry_after=retry_after_from(response),
            )
        return response
