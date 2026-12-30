"""GitHub Container Registry adapter: ghcr.io PAT exchange at https://ghcr.io/token.

Unauthenticated /v2/ challenges with `Bearer realm="https://ghcr.io/token",service="ghcr.io"`.
GitHub Packages authenticates the container registry with a personal access token (classic):
`read:packages` to pull, `write:packages` to pull and push. The token endpoint wants a real
repository scope such as `repository:owner/name:pull`.
"""

from __future__ import annotations

from typing import Any

from empireo_api.registries.hosts import canonical_host
from empireo_api.registries.providers.base import NormalizedRef
from empireo_api.registries.providers.oci import OciProvider, ProviderError


class GhcrProvider(OciProvider):
    id = "ghcr"
    supports_custom_host = False
    supports_if_match_tag = False

    def normalize_ref(self, repository: str) -> NormalizedRef:
        ref = super().normalize_ref(repository)
        if ref.host != "ghcr.io":
            raise ProviderError("bad_repository", "GHCR repositories use ghcr.io")
        return ref

    def validate_config(self, host: str, config: dict[str, Any]) -> None:
        if canonical_host(host) != "ghcr.io":
            raise ProviderError("bad_config", "GHCR credentials are stored for ghcr.io")
        super().validate_config("ghcr.io", config)
