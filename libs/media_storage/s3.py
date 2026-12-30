"""The S3-compatible backend (PRD FR-V-12), through `boto3` (design Q12).

Tested against a fake client only: NOT VERIFIED against a real bucket until one exists in the lab.
Large files are streamed from and to disk by boto3's managed transfer (multipart), never read into
memory. A service's own error text is never repeated; only its short code is.
"""

import os
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from boto3.exceptions import Boto3Error  # type: ignore[import-untyped]  # boto3 ships no type information
from botocore.exceptions import BotoCoreError, ClientError  # type: ignore[import-untyped]  # boto3 ships no type information
from s3transfer import exceptions as s3transfer_errors  # type: ignore[import-untyped]  # boto3 ships no type information

from media_storage import messages
from media_storage.base import (
    DEFAULT_READ_LIMIT,
    NotFoundError,
    StorageError,
    check_key,
    check_prefix,
)

if TYPE_CHECKING:
    from media_storage.config import StorageSettings

NOT_FOUND_CODES = {"404", "NoSuchKey", "NotFound"}

# The managed transfer (upload_file, download_file, copy) raises its own types, which share no base
# class with ClientError or BotoCoreError. Their text holds paths, the bucket and the service's words.
TRANSFER_ERRORS = (
    Boto3Error,
    s3transfer_errors.RetriesExceededError,
    s3transfer_errors.S3CopyFailedError,
    s3transfer_errors.S3DownloadFailedError,
    s3transfer_errors.S3UploadFailedError,
)


def _code(error: ClientError) -> str:
    return str(error.response.get("Error", {}).get("Code", "unknown"))


def _fail(error: Exception) -> StorageError:
    code = _code(error) if isinstance(error, ClientError) else type(error).__name__
    return StorageError(messages.S3_FAILED.format(code=code))


class S3Store:
    def __init__(self, client: Any, bucket: str) -> None:  # noqa: ANN401 - boto3 clients are untyped
        self._client = client
        self._bucket = bucket

    def presign(self, key: str, ttl_seconds: int) -> str:
        """A read address for one object that stops working after ``ttl_seconds``. No request is made."""
        check_key(key)
        try:
            url = self._client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=ttl_seconds,
            )
        except (BotoCoreError, ClientError, Boto3Error) as error:
            raise _fail(error) from None
        return str(url)

    def _size(self, key: str) -> int:
        """The size of a key; NotFoundError if it does not exist."""
        try:
            head = self._client.head_object(Bucket=self._bucket, Key=key)
        except ClientError as error:
            if _code(error) in NOT_FOUND_CODES:
                raise NotFoundError(messages.NOT_FOUND) from None
            raise _fail(error) from None
        except BotoCoreError as error:
            raise _fail(error) from None
        return int(head["ContentLength"])

    def put_bytes(self, key: str, data: bytes) -> None:
        check_key(key)
        try:
            self._client.put_object(Bucket=self._bucket, Key=key, Body=data)
        except (ClientError, BotoCoreError) as error:
            raise _fail(error) from None

    def put_file(self, key: str, source: Path) -> None:
        check_key(key)
        try:
            self._client.upload_file(Filename=str(source), Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError, OSError, *TRANSFER_ERRORS) as error:
            raise _fail(error) from None

    def read_bytes(self, key: str, max_bytes: int = DEFAULT_READ_LIMIT) -> bytes:
        check_key(key)
        if self._size(key) > max_bytes:
            raise StorageError(messages.TOO_BIG_FOR_MEMORY.format(limit=max_bytes))
        try:
            body = self._client.get_object(Bucket=self._bucket, Key=key)["Body"]
            return bytes(body.read())
        except ClientError as error:
            if _code(error) in NOT_FOUND_CODES:
                raise NotFoundError(messages.NOT_FOUND) from None
            raise _fail(error) from None
        except BotoCoreError as error:
            raise _fail(error) from None

    def read_head(self, key: str, length: int) -> bytes:
        check_key(key)
        length = max(length, 0)
        if length == 0:
            self._size(key)  # NotFoundError for a missing key
            return b""
        try:
            body = self._client.get_object(
                Bucket=self._bucket, Key=key, Range=f"bytes=0-{length - 1}"
            )["Body"]
            return bytes(body.read(length))
        except ClientError as error:
            if _code(error) in NOT_FOUND_CODES:
                raise NotFoundError(messages.NOT_FOUND) from None
            if _code(error) == "InvalidRange":  # an empty object has no first byte
                return b""
            raise _fail(error) from None
        except BotoCoreError as error:
            raise _fail(error) from None

    def get_file(self, key: str, destination: Path) -> None:
        check_key(key)
        self._size(key)  # NotFoundError before anything is created
        destination = Path(destination)
        temp = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.part")
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            self._client.download_file(Bucket=self._bucket, Key=key, Filename=str(temp))
            os.replace(temp, destination)
        except ClientError as error:
            if _code(error) in NOT_FOUND_CODES:
                raise NotFoundError(messages.NOT_FOUND) from None
            raise _fail(error) from None
        except (BotoCoreError, OSError, *TRANSFER_ERRORS) as error:
            raise _fail(error) from None
        finally:
            temp.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        check_key(key)
        try:
            self._size(key)
        except NotFoundError:
            return False
        return True

    def delete(self, key: str) -> None:
        check_key(key)
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except (ClientError, BotoCoreError) as error:
            raise _fail(error) from None

    def move(self, source_key: str, destination_key: str) -> None:
        # Not atomic: S3 has no rename. The source is deleted only after the copy succeeded, so a
        # failure leaves the source in place (and at worst a copy at the destination).
        check_key(source_key)
        check_key(destination_key)
        self._size(source_key)
        try:
            self._client.copy(
                CopySource={"Bucket": self._bucket, "Key": source_key},
                Bucket=self._bucket,
                Key=destination_key,
            )
        except (ClientError, BotoCoreError, *TRANSFER_ERRORS) as error:
            raise _fail(error) from None
        self.delete(source_key)

    def list_keys(self, prefix: str = "") -> list[str]:
        check_prefix(prefix)
        wanted = (
            f"{prefix}/" if prefix else ""
        )  # whole path parts only: 'a' must not match 'ab/x'
        keys: list[str] = []
        token: str | None = None
        try:
            while True:
                arguments: dict[str, Any] = {"Bucket": self._bucket, "Prefix": wanted}
                if token:
                    arguments["ContinuationToken"] = token
                page = self._client.list_objects_v2(**arguments)
                keys.extend(item["Key"] for item in page.get("Contents", []))
                if not page.get("IsTruncated"):
                    break
                token = page["NextContinuationToken"]
        except (ClientError, BotoCoreError) as error:
            raise _fail(error) from None
        return sorted(keys)


def create_s3_client(
    settings: "StorageSettings", *, signature_version: str | None = None
) -> Any:  # noqa: ANN401
    """A real boto3 client for an S3-compatible service. It makes no network call until it is used."""
    import boto3  # type: ignore[import-untyped]  # boto3 ships no type information
    from botocore.config import Config  # type: ignore[import-untyped]  # boto3 ships no type information

    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint or None,
        region_name=settings.region,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        # Path-style: S3-compatible servers often have no wildcard DNS for bucket names.
        config=Config(
            s3={"addressing_style": "path"}, signature_version=signature_version
        ),
    )
