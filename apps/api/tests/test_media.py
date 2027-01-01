"""GET /content must not re-hash a blob on every Range, 304, or object-storage response."""

from __future__ import annotations

import hashlib
import json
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

    def counted(source, name):
        calls[0] += 1
        return real(source, name)

    monkeypatch.setattr(hashlib, "file_digest", counted)
    return calls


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
async def test_replaced_blob_is_rejected_after_a_cached_verification(tmp_path):
    digest = _install_blob(tmp_path)
    first = media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)
    assert first.status_code == 206
    assert await _body(first) == b"%PDF"
    blob = tmp_path / "brain" / "blobs" / "sha256" / digest[7:]
    blob.write_bytes(b"corrupt")
    with pytest.raises(OSError, match="content digest mismatch"):
        media.stream_content(tmp_path, digest, False, "bytes=0-3", "application/pdf", "a.pdf", False)
