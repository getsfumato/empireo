"""In-memory OCI Distribution stand-in used by API tests so probes never leave the process."""

from __future__ import annotations

import base64
import json
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx

PUBLIC_DNS = {
    "docker.io": ["1.1.1.1"],
    "registry-1.docker.io": ["1.1.1.1"],
    "index.docker.io": ["1.1.1.1"],
    "hub.docker.com": ["1.1.1.1"],
    "ghcr.io": ["1.1.1.1"],
    "auth.docker.io": ["1.1.1.1"],
}


class FakeRegistry:
    def __init__(self) -> None:
        self.auth_mode: dict[str, str] = {}
        self.push_hosts: set[str] = set()
        self.unreachable: set[str] = set()
        self.cancelled: list[str] = []
        self.requests: list[tuple[str, str]] = []
        self.credential_hosts: list[str] = []
        self.realm_hosts: dict[str, str] = {}
        self.upload_location: str | None = None
        self.omit_upload_location = False
        self.rate_limited: set[str] = set()
        self.missing_repos: set[str] = set()
        self.immutable_tags: set[str] = set()
        self.auth_headers: list[str] = []
        self.harbor_hosts: set[str] = set()
        self.expected_basic: dict[str, tuple[str, str]] = {}
        self.manifest_digest = "sha256:" + "ab" * 32
        self.unauthorized_heads: set[str] = set()
        self.head_status: dict[str, int] = {}
        self.if_none_match: list[str] = []
        self.open_hosts: set[str] = set()

    def reset(self) -> None:
        self.auth_mode.clear()
        self.push_hosts.clear()
        self.unreachable.clear()
        self.cancelled.clear()
        self.requests.clear()
        self.credential_hosts.clear()
        self.realm_hosts.clear()
        self.upload_location = None
        self.omit_upload_location = False
        self.rate_limited.clear()
        self.missing_repos.clear()
        self.immutable_tags.clear()
        self.auth_headers.clear()
        self.harbor_hosts.clear()
        self.expected_basic.clear()
        self.manifest_digest = "sha256:" + "ab" * 32
        self.unauthorized_heads.clear()
        self.head_status.clear()
        self.if_none_match.clear()
        self.open_hosts.clear()

    async def resolve(self, host: str, port: int) -> list[str]:
        if host in {"localhost", "localhost.localdomain"}:
            return ["127.0.0.1"]
        return PUBLIC_DNS.get(host, ["1.1.1.1"])

    async def request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        content: bytes | None = None,
        auth: tuple[str, str] | None = None,
        resolver: Any = None,
    ) -> httpx.Response:
        parts = urlsplit(url)
        host = (parts.hostname or "").lower()
        if parts.port and parts.port != 443:
            host = f"{host}:{parts.port}"
        self.requests.append((method, url))
        if host in self.unreachable:
            raise httpx.ConnectError("unreachable")
        headers = {k.lower(): v for k, v in (headers or {}).items()}
        if headers.get("authorization"):
            self.auth_headers.append(headers["authorization"])
        elif auth:
            token = base64.b64encode(f"{auth[0]}:{auth[1]}".encode()).decode()
            self.auth_headers.append(f"Basic {token}")
        if host in self.rate_limited:
            return httpx.Response(
                429,
                headers={
                    "RateLimit-Limit": "100;w=21600",
                    "RateLimit-Remaining": "0;w=21600",
                    "Retry-After": "120",
                },
                request=httpx.Request(method, url),
            )
        mode = self.auth_mode.get(host, "bearer")
        req = httpx.Request(method, url)
        if host in self.open_hosts:
            if parts.path.rstrip("/") == "/v2":
                return httpx.Response(200, request=req)
            return httpx.Response(200, json={"tags": ["latest"]}, request=req)

        if parts.path.rstrip("/").endswith("/token") or parts.path.endswith("/token"):
            if auth or headers.get("authorization"):
                self.credential_hosts.append(host)
            return self._token(req, parts, headers, auth, host)

        realm_host = self.realm_hosts.get(host, host)
        token_path = "/service/token" if host in self.harbor_hosts else "/token"
        service = "harbor-registry" if host in self.harbor_hosts else host
        challenge = (
            f'Bearer realm="https://{realm_host}{token_path}",service="{service}"'
            if mode == "bearer"
            else f'Basic realm="{host}"'
        )
        if parts.path.rstrip("/") == "/v2":
            if self._authorized(headers, auth, host, need_push=False):
                return httpx.Response(200, request=req)
            return httpx.Response(401, headers={"WWW-Authenticate": challenge}, request=req)

        if not self._authorized(headers, auth, host, need_push=False):
            return httpx.Response(401, headers={"WWW-Authenticate": challenge}, request=req)

        repo = _repo_from_path(parts.path)
        if repo and repo in self.missing_repos:
            return httpx.Response(
                404,
                json={"errors": [{"code": "NAME_UNKNOWN", "message": f"repository {repo} does not exist"}]},
                request=req,
            )
        if method == "GET" and "/tags/list" in parts.path:
            return httpx.Response(200, json={"tags": ["latest"]}, request=req)
        if method == "HEAD" and "/manifests/" in parts.path:
            if host in self.unauthorized_heads:
                return httpx.Response(401, headers={"WWW-Authenticate": challenge}, request=req)
            forced = self.head_status.get(host)
            if forced:
                extra = {"Retry-After": "120"} if forced == 429 else {}
                return httpx.Response(forced, headers=extra, request=req)
            digest = self.manifest_digest
            etag = f'"{digest}"'
            offered = headers.get("if-none-match", "").strip()
            if offered:
                self.if_none_match.append(offered)
            if offered and offered.strip('"') == digest:
                return httpx.Response(304, headers={"ETag": etag, "Docker-Content-Digest": digest}, request=req)
            return httpx.Response(200, headers={"ETag": etag, "Docker-Content-Digest": digest}, request=req)
        if method == "PUT" and "/manifests/" in parts.path:
            tag = parts.path.rsplit("/", 1)[-1]
            if f"{repo}:{tag}" in self.immutable_tags:
                # ECR PutImage / manifest PUT: ImageTagAlreadyExistsException. HEAD never returns this.
                return httpx.Response(
                    400,
                    json={
                        "errors": [
                            {
                                "code": "TAG_INVALID",
                                "message": "ImageTagAlreadyExistsException: The image tag already exists "
                                "in the repository and cannot be overwritten because the tag is immutable.",
                            }
                        ]
                    },
                    request=req,
                )
            return httpx.Response(201, headers={"Docker-Content-Digest": "sha256:" + "ab" * 32}, request=req)
        if method == "POST" and parts.path.endswith("/blobs/uploads/"):
            if not self._authorized(headers, auth, host, need_push=True):
                return httpx.Response(403, request=req)
            if self.omit_upload_location:
                return httpx.Response(202, request=req)
            location = self.upload_location or f"https://{host}{parts.path}session-1"
            return httpx.Response(202, headers={"Location": location}, request=req)
        if method == "DELETE":
            self.cancelled.append(url)
            if "/blobs/uploads/" in parts.path:
                return httpx.Response(204, request=req)
            return httpx.Response(204, request=req)
        return httpx.Response(404, request=req)

    def _token(
        self,
        req: httpx.Request,
        parts: Any,
        headers: dict[str, str],
        auth: tuple[str, str] | None,
        host: str,
    ) -> httpx.Response:
        expected = self.expected_basic.get(host)
        presented = bool(auth) or bool(headers.get("authorization"))
        if not presented:
            if expected is not None:
                return httpx.Response(401, request=req)
        elif not self._basic_ok(headers, auth, host):
            return httpx.Response(401, request=req)
        scope = parse_qs(parts.query).get("scope", [""])[0]
        actions = ["pull"]
        if host in self.push_hosts and "push" in scope:
            actions.append("push")
        payload = base64.urlsafe_b64encode(json.dumps({"access": [{"actions": actions}]}).encode()).decode().rstrip("=")
        token = f"aaa.{payload}.sig"
        return httpx.Response(200, json={"token": token}, request=req)

    def _authorized(self, headers: dict[str, str], auth: tuple[str, str] | None, host: str, *, need_push: bool) -> bool:
        mode = self.auth_mode.get(host, "bearer")
        header = headers.get("authorization", "")
        if mode == "basic":
            return self._basic_ok(headers, auth, host)
        if header.lower().startswith("bearer "):
            token = header.split(" ", 1)[1]
            if need_push:
                return host in self.push_hosts and self._token_has_push(token)
            return bool(token)
        return False

    def _basic_ok(self, headers: dict[str, str], auth: tuple[str, str] | None, host: str) -> bool:
        pair = auth if auth and auth[0] and auth[1] else _basic_pair(headers.get("authorization", ""))
        if pair is None:
            return False
        expected = self.expected_basic.get(host)
        if expected is None:
            return True
        return pair == expected

    def _token_has_push(self, token: str) -> bool:
        parts = token.split(".")
        if len(parts) != 3:
            return False
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        try:
            payload = json.loads(base64.urlsafe_b64decode(padded.encode()))
        except (ValueError, json.JSONDecodeError):
            return False
        access = payload.get("access") or []
        return any("push" in (item.get("actions") or []) for item in access if isinstance(item, dict))


def _basic_pair(header: str) -> tuple[str, str] | None:
    if not header.lower().startswith("basic ") or len(header) <= 6:
        return None
    try:
        decoded = base64.b64decode(header.split(" ", 1)[1].encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return None
    user, sep, password = decoded.partition(":")
    if not sep or not user or not password:
        return None
    return user, password


def _repo_from_path(path: str) -> str:
    parts = [item for item in path.split("/") if item]
    if len(parts) >= 3 and parts[0] == "v2":
        return "/".join(parts[1:-2] if parts[-2] in {"tags", "manifests", "blobs"} else parts[1:])
    return ""


REGISTRY = FakeRegistry()
