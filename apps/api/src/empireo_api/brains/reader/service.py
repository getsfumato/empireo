"""Install immutable OCI layouts and inspect them through the protocol SDK."""

from __future__ import annotations

import asyncio
import ctypes
import errno
import hashlib
import json
import os
import shutil
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from boltzmann.blocks.provenance import Actor
from boltzmann.brain import Brain
from boltzmann.distribution.registry import RegistryReferrers

from empireo_api.brains.clients import RegistryAccess
from empireo_api.settings import settings

from .projection import write_projection
from .sdk import Reader

READER_ACTOR = {"id": "empireo/reader", "kind": "service"}
REF_NAME_ANNOTATION = "org.opencontainers.image.ref.name"
STAGING_PREFIX = "staging-"
REPLACING_PREFIX = ".replacing-"
_AT_FDCWD = -100
_RENAME_EXCHANGE = 2
_EXCHANGE_UNSUPPORTED = {errno.EINVAL, errno.ENOSYS, errno.EOPNOTSUPP}
if hasattr(errno, "ENOTSUP"):
    _EXCHANGE_UNSUPPORTED.add(errno.ENOTSUP)


class InstallRefused(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def install_root(repository: str, manifest_digest: str) -> Path:
    digest_hex = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest
    return settings.cache_dir / hashlib.sha256(repository.encode()).hexdigest()[:16] / digest_hex


def open_service(root: Path, *, projection: bool = True) -> Reader:
    layout = root / "brain"
    if not (layout / "index.json").is_file():
        raise InstallRefused("missing_layout", "The cached layout is missing")
    reader = Reader(Brain.open(layout, actor=Actor(**READER_ACTOR)), root=root)
    if projection:
        reader.ensure_ready()
    return reader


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
    signature_refs: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class _PinnedPull:
    """Make SDK resolution reuse exactly the manifest that passed preflight."""

    def __init__(self, client, manifest):
        self.manifest = manifest
        self.signature_refs = []
        self.pull_blob = client.pull_blob
        if isinstance(client, RegistryReferrers):

            async def referrers(*args, **kwargs):
                listing = await client.referrers(*args, **kwargs)
                self.signature_refs = [str(item.digest) for item in listing]
                return listing

            self.referrers = referrers
            self.pull_referrer = client.pull_referrer
            self.push_referrer = client.push_referrer

    async def resolve(self, reference, tag):
        return self.manifest


def install(access: RegistryAccess, tag: str, manifest_digest: str) -> InstallOutcome:
    """Blocking: pull one tag into a fresh layout, confirm it is the manifest the index resolved, verify, judge."""
    repository = access.display

    root = install_root(repository, manifest_digest)
    manifest = asyncio.run(access.client.resolve(access.repository, tag))
    if str(manifest.digest) != manifest_digest:
        raise InstallRefused("tag_moved", "The tag changed before installation")
    fetch_bytes = manifest.config.size + sum(layer.size for layer in manifest.layers)
    if fetch_bytes > settings.max_brain_bytes:
        raise InstallRefused(
            "too_large", f"the brain would fetch {fetch_bytes} bytes; the limit is {settings.max_brain_bytes}"
        )
    root.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=f"{STAGING_PREFIX}{root.name}-", dir=root.parent))
    try:
        layout = staging / "install"
        client = _PinnedPull(access.client, manifest)
        outcome = _pull(layout, client, access, tag, manifest_digest, fetch_bytes)
        _publish(layout, root)
        return outcome
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


def _publish(layout: Path, root: Path) -> None:
    """Put a finished layout at `root` without removing the live tree first.

    A missing destination is a single rename. An existing one is exchanged with the new layout so a
    reader never observes a missing directory between delete and replace.
    """
    if not root.exists():
        layout.rename(root)
        return
    try:
        _rename_exchange(layout, root)
    except OSError as exc:
        if not _exchange_unsupported(exc):
            raise
        _publish_fallback(layout, root)


def _exchange_unsupported(exc: OSError) -> bool:
    if exc.errno in _EXCHANGE_UNSUPPORTED:
        return True
    return exc.errno is None and "renameat2" in str(exc)


def _publish_fallback(layout: Path, root: Path) -> None:
    """Replace `root` only on platforms without directory exchange.

    The previous tree is renamed aside first. If the process dies before the new layout is in place,
    the sweep restores `.replacing-*` when `root` is missing.
    """
    replaced = root.parent / f"{REPLACING_PREFIX}{root.name}-{os.urandom(4).hex()}"
    root.rename(replaced)
    try:
        layout.rename(root)
    except OSError:
        if replaced.exists() and not root.exists():
            replaced.rename(root)
        raise
    shutil.rmtree(replaced, ignore_errors=True)


def _rename_exchange(src: Path, dst: Path) -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise OSError(errno.ENOSYS, "renameat2 is unavailable")
    renameat2.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    renameat2.restype = ctypes.c_int
    rc = renameat2(_AT_FDCWD, os.fsencode(src), _AT_FDCWD, os.fsencode(dst), _RENAME_EXCHANGE)
    if rc != 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err), str(src), None, str(dst))


def _pull(root, client, access, tag, manifest_digest, fetch_bytes):
    brain = Brain.open(root / "brain", actor=Actor(**READER_ACTOR))
    pulled = asyncio.run(brain.pull(client, access.repository, tag))
    observed = installed_manifest_digest(root / "brain", tag)
    if observed != manifest_digest:
        raise InstallRefused("tag_moved", f"the tag moved while installing: expected {manifest_digest}, got {observed}")
    service = Reader(brain, root=root)
    verified = brain.verify()
    authenticity = service.auth_status(integrity=verified)
    attribution = authenticity.get("attribution")
    write_projection(service, root)
    if access.hosted and verified:
        from empireo_api.brains.reader.media import copy_media
        from empireo_api.storage import media_storage

        copy_media(service, root, media_storage())
    service.close()
    return InstallOutcome(
        manifest_digest=manifest_digest,
        snapshot_digest=str(pulled.digest),
        fetch_bytes=fetch_bytes,
        disk_bytes=disk_usage(root),
        block_count=pulled.block_count,
        integrity=verified,
        roots={k.value: str(v.root) for k, v in pulled.modules.items()},
        authenticity=authenticity,
        attribution=attribution,
        signature_refs=client.signature_refs,
    )
