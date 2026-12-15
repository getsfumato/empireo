"""Verified, install-scoped content. A shared object's existence never grants access."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator
from pathlib import Path
from typing import Any, BinaryIO

from boltzmann.identity.digest import OciDigest
from boltzmann.store.oci_layout import OciLayoutStore
from fastapi import HTTPException
from starlette.responses import StreamingResponse

from empireo_api.storage import CHUNK, MediaStorage, ReadStream, media_storage

MAGIC = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "audio/mpeg": (b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"),
    "audio/flac": (b"fLaC",),
    "audio/ogg": (b"OggS",),
}


def verified_file(root: Path, digest: str) -> BinaryIO:
    layout = OciLayoutStore(root / "brain", create=False)
    identity = OciDigest.parse(digest)
    if not layout.is_resolvable(identity):
        raise FileNotFoundError(digest)
    source = (layout.blobs_dir / identity.hex).open("rb")
    try:
        if hashlib.file_digest(source, "sha256").hexdigest() != identity.hex:
            raise OSError("content digest mismatch")
        source.seek(0)
        return source
    except BaseException:
        source.close()
        raise


def copy_media(service: Any, root: Path, store: MediaStorage) -> None:
    copied = {}
    offset = 0
    while True:
        page = service.blocks("canonical", offset=offset, limit=500)
        for row in page["rows"]:
            kind, digest = row.get("media_type"), row.get("blob")
            if kind not in MAGIC or not digest or digest in copied:
                continue
            with verified_file(root, digest) as source:
                if not source.read(16).startswith(MAGIC[kind]):
                    continue
                source.seek(0)
                store.put("media/sha256/" + digest[7:], source)
                copied[digest] = kind
        offset += len(page["rows"])
        if not page["truncated"] or not page["rows"]:
            break
    (root / "media.json").write_text(json.dumps(copied))


def window(header: str | None, size: int) -> tuple[int, int]:
    if header is None:
        return 0, size
    match = re.fullmatch(r"bytes=([0-9]{0,19})-([0-9]{0,19})", header.strip())
    if match and any(match.groups()):
        left, right = match.groups()
        start = int(left) if left else max(0, size - int(right))
        stop = min(size, int(right) + 1) if left and right else size
        if start < stop:
            return start, stop
    raise HTTPException(416, headers={"Content-Range": f"bytes */{size}"})


def chunks(stream: ReadStream, remaining: int) -> Iterator[bytes]:
    try:
        while remaining:
            part = stream.read(min(remaining, CHUNK))
            if not part:
                raise OSError("truncated content")
            remaining -= len(part)
            yield part
    finally:
        stream.close()


def stream_content(
    root: Path, digest: str, hosted: bool, header: str | None, kind: str, filename: str, download: bool
) -> StreamingResponse:
    metadata = root / "media.json"
    known = json.loads(metadata.read_text()).get(digest) if hosted and metadata.exists() else None
    source = verified_file(root, digest)
    reader: ReadStream = source
    try:
        size = source.seek(0, 2)
        start, stop = window(header, size)
        source.seek(start)
        if known and size:
            try:
                source_remote = media_storage().open_range("media/sha256/" + digest[7:], start, stop - start)
            except OSError:
                pass  # Verified install remains usable during a backend migration.
            else:
                source.close()
                reader = source_remote
            kind = known
        inline = not download and (kind in MAGIC or (kind in ("text/plain", "application/json") and size <= 512 * 1024))
        headers = {
            "Content-Disposition": f'{"inline" if inline else "attachment"}; filename="{filename}"',
            "Content-Length": str(stop - start),
            "Accept-Ranges": "bytes",
            "ETag": f'"{digest}"',
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "default-src 'none'; sandbox",
            "Cache-Control": "private, max-age=3600",
        }
        if header:
            headers["Content-Range"] = f"bytes {start}-{stop - 1}/{size}"
        return StreamingResponse(
            chunks(reader, stop - start), status_code=206 if header else 200, media_type=kind, headers=headers
        )
    except BaseException:
        reader.close()
        raise
