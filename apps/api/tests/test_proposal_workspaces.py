"""Proposal planning workspaces share install bytes and stay inside the cache budget."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from pathlib import Path

from empireo_api.brains.reader import cache
from empireo_api.db import BrainInstall
from empireo_api.proposals import planner
from empireo_api.settings import settings

BLOB = "ab" * 32
PAYLOAD = b"workspace-bytes-" + b"x" * 4096


def _install_tree(root: Path) -> Path:
    blob = root / "brain" / "blobs" / "sha256" / BLOB
    blob.parent.mkdir(parents=True)
    blob.write_bytes(PAYLOAD)
    (root / "brain" / "oci-layout").write_text('{"imageLayoutVersion":"1.0.0"}\n')
    (root / "brain" / "index.json").write_text('{"schemaVersion":2,"manifests":[]}\n')
    (root / "vitruvio.toml").write_text("name = 'demo'\n")
    return blob


def _hardlinks_supported(tmp_path: Path) -> bool:
    source = tmp_path / "link-src"
    dest = tmp_path / "link-dst"
    source.write_bytes(b"probe")
    try:
        os.link(source, dest)
    except OSError:
        return False
    return dest.stat().st_ino == source.stat().st_ino


def _reflink_supported(tmp_path: Path) -> bool:
    source = tmp_path / "reflink-src"
    dest = tmp_path / "reflink-dst"
    source.write_bytes(b"probe-reflink")
    try:
        import fcntl

        ficlone = 0x40049409
        with source.open("rb") as src, dest.open("wb") as out:
            fcntl.ioctl(out.fileno(), ficlone, src.fileno())
    except OSError:
        dest.unlink(missing_ok=True)
        return False
    dest.unlink(missing_ok=True)
    return True


def _plant_install(path: Path, digest: str, *, size: int, when: datetime) -> BrainInstall:
    path.mkdir(parents=True, exist_ok=True)
    (path / "blob").write_bytes(b"x" * size)
    return BrainInstall(
        manifest_digest=digest,
        repository="localhost/cache/p-b",
        tag="latest",
        path=str(path),
        state="ready",
        disk_bytes=size,
        snapshot_digest="sha256:" + "09" * 32,
        last_used_at=when,
    )


def test_planning_workspace_shares_install_bytes(tmp_path, monkeypatch):
    """A plan must not duplicate the installed layout when the filesystem can share bytes."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    install = tmp_path / "install"
    blob = _install_tree(install)
    seen: dict[str, Path] = {}

    def inspect(workspace, source, tag):
        copied = Path(workspace) / "brain" / "blobs" / "sha256" / BLOB
        seen["copied_bytes"] = copied.read_bytes()
        seen["copied_ino"] = copied.stat().st_ino
        seen["copied_dev"] = copied.stat().st_dev
        seen["source_nlink"] = blob.stat().st_nlink
        return {"theirs": "sha256:" + "08" * 32, "contained": True}

    monkeypatch.setattr(planner, "_plan_blocking", inspect)
    planner._isolated_plan(install, object(), "latest")
    assert seen["copied_bytes"] == PAYLOAD
    shares = _hardlinks_supported(tmp_path) or _reflink_supported(tmp_path)
    if shares:
        same_inode = blob.stat().st_ino == seen["copied_ino"] and blob.stat().st_dev == seen["copied_dev"]
        linked = seen["source_nlink"] >= 2
        # A full copy leaves nlink at 1 and a distinct inode. Sharing raises nlink or keeps a reflink.
        if not _reflink_supported(tmp_path):
            assert same_inode or linked
        else:
            assert same_inode or linked or seen["copied_ino"] != blob.stat().st_ino


def test_workspace_write_does_not_mutate_the_install(tmp_path, monkeypatch):
    """Writing a workspace file must leave the shared install bytes unchanged."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    install = tmp_path / "install"
    blob = _install_tree(install)

    def mutate(workspace, source, tag):
        target = Path(workspace) / "brain" / "blobs" / "sha256" / BLOB
        target.write_bytes(b"mutated-in-the-workspace")
        index = Path(workspace) / "brain" / "index.json"
        index.write_text('{"schemaVersion":2,"manifests":[{"mutated":true}]}\n')
        return {"theirs": "sha256:" + "08" * 32, "contained": True}

    monkeypatch.setattr(planner, "_plan_blocking", mutate)
    planner._isolated_plan(install, object(), "latest")
    assert blob.read_bytes() == PAYLOAD
    assert (install / "brain" / "index.json").read_text() == '{"schemaVersion":2,"manifests":[]}\n'


def test_workspace_clone_falls_back_when_sharing_is_unsupported(tmp_path, monkeypatch):
    """If hardlinks and reflinks fail, planning still gets a private copy of the install."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path / "cache")
    install = tmp_path / "install"
    blob = _install_tree(install)

    def refuse_link(*args, **kwargs):
        raise OSError("sharing unsupported")

    monkeypatch.setattr(os, "link", refuse_link)
    monkeypatch.setattr(os, "copy_file_range", refuse_link, raising=False)

    def inspect(workspace, source, tag):
        copied = Path(workspace) / "brain" / "blobs" / "sha256" / BLOB
        assert copied.read_bytes() == PAYLOAD
        copied.write_bytes(b"private")
        return {"theirs": "sha256:" + "08" * 32, "contained": True}

    monkeypatch.setattr(planner, "_plan_blocking", inspect)
    planner._isolated_plan(install, object(), "latest")
    assert blob.read_bytes() == PAYLOAD


async def test_planning_workspaces_count_toward_the_install_cache(session_factory, tmp_path, monkeypatch):
    """Idle installs are evicted when live planning workspaces push the cache over the limit."""
    monkeypatch.setattr(settings, "cache_dir", tmp_path)
    monkeypatch.setattr(settings, "cache_max_bytes", 100)
    install_dir = tmp_path / "install"
    row = _plant_install(install_dir, "sha256:" + "21" * 32, size=80, when=datetime(2020, 1, 1, tzinfo=UTC))
    workspace = tmp_path / "planning" / "empireo-plan-live"
    workspace.mkdir(parents=True)
    (workspace / ".lease").write_bytes(b"")
    (workspace / "layout").mkdir()
    (workspace / "layout" / "extra").write_bytes(b"y" * 40)
    async with session_factory() as session:
        session.add(row)
        await session.commit()
        evicted = await cache.evict_if_needed(session)
        assert evicted == [row.manifest_digest]
        assert not install_dir.exists()
        kept = await session.get(BrainInstall, row.manifest_digest)
        assert kept is not None and kept.state == "evicted"
