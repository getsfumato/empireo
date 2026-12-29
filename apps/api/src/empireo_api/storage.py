"""Private object storage. The SDK is confined to the S3 adapter."""

from __future__ import annotations

import os
import re
import shutil
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, BinaryIO, Protocol
from urllib.parse import urlsplit

from empireo_api.settings import settings

CHUNK = 256 * 1024


class ObjectStorage(Protocol):
    def put(self, key: str, source: BinaryIO) -> None: ...
    def size(self, key: str) -> int: ...
    def delete(self, key: str) -> None: ...


class ReadStream(Protocol):
    def read(self, size: int = -1, /) -> bytes: ...
    def close(self) -> None: ...


class _Window:
    def __init__(self, source: ReadStream, length: int):
        self.source = source
        self.remaining = length

    def read(self, size: int = -1) -> bytes:
        limit = self.remaining if size < 0 else min(size, self.remaining)
        if not limit:
            return b""
        data = self.source.read(limit)
        self.remaining -= len(data)
        return data

    def close(self) -> None:
        self.source.close()


def validate_range(offset: int, length: int) -> None:
    if offset < 0 or length <= 0:
        raise ValueError("invalid byte range")


class RangeReadable(Protocol):
    def open_range(self, key: str, offset: int, length: int) -> ReadStream: ...


class MediaStorage(ObjectStorage, RangeReadable, Protocol):
    pass


def checked(key: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]+(?:/[A-Za-z0-9_-]+)*", key):
        raise ValueError("invalid storage key")
    return key


class LocalStorage:
    def __init__(self, root: Path):
        self.root = root

    def put(self, key: str, source: BinaryIO) -> None:
        path = self.root / checked(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            try:
                shutil.copyfileobj(source, tmp, CHUNK)
                tmp.close()
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)

    def size(self, key: str) -> int:
        return (self.root / checked(key)).stat().st_size

    def open_range(self, key: str, offset: int, length: int) -> ReadStream:
        validate_range(offset, length)
        source = (self.root / checked(key)).open("rb")
        try:
            source.seek(offset)
            return _Window(source, length)
        except BaseException:
            source.close()
            raise

    def delete(self, key: str) -> None:
        (self.root / checked(key)).unlink(missing_ok=True)


class S3CompatibleStorage:
    def __init__(self, client: Any, bucket: str):
        self.client = client
        self.bucket = bucket

    def _call(self, operation: str, key: str, **kwargs: Any) -> Any:
        from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]

        try:
            return getattr(self.client, operation)(Bucket=self.bucket, Key=checked(key), **kwargs)
        except ClientError as exc:
            if exc.response["Error"]["Code"] in ("404", "NoSuchKey"):
                raise FileNotFoundError(key) from exc
            raise OSError("object storage request failed") from exc
        except BotoCoreError as exc:
            raise OSError("object storage unavailable") from exc

    def put(self, key: str, source: BinaryIO) -> None:
        self._call("put_object", key, Body=source)

    def size(self, key: str) -> int:
        return int(self._call("head_object", key)["ContentLength"])

    def open_range(self, key: str, offset: int, length: int) -> ReadStream:
        validate_range(offset, length)
        response = self._call("get_object", key, Range=f"bytes={offset}-{offset + length - 1}")
        body = response["Body"]
        if not response.get("ContentRange", "").startswith(f"bytes {offset}-"):
            body.close()
            raise OSError("storage did not honor the requested range")
        return _Window(body, length)

    def delete(self, key: str) -> None:
        self._call("delete_object", key)


@lru_cache
def media_storage() -> MediaStorage:
    if settings.media_backend == "local":
        return LocalStorage(settings.media_dir)
    import boto3  # type: ignore[import-untyped]

    if not settings.media_bucket or not settings.media_endpoint:
        raise ValueError("S3 media storage requires an endpoint and bucket")
    client = boto3.client(
        "s3",
        endpoint_url=settings.media_endpoint,
        region_name=settings.media_region,
        aws_access_key_id=settings.media_access_key,
        aws_secret_access_key=settings.media_secret_key,
    )
    return S3CompatibleStorage(client, settings.media_bucket)


def staging_endpoint_allowed(endpoint: str) -> bool:
    try:
        url = urlsplit(endpoint)
        if not url.hostname or url.username is not None or url.query or url.fragment:
            return False
        return url.scheme == "https" or (
            url.scheme == "http" and url.netloc in {f"127.0.0.1:{url.port}", f"[::1]:{url.port}"}
        )
    except ValueError:
        return False


def put_draft(key: str, data: bytes, checksum: str, media_type: str) -> None:
    """Use the deployment's S3 credentials, scoped to create-only staging writes."""
    import boto3  # type: ignore[import-untyped]
    from botocore.exceptions import BotoCoreError  # type: ignore[import-untyped]

    if not staging_endpoint_allowed(settings.draft_upload_endpoint):
        raise OSError("invalid staging endpoint")
    if not settings.draft_upload_access_key or not settings.draft_upload_secret_key:
        raise OSError("missing staging credentials")
    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.draft_upload_endpoint,
            region_name=settings.media_region,
            aws_access_key_id=settings.draft_upload_access_key,
            aws_secret_access_key=settings.draft_upload_secret_key,
        )
        S3CompatibleStorage(client, settings.draft_source_bucket)._call(
            "put_object", key, Body=data, ContentType=media_type, IfNoneMatch="*", ChecksumSHA256=checksum
        )
    except BotoCoreError as exc:
        raise OSError("staging unavailable") from exc
