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
        mode = self.auth_mode.get(host, "bearer")
        req = httpx.Request(method, url)

        if parts.path.rstrip("/").endswith("/token") or parts.path.endswith("/token"):
            if auth or headers.get("authorization"):
                self.credential_hosts.append(host)
            return self._token(req, parts, headers, auth, host)

        realm_host = self.realm_hosts.get(host, host)
        if parts.path.rstrip("/") == "/v2":
            if self._authorized(headers, auth, host, need_push=False):
                return httpx.Response(200, request=req)
            challenge = (
                f'Bearer realm="https://{realm_host}/token",service="{host}"'
                if mode == "bearer"
                else f'Basic realm="{host}"'
            )
            return httpx.Response(401, headers={"WWW-Authenticate": challenge}, request=req)

        if not self._authorized(headers, auth, host, need_push=False):
            challenge = (
                f'Bearer realm="https://{realm_host}/token",service="{host}"'
                if mode == "bearer"
                else f'Basic realm="{host}"'
            )
            return httpx.Response(401, headers={"WWW-Authenticate": challenge}, request=req)

        if method == "GET" and "/tags/list" in parts.path:
            return httpx.Response(200, json={"tags": ["latest"]}, request=req)
        if method == "HEAD" and "/manifests/" in parts.path:
            return httpx.Response(200, headers={"Docker-Content-Digest": "sha256:" + "ab" * 32}, request=req)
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
        if not self._basic_ok(headers, auth):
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
            return self._basic_ok(headers, auth)
        if header.lower().startswith("bearer "):
            token = header.split(" ", 1)[1]
            if need_push:
                return host in self.push_hosts and self._token_has_push(token)
            return bool(token)
        return False

    def _basic_ok(self, headers: dict[str, str], auth: tuple[str, str] | None) -> bool:
        if auth and auth[0] and auth[1]:
            return True
        header = headers.get("authorization", "")
        return header.lower().startswith("basic ") and len(header) > 6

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


REGISTRY = FakeRegistry()
