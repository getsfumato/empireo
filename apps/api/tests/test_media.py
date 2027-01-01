"""GET /content must not re-hash a blob on every Range, 304, or object-storage response."""

from __future__ import annotations

import hashlib
import json
import os
import threading
from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import pytest
from boltzmann.store.oci_layout import OciLayoutStore
from empireo_api.brains.reader import media
from empireo_api.storage import LocalStorage


async def _body(response) -> bytes:
    if response.status_code == 304:
        return b""
    return b"".join([part async for part in response.body_iterator])


def _install_blob(tmp_path: Path, payload: bytes = b"%PDF-1.4 range-cache") -> str:
    layout = OciLayoutStore(tmp_path / "brain")
    return str(layout.put_bytes(payload))


def _count_hashes(monkeypatch) -> list[int]:
    calls = [0]
    real = hashlib.file_digest
    guard = threading.Lock()

    def counted(source, name):
        with guard:
            calls[0] += 1
        return real(source, name)

    monkeypatch.setattr(hashlib, "file_digest", counted)
    return calls


def _blob_file(tmp_path: Path, digest: str) -> Path:
    return tmp_path / "brain" / "blobs" / "sha256" / digest[7:]


@pytest.mark.asyncio
async def test_range_requests_hash_a_blob_at_most_once(tmp_path, monkeypatch):
    digest = _install_blob(tmp_path)
    hashes = _count_hashes(monkeypatch)
    for spec in ("bytes=0-3", "bytes=4-7", "bytes=8-", "bytes=-4"):
        response = media.stream_content(tmp_path, digest, False, spec, "application/pdf", "a.pdf", False)
        assert response.status_code == 206
        assert await _body(response)
    assert hashes[0] <= 1
    assert hashes[0] == 1


@pytest.mark.asyncio
async def test_revalidate_does_not_read_or_hash_the_blob(tmp_path, monkeypatch):
    digest = _install_blob(tmp_path)
    hashes = _count_hashes(monkeypatch)
    opened: list[str] = []
    real_open = Path.open

    def tracking_open(self, *args, **kwargs):
        opened.append(str(self))
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", tracking_open)
    response = media.stream_content(
        tmp_path, digest, False, None, "application/pdf", "a.pdf", False, revalidate=True
    )
    assert response.status_code == 304
    assert response.headers["etag"] == f'"{digest}"'
    assert hashes[0] == 0
    assert opened == []


@pytest.mark.asyncio
async def test_object_storage_does_not_hash_the_local_file(tmp_path, monkeypatch):
    payload = b"%PDF-1.4 remote"
    digest = _install_blob(tmp_path, payload)
    (tmp_path / "media.json").write_text(json.dumps({digest: "application/pdf"}))
    store = LocalStorage(tmp_path / "media")
    store.put("media/sha256/" + digest[7:], BytesIO(payload))
    spy = Mock(wraps=store)
    monkeypatch.setattr(media, "media_storage", lambda: spy)
    hashes = _count_hashes(monkeypatch)
    response = media.stream_content(tmp_path, digest, True, "bytes=1-3", "application/pdf", "a.pdf", False)
    assert response.status_code == 206
    assert await _body(response) == b"PDF"
    spy.open_range.assert_called_once_with("media/sha256/" + digest[7:], 1, 3)
    assert hashes[0] == 0


@pytest.mark.asyncio
async def test_object_storage_fallback_keeps_the_recorded_content_type(tmp_path, monkeypatch):
    payload = b"%PDF-1.4 fallback"
    digest = _install_blob(tmp_path, payload)
    (tmp_path / "media.json").write_text(json.dumps({digest: "application/pdf"}))
    store = LocalStorage(tmp_path / "media")
    monkeypatch.setattr(media, "media_storage", lambda: store)
    response = media.stream_content(tmp_path, digest, True, None, "application/octet-stream", "a.pdf", False)
    assert response.status_code == 200
    assert response.media_type == "application/pdf"
    assert response.headers["content-disposition"].startswith("inline")
    assert response.headers["content-security-policy"] == "default-src 'none'"
    assert await _body(response) == payload


@pytest.mark.asyncio
async def test_object_storage_uses_the_remote_size_when_the_local_file_is_truncated(tmp_path, monkeypatch):
    payload = b"%PDF-1.4 remote-bytes!!"
    digest = _install_blob(tmp_path, payload)
    (tmp_path / "media.json").write_text(json.dumps({digest: "application/pdf"}))
    store = LocalStorage(tmp_path / "media")
    store.put("media/sha256/" + digest[7:], BytesIO(payload))
    monkeypatch.setattr(media, "media_storage", lambda: store)
    truncated = payload[:20]
    assert len(truncated) < len(payload)
    _blob_file(tmp_path, digest).write_bytes(truncated)
    assert _blob_file(tmp_path, digest).stat().st_size == len(truncated)
    response = media.stream_content(tmp_path, digest, True, None, "application/octet-stream", "a.pdf", False)
    assert response.status_code == 200
    assert response.headers["content-length"] == str(len(payload))
    assert await _body(response) == payload


@pytest.mark.asyncio
async def test_replaced_blob_is_rejected_after_a_cached_verification(tmp_path):
    payload = b"%PDF-1.4 range-cache"
    digest = _install_blob(tmp_path, payload)
    first = media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)
    assert first.status_code == 206
    assert await _body(first) == b"%PDF"
    blob = _blob_file(tmp_path, digest)
    blob.write_bytes(b"corrupt")
    with pytest.raises(OSError, match="content digest mismatch"):
        media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)


@pytest.mark.asyncio
async def test_same_size_replacement_is_rejected_after_the_timestamp_advances(tmp_path):
    payload = b"%PDF-1.4 range-cache"
    digest = _install_blob(tmp_path, payload)
    first = media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)
    assert first.status_code == 206
    assert await _body(first) == b"%PDF"
    blob = _blob_file(tmp_path, digest)
    corrupt = b"XXXX-1.4 range-cache"
    assert len(corrupt) == len(payload)
    blob.write_bytes(corrupt)
    status = blob.stat()
    os.utime(blob, ns=(status.st_atime_ns, status.st_mtime_ns + 1_000_000_000))
    with pytest.raises(OSError, match="content digest mismatch"):
        media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)


@pytest.mark.asyncio
async def test_atomic_replacement_is_rejected_after_a_cached_verification(tmp_path):
    digest = _install_blob(tmp_path)
    first = media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)
    assert first.status_code == 206
    assert await _body(first) == b"%PDF"
    blob = _blob_file(tmp_path, digest)
    swap = blob.with_name(blob.name + ".swap")
    swap.write_bytes(b"replaced-bytes-not-the-original")
    swap.replace(blob)
    with pytest.raises(OSError, match="content digest mismatch"):
        media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)


def test_concurrent_first_reads_hash_a_blob_once(tmp_path, monkeypatch):
    digest = _install_blob(tmp_path)
    hashes = _count_hashes(monkeypatch)
    barrier = threading.Barrier(8)
    errors: list[BaseException] = []

    def read() -> None:
        try:
            barrier.wait()
            with media.verified_file(tmp_path, digest) as source:
                assert source.read() == b"%PDF-1.4 range-cache"
        except BaseException as exc:
            errors.append(exc)

    threads = [threading.Thread(target=read) for _ in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert hashes[0] == 1
