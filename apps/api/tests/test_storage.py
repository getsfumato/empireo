from io import BytesIO
from unittest.mock import Mock

import boto3
import pytest
from boltzmann.store.oci_layout import OciLayoutStore
from empireo_api.brains.reader.media import chunks, copy_media
from empireo_api.storage import LocalStorage, S3CompatibleStorage
from moto import mock_aws


@pytest.fixture(params=["local", "s3"])
def backend(request, tmp_path):
    if request.param == "local":
        yield LocalStorage(tmp_path / "media")
    else:
        with mock_aws():
            client = boto3.client("s3", region_name="us-east-1")
            client.create_bucket(Bucket="media-test")
            yield S3CompatibleStorage(client, "media-test")


def test_contract(backend):
    key = "media/sha256/test"
    with pytest.raises(ValueError):
        backend.put("../outside", BytesIO(b"bad"))
    backend.put(key, BytesIO(b"abcdef"))
    assert backend.size(key) == 6
    assert b"".join(chunks(backend.open_range(key, 1, 3), 3)) == b"bcd"
    backend.delete(key)
    with pytest.raises(FileNotFoundError):
        backend.size(key)


def test_copy_verified_only(backend, tmp_path):
    layout = OciLayoutStore(tmp_path / "brain")
    pdf = str(layout.put_bytes(b"%PDF-1.4"))
    wrong = str(layout.put_bytes(b"<html>"))
    service = Mock()
    service.blocks.return_value = {
        "rows": [{"blob": v, "media_type": "application/pdf"} for v in (pdf, wrong)],
        "truncated": False,
    }
    copy_media(service, tmp_path, backend)
    assert backend.size("media/sha256/" + pdf[7:]) == 8
    with pytest.raises(FileNotFoundError):
        backend.size("media/sha256/" + wrong[7:])


def test_range_cannot_read_past_end(backend):
    backend.put("sample", BytesIO(b"012345"))
    stream = backend.open_range("sample", 1, 3)
    try:
        assert stream.read(1) == b"1"
        assert stream.read() == b"23"
        assert stream.read(100) == b""
    finally:
        stream.close()
    for args in ((-1, 1), (0, 0), (0, -1)):
        with pytest.raises(ValueError):
            backend.open_range("sample", *args)


@pytest.mark.asyncio
async def test_migrated_media_and_local_fallback(backend, tmp_path, monkeypatch):
    from empireo_api.brains.reader import media

    layout = OciLayoutStore(tmp_path / "brain")
    payload = b"%PDF-1.4 test"
    digest = str(layout.put_bytes(payload))
    key = "media/sha256/" + digest[7:]
    service = Mock()
    service.blocks.return_value = {
        "rows": [{"blob": digest, "media_type": "application/pdf"}],
        "truncated": False,
    }
    local = LocalStorage(tmp_path / "original")
    copy_media(service, tmp_path, local)
    backend.put(key, BytesIO(b"".join(chunks(local.open_range(key, 0, len(payload)), len(payload)))))
    local.delete(key)
    spy = Mock(wraps=backend)
    monkeypatch.setattr(media, "media_storage", lambda: spy)
    for hosted in (False, True, True):
        response = media.stream_content(tmp_path, digest, hosted, "bytes=1-3", "application/pdf", "a.pdf", False)
        assert response.status_code == 206
        assert response.headers["etag"] == f'"{digest}"'
        assert b"".join([part async for part in response.body_iterator]) == b"PDF"
        if hosted:
            spy.open_range.assert_called_once_with(key, 1, 3)
            backend.delete(key)
            spy.reset_mock()
        else:
            spy.open_range.assert_not_called()
