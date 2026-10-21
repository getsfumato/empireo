"""Spike #1: install an external brain through vitruvio.runtime with a client authenticated per request.

What it proves:
  1. `OrasRegistryClient(registry=<pre-authenticated oras Registry>)` works end to end for plan_pull + pull.
  2. A `RemoteOps` subclass can hand that client to `InstallOps` without touching process-global state.
  3. `~/.docker/config.json` is byte-identical before and after (the `login()` path is never taken).
  4. The installed brain reports the same snapshot digest and authenticity state as the CLI does.

Usage:
  uv run --project apps/api python apps/api/spikes/pull_external.py docker.io/alexfiorenza/facultad-simulacion latest

Credentials: `EMPIREO_SPIKE_USERNAME` / `EMPIREO_SPIKE_TOKEN`, else vitruvio's own stored credential for the host
(read through `credential_for`, which is what the CLI does), else anonymous.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import tomli_w
from vitruvio.kernel import load_project, resolve
from vitruvio.runtime import BrainService
from vitruvio.runtime.ops.install import InstallOps
from vitruvio.runtime.ops.remote import RemoteOps
from vitruvio.runtime.registry import credential_for, isolate_docker_config, normalize_reference, quiet_oras

READER_ACTOR = {"id": "empireo/reader", "kind": "service"}


def build_client(username: str | None, token: str | None, *, insecure: bool = False) -> Any:
    """A registry client authenticated in-process. Never calls `login()`."""
    import oras.provider
    from boltzmann.distribution.oras_client import OrasRegistryClient

    registry = oras.provider.Registry(insecure=insecure, auth_backend="token")
    if username and token:
        registry.auth.set_basic_auth(username, token)
    client = OrasRegistryClient(insecure=insecure, registry=registry)
    quiet_oras()
    warning = isolate_docker_config(client)
    if warning:
        print("warning:", warning, file=sys.stderr)
    return client


class EmpireoRemoteOps(RemoteOps):
    """RemoteOps whose client is injected rather than built from the environment."""

    def __init__(self, session: Any, client: Any) -> None:
        super().__init__(session)
        self._injected = client

    def _client(self, reference: str, **_: Any) -> tuple[Any, str, list[str]]:
        _, effective = normalize_reference(reference)
        return self._injected, effective, []


def make_service(root: Path, repository: str, tag: str, *, insecure: bool = False) -> BrainService:
    """Port of vitruvio.server.brain.make_service without the server's env-driven policy."""
    root.mkdir(parents=True, exist_ok=True)
    layout = root / "brain"
    document = {
        "actor": READER_ACTOR,
        "brain": {"path": str(layout), "publish": True},
        "registry": {"reference": repository, "tag": tag, "insecure": insecure},
    }
    config_path = root / "vitruvio.toml"
    config_path.write_text(tomli_w.dumps(document), encoding="utf-8")
    load_project(config_path)
    selected = resolve(brain=layout, config=config_path, require_layout=False)
    return BrainService(selected)


def main() -> int:
    repository = sys.argv[1] if len(sys.argv) > 1 else "docker.io/alexfiorenza/facultad-simulacion"
    tag = sys.argv[2] if len(sys.argv) > 2 else "latest"

    username = os.environ.get("EMPIREO_SPIKE_USERNAME")
    token = os.environ.get("EMPIREO_SPIKE_TOKEN")
    source = "env"
    if not (username and token):
        credential = credential_for(repository)
        if not credential.anonymous:
            username, token, source = credential.username, credential.token.reveal(), "vitruvio store"
        else:
            source = "anonymous"
    print(f"credential source: {source} ({username or '-'})")

    docker_config = Path.home() / ".docker" / "config.json"
    before = docker_config.read_bytes() if docker_config.exists() else None

    cache = Path(os.environ.get("EMPIREO_CACHE", tempfile.mkdtemp(prefix="empireo-spike-")))
    root = cache / hashlib.sha256(repository.encode()).hexdigest()[:16]
    print(f"install root: {root}")

    client = build_client(username, token)
    service = make_service(root, repository, tag)
    ops = InstallOps(service.session)
    ops.remote = EmpireoRemoteOps(service.session, client)

    service.init(write_config=False)
    started = time.perf_counter()
    plan = ops.plan_pull(repository, tag=tag)
    print(
        "plan:",
        json.dumps(
            {k: plan.get(k) for k in ("fetch_bytes", "is_noop", "fetch_layers", "reuse_layers", "vector_models")},
            default=str,
        ),
    )
    pulled = ops.pull(repository, tag=tag)
    print(f"pulled snapshot: {pulled['snapshot']['digest']} in {time.perf_counter() - started:.1f}s")

    verification = service.verify()
    status = service.auth_status()
    print("verify:", verification["verified"])
    print("auth status:", status["state"], "| integrity:", status["integrity"], "| pinned:", status["pinned"])
    for signature in status.get("signatures", []):
        print("  signature:", signature["key"], signature.get("subject"), signature["outcome"])

    after = docker_config.read_bytes() if docker_config.exists() else None
    untouched = before == after
    print("docker config untouched:", untouched)
    return 0 if (verification["verified"] and untouched) else 1


if __name__ == "__main__":
    raise SystemExit(main())
