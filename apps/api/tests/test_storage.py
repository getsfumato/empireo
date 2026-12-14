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
