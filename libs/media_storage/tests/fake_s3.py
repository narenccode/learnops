"""An in-memory stand-in for the part of the boto3 S3 client that the Video storage adapter uses.

It is a FAKE: it proves the adapter calls the client correctly and handles its answers, not that a
real bucket behaves the same (listing order, eventual consistency, size limits and permissions are
not modelled). Results from it are NOT VERIFIED against a real S3-compatible service (FR-V-12).

Method and argument names are the real boto3 ones, so a wrong call fails here with a TypeError.
"""

import io
from pathlib import Path
from typing import Any

from botocore.exceptions import ClientError  # type: ignore[import-untyped]  # boto3 ships no type information


def _missing(operation: str) -> ClientError:
    return ClientError({"Error": {"Code": "404", "Message": "Not Found"}}, operation)


class FakeS3Client:
    def __init__(self, bucket: str = "test-bucket", page_size: int = 1000) -> None:
        self.bucket = bucket
        self.page_size = page_size
        self.objects: dict[str, bytes] = {}
        self.calls: list[str] = []

    def _check_bucket(self, name: str) -> None:
        if name != self.bucket:
            raise ClientError({"Error": {"Code": "NoSuchBucket"}}, "Operation")

    def upload_file(self, Filename: str, Bucket: str, Key: str) -> None:
        self.calls.append("upload_file")
        self._check_bucket(Bucket)
        self.objects[Key] = Path(Filename).read_bytes()

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        self.calls.append("download_file")
        self._check_bucket(Bucket)
        if Key not in self.objects:
            raise _missing("HeadObject")
        Path(Filename).write_bytes(self.objects[Key])

    def put_object(self, Bucket: str, Key: str, Body: bytes) -> dict[str, Any]:
        self.calls.append("put_object")
        self._check_bucket(Bucket)
        self.objects[Key] = bytes(Body)
        return {}

    def get_object(
        self, Bucket: str, Key: str, Range: str | None = None
    ) -> dict[str, Any]:
        self.calls.append("get_object")
        self._check_bucket(Bucket)
        if Key not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        return {"Body": io.BytesIO(self.objects[Key])}

    def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        self.calls.append("head_object")
        self._check_bucket(Bucket)
        if Key not in self.objects:
            raise _missing("HeadObject")
        return {"ContentLength": len(self.objects[Key])}

    def delete_object(self, Bucket: str, Key: str) -> dict[str, Any]:
        self.calls.append("delete_object")
        self._check_bucket(Bucket)
        self.objects.pop(Key, None)  # like S3, deleting a missing key is not an error
        return {}

    def copy(self, CopySource: dict[str, str], Bucket: str, Key: str) -> None:
        self.calls.append("copy")
        self._check_bucket(Bucket)
        self._check_bucket(CopySource["Bucket"])
        if CopySource["Key"] not in self.objects:
            raise _missing("HeadObject")
        self.objects[Key] = self.objects[CopySource["Key"]]

    def list_objects_v2(
        self, Bucket: str, Prefix: str = "", ContinuationToken: str | None = None
    ) -> dict[str, Any]:
        self.calls.append("list_objects_v2")
        self._check_bucket(Bucket)
        keys = sorted(k for k in self.objects if k.startswith(Prefix))
        start = int(ContinuationToken) if ContinuationToken else 0
        page = keys[start : start + self.page_size]
        more = start + self.page_size < len(keys)
        result: dict[str, Any] = {
            "Contents": [{"Key": k, "Size": len(self.objects[k])} for k in page],
            "IsTruncated": more,
        }
        if more:
            result["NextContinuationToken"] = str(start + self.page_size)
        return result
