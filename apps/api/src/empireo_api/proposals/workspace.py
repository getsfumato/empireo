"""Clone an install into a planning workspace without a second full copy of every blob.

Reflinks share extents and copy on write. Hardlinks share inodes, so a write has to copy the
file up first. When neither is available the clone falls back to a private copy.
"""

from __future__ import annotations

import builtins
import errno
import fcntl
import io
import os
import shutil
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

_FICLONE = 0x40049409
_WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_TRUNC
_active = threading.local()
_orig_open = builtins.open
_orig_io_open = io.open
_orig_os_open = os.open
_orig_truncate = os.truncate
_patched = False
_patch_lock = threading.Lock()
_users = 0


def clone_install(source: Path, destination: Path) -> None:
    """Copy `source` to `destination`, sharing bytes when the filesystem allows it."""
    source = Path(source)
    destination = Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    destination.mkdir(parents=True)
    try:
        _clone_into(source, destination)
    except Exception:
        shutil.rmtree(destination, ignore_errors=True)
        raise


def _clone_into(source: Path, destination: Path) -> None:
    for root, dirs, files in os.walk(source, followlinks=False):
        rel = Path(root).relative_to(source)
        target_root = destination / rel
        target_root.mkdir(parents=True, exist_ok=True)
        kept: list[str] = []
        for name in dirs:
            child = Path(root) / name
            dest = target_root / name
            if child.is_symlink():
                os.symlink(os.readlink(child), dest)
            else:
                kept.append(name)
        dirs[:] = kept
        for name in files:
            _clone_file(Path(root) / name, target_root / name)


def _clone_file(source: Path, destination: Path) -> None:
    if source.is_symlink():
        os.symlink(os.readlink(source), destination)
        return
    if _reflink(source, destination):
        return
    try:
        os.link(source, destination)
        return
    except OSError as exc:
        if exc.errno not in {errno.EXDEV, errno.EPERM, errno.EMLINK, errno.EACCES, errno.ENOTSUP, errno.EOPNOTSUPP}:
            if destination.exists() or destination.is_symlink():
                destination.unlink()
            # Unexpected errors still fall back: a private copy is safer than a failed plan.
        elif destination.exists() or destination.is_symlink():
            destination.unlink()
    shutil.copy2(source, destination, follow_symlinks=False)


def _reflink(source: Path, destination: Path) -> bool:
    try:
        with _orig_open(source, "rb") as src, _orig_open(destination, "wb") as dest:
            fcntl.ioctl(dest.fileno(), _FICLONE, src.fileno())
        shutil.copystat(source, destination, follow_symlinks=False)
        return True
    except OSError:
        if destination.exists() or destination.is_symlink():
            destination.unlink()
        return False


def _pair() -> tuple[Path, Path] | None:
    return getattr(_active, "pair", None)


def _under(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root)
        return True
    except (OSError, ValueError):
        return False


def copy_up(path: Path) -> None:
    """Replace a shared workspace file with a private copy before it is written."""
    pair = _pair()
    if pair is None or getattr(_active, "busy", False):
        return
    workspace, _install = pair
    try:
        resolved = path if path.is_absolute() else Path.cwd() / path
    except OSError:
        return
    if not _under(resolved, workspace):
        return
    try:
        status = resolved.lstat()
    except OSError:
        return
    if not resolved.is_file() or resolved.is_symlink() or status.st_nlink < 2:
        return
    _active.busy = True
    scratch = resolved.with_name(f".cow-{resolved.name}")
    try:
        shutil.copy2(resolved, scratch, follow_symlinks=False)
        os.replace(scratch, resolved)
    finally:
        if scratch.exists():
            scratch.unlink(missing_ok=True)
        _active.busy = False


def _as_path(file: object) -> Path | None:
    if isinstance(file, int):
        return None
    try:
        return Path(os.fspath(file))
    except TypeError:
        return None


def _mode_writes(mode: object) -> bool:
    text = "r" if mode is None else str(mode)
    return any(flag in text for flag in "wax+")


