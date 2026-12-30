"""Docker Hub adapter: alias normalisation, auth.docker.io token exchange, pull-rate 429s.

Official registry endpoint is registry-1.docker.io. Unauthenticated /v2/ challenges with
`Bearer realm="https://auth.docker.io/token",service="registry.docker.io"`. A username plus personal
access token is sent as Basic to that realm. Pull rate limits return HTTP 429 with RateLimit-* headers
on a 6-hour window (w=21600).
"""

from __future__ import annotations

from typing import Any

from empireo_api.registries.hosts import DOCKER_ALIASES, canonical_host
from empireo_api.registries.providers.base import DelegatedAuth, HeadResult, NormalizedRef
from empireo_api.registries.providers.oci import OciProvider, ProviderError, retry_after_from
from empireo_api.registries.ssrf import connect_host

DOCKER_HUB_HOSTS = {"docker.io", *DOCKER_ALIASES}


class DockerHubProvider(OciProvider):
    id = "dockerhub"
    supports_custom_host = False
    supports_if_match_tag = False

    def normalize_ref(self, repository: str) -> NormalizedRef:
        raw = repository.strip().lower().removeprefix("https://").removeprefix("oci://").strip("/")
        host, _, name = raw.partition("/")
        if not host or not name:
            raise ProviderError("bad_repository", "a repository is <host>/<namespace>/<name>")
        if host not in DOCKER_HUB_HOSTS and canonical_host(host) != "docker.io":
            raise ProviderError("bad_repository", "Docker Hub repositories use docker.io or a documented alias")
        return NormalizedRef(
            host="docker.io",
            repository=f"docker.io/{name}",
            name=name,
            connect_host=connect_host("docker.io"),
        )

    def validate_config(self, host: str, config: dict[str, Any]) -> None:
        if canonical_host(host) != "docker.io" and host.strip().lower() not in DOCKER_HUB_HOSTS:
            raise ProviderError("bad_config", "Docker Hub credentials are stored for docker.io")
        super().validate_config("docker.io", config)

    async def head_manifest(
        self, ref: NormalizedRef, tag: str, auth: DelegatedAuth, etag: str | None = None
    ) -> HeadResult:
        return await super().head_manifest(ref, tag, auth, etag)

    async def _request(self, method: str, url: str, **kwargs: Any) -> Any:
        try:
            response = await super()._request(method, url, **kwargs)
        except ProviderError as exc:
            if exc.code == "rate_limited":
                raise ProviderError(
                    "rate_limited",
                    "Docker Hub pull rate limit exceeded",
                    retry_after=exc.retry_after,
                ) from exc
            raise
        if response.status_code == 429 and method.upper() != "HEAD":
            raise ProviderError(
                "rate_limited",
                "Docker Hub pull rate limit exceeded",
                retry_after=retry_after_from(response),
            )
        return response
