"""A BrainService over a cached install, with the registry client injected per call.

The runtime builds its registry client from the environment and, on first use, writes the credential into the
Docker config: unacceptable in a process that reads brains for many users. `EmpireoRemoteOps` hands `InstallOps` a
client this API authenticated itself (a token it minted for the hosted registry), exactly what the phase 1 spike
proved. Everything else is the runtime's own: init, pull, verify, auth_status, blocks, resolve, catalog, search.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

from empireo_api.brains.clients import RegistryAccess
from empireo_api.settings import settings

READER_ACTOR = {"id": "empireo/reader", "kind": "service"}
REF_NAME_ANNOTATION = "org.opencontainers.image.ref.name"


class InstallRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def install_root(repository: str, manifest_digest: str) -> Path:
    digest_hex = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest
    return settings.cache_dir / hashlib.sha256(repository.encode()).hexdigest()[:16] / digest_hex


def make_service(root: Path, repository: str, tag: str, *, insecure: bool) -> Any:
    """Port of vitruvio.server.brain.make_service: a disposable project around one install."""
    from vitruvio.kernel import load_project, resolve
    from vitruvio.runtime import BrainService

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


def open_service(root: Path) -> Any:
    """A service over an install that already exists."""
    from vitruvio.kernel import resolve
    from vitruvio.runtime import BrainService

    selected = resolve(brain=root / "brain", config=root / "vitruvio.toml", require_layout=True)
    return BrainService(selected)


def _remote_ops(session: Any, client: Any) -> Any:
    from vitruvio.runtime.ops.remote import RemoteOps
    from vitruvio.runtime.registry import normalize_reference

    class EmpireoRemoteOps(RemoteOps):
        def __init__(self, session: Any, client: Any) -> None:
            super().__init__(session)
            self._injected = client

        def _client(self, reference: str, **_: Any) -> tuple[Any, str, list[str]]:
            effective = normalize_reference(reference)[1]
            return self._injected, effective, []

    return EmpireoRemoteOps(session, client)


def installed_manifest_digest(layout: Path, tag: str) -> str | None:
    index_path = layout / "index.json"
    if not index_path.is_file():
        return None
    index = json.loads(index_path.read_text(encoding="utf-8"))
    for entry in index.get("manifests", []):
        if entry.get("annotations", {}).get(REF_NAME_ANNOTATION) == tag:
            return str(entry["digest"])
    return None


def disk_usage(path: Path) -> int:
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())


@dataclass
class InstallOutcome:
    manifest_digest: str
    snapshot_digest: str
    fetch_bytes: int
    disk_bytes: int
    block_count: int
    integrity: bool
    roots: dict[str, str]
    authenticity: dict[str, Any]
    attribution: dict[str, Any] | None
    warnings: list[str] = field(default_factory=list)


def install(access: RegistryAccess, tag: str, manifest_digest: str) -> InstallOutcome:
    """Blocking: pull one tag into a fresh layout, confirm it is the manifest the index resolved, verify, judge."""
    repository = access.display
    from vitruvio.runtime.ops.install import InstallOps

    root = install_root(repository, manifest_digest)
    if root.exists():
        shutil.rmtree(root)
    service = make_service(root, repository, tag, insecure=access.insecure)
    ops = InstallOps(service.session)
    ops.remote = _remote_ops(service.session, access.client)
    service.init(write_config=False)
    plan = ops.plan_pull(repository, tag=tag)
    fetch_bytes = int(plan.get("fetch_bytes") or 0)
    if fetch_bytes > settings.max_brain_bytes:
        raise InstallRefused(
            "too_large", f"the brain would fetch {fetch_bytes} bytes; the limit is {settings.max_brain_bytes}"
        )
    pulled = ops.pull(repository, tag=tag)
    observed = installed_manifest_digest(root / "brain", tag)
    if observed != manifest_digest:
        raise InstallRefused("tag_moved", f"the tag moved while installing: expected {manifest_digest}, got {observed}")
    verification = service.verify()
    authenticity = service.auth_status()
    attribution = service.auth_attribution() if authenticity.get("trust_root") else None
    if access.hosted and verification.get("verified"):
        from empireo_api.brains.reader.media import copy_media
        from empireo_api.storage import media_storage

        copy_media(service, root, media_storage())
    # warm the browse index so the first blocks page does not pay for it
    with contextlib.suppress(Exception):
        service.blocks("canonical", limit=1)
    return InstallOutcome(
        manifest_digest=manifest_digest,
        snapshot_digest=str(pulled["snapshot"]["digest"]),
        fetch_bytes=fetch_bytes,
        disk_bytes=disk_usage(root),
        block_count=int(verification.get("block_count") or 0),
        integrity=bool(verification.get("verified")),
        roots=dict(verification.get("roots") or {}),
        authenticity=authenticity,
        attribution=attribution,
        warnings=list(pulled.get("warnings", [])),
    )