def _guarded_open(file, mode="r", *args, **kwargs):
    path = _as_path(file)
    if path is not None and _mode_writes(mode):
        copy_up(path)
    return _orig_open(file, mode, *args, **kwargs)


def _guarded_io_open(file, mode="r", *args, **kwargs):
    path = _as_path(file)
    if path is not None and _mode_writes(mode):
        copy_up(path)
    return _orig_io_open(file, mode, *args, **kwargs)


def _guarded_os_open(path, flags, mode=0o777, *, dir_fd=None):
    target = _as_path(path)
    if target is not None and flags & _WRITE_FLAGS:
        copy_up(target)
    if dir_fd is None:
        return _orig_os_open(path, flags, mode)
    return _orig_os_open(path, flags, mode, dir_fd=dir_fd)


def _guarded_truncate(path, length):
    target = _as_path(path)
    if target is not None:
        copy_up(target)
    return _orig_truncate(path, length)


def _install_patches() -> None:
    global _patched
    builtins.open = _guarded_open
    io.open = _guarded_io_open
    os.open = _guarded_os_open
    os.truncate = _guarded_truncate
    _patched = True


def _remove_patches() -> None:
    global _patched
    builtins.open = _orig_open
    io.open = _orig_io_open
    os.open = _orig_os_open
    os.truncate = _orig_truncate
    _patched = False


@contextmanager
def isolated_writes(workspace: Path, install: Path) -> Iterator[None]:
    """Copy hardlinked workspace files up before a write so the install stays intact."""
    global _users
    previous = _pair()
    _active.pair = (Path(workspace).resolve(), Path(install).resolve())
    with _patch_lock:
        _users += 1
        if not _patched:
            _install_patches()
    try:
        yield
    finally:
        _active.pair = previous
        with _patch_lock:
            _users -= 1
            if _users <= 0:
                _users = 0
                if _patched:
                    _remove_patches()


def planning_root() -> Path:
    return settings_cache_dir() / "planning"


def settings_cache_dir() -> Path:
    from empireo_api.settings import settings

    return settings.cache_dir


def install_digest_of(install_path: Path) -> str | None:
    name = Path(install_path).name
    if len(name) == 64 and all(c in "0123456789abcdef" for c in name):
        return f"sha256:{name}"
    return None


def _inodes(path: Path) -> set[tuple[int, int]]:
    found: set[tuple[int, int]] = set()
    if not path.exists() or path.is_symlink():
        return found
    if path.is_file():
        status = path.stat()
        found.add((status.st_dev, status.st_ino))
        return found
    for child in path.rglob("*"):
        try:
            if child.is_symlink() or not child.is_file():
                continue
            status = child.stat()
        except OSError:
            continue
        found.add((status.st_dev, status.st_ino))
    return found


def workspace_extra_bytes(install_paths: list[Path]) -> int:
    """Bytes planning workspaces add beyond inodes the installs already hold."""
    root = planning_root()
    if root.is_symlink() or not root.is_dir():
        return 0
    seen: set[tuple[int, int]] = set()
    for path in install_paths:
        seen.update(_inodes(path))
    extra = 0
    for workspace in root.glob("empireo-plan-*"):
        if workspace.is_symlink() or not workspace.is_dir():
            continue
        for child in workspace.rglob("*"):
            try:
                if child.is_symlink() or not child.is_file():
                    continue
                status = child.stat()
            except OSError:
                continue
            inode = (status.st_dev, status.st_ino)
            if inode in seen:
                continue
            seen.add(inode)
            extra += status.st_size
    return extra


def planning_holds(manifest_digest: str) -> bool:
    """True when a live planning workspace was cloned from this install."""
    root = planning_root()
    if root.is_symlink() or not root.is_dir():
        return False
    for workspace in root.glob("empireo-plan-*"):
        marker = workspace / ".install"
        try:
            held = marker.is_file() and not marker.is_symlink()
            if held and marker.read_text(encoding="utf-8").strip() == manifest_digest:
                return True
        except OSError:
            continue
    return False
