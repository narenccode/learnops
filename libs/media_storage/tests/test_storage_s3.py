"""FR-V-12: what is specific to the S3-compatible backend. The client is a fake: NOT VERIFIED on a real bucket."""

import traceback
from pathlib import Path

import pytest
from boto3 import exceptions as boto3_errors  # type: ignore[import-untyped]  # boto3 ships no type information
from botocore.exceptions import ClientError  # type: ignore[import-untyped]  # boto3 ships no type information
from s3transfer import exceptions as s3transfer_errors  # type: ignore[import-untyped]  # boto3 ships no type information
from .fake_s3 import FakeS3Client

from media_storage.base import StorageError
from media_storage.config import StorageSettings
from media_storage.s3 import S3Store, create_s3_client


def test_a_large_file_goes_through_the_streaming_upload(tmp_path: Path) -> None:
    client = FakeS3Client()
    source = tmp_path / "big.bin"
    source.write_bytes(b"x" * 1000)
    S3Store(client, "test-bucket").put_file("a/big.bin", source)
    # upload_file streams from disk (multipart for big files); put_object would read it all into memory.
    assert "upload_file" in client.calls
    assert "put_object" not in client.calls


def test_a_move_is_a_copy_then_a_delete() -> None:
    client = FakeS3Client()
    store = S3Store(client, "test-bucket")
    store.put_bytes("a/one", b"1")
    client.calls.clear()
    store.move("a/one", "b/two")
    assert client.calls.index("copy") < client.calls.index("delete_object")


def test_a_failed_copy_does_not_delete_the_source() -> None:
    class Failing(FakeS3Client):
        def copy(self, CopySource: dict[str, str], Bucket: str, Key: str) -> None:
            raise ClientError({"Error": {"Code": "InternalError"}}, "CopyObject")

    client = Failing()
    store = S3Store(client, "test-bucket")
    store.put_bytes("a/one", b"1")
    with pytest.raises(StorageError):
        store.move("a/one", "b/two")
    assert store.read_bytes("a/one") == b"1"


def test_a_service_error_is_a_storage_error_named_by_its_code_not_its_text() -> None:
    class Denied(FakeS3Client):
        def head_object(self, Bucket: str, Key: str) -> dict[str, object]:
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "key AKIA-secret-1 bad"}},
                "HeadObject",
            )

    with pytest.raises(StorageError) as error:
        S3Store(Denied(), "test-bucket").exists("a/b")
    assert "AccessDenied" in str(error.value)
    assert "AKIA-secret-1" not in str(error.value)


def test_a_missing_key_is_not_an_error_for_exists() -> None:
    assert S3Store(FakeS3Client(), "test-bucket").exists("a/none") is False


def test_a_long_listing_is_read_page_by_page() -> None:
    client = FakeS3Client(page_size=2)
    store = S3Store(client, "test-bucket")
    for number in range(5):
        store.put_bytes(f"a/{number}", b"1")
    assert store.list_keys("a") == [f"a/{n}" for n in range(5)]
    assert client.calls.count("list_objects_v2") == 3


def test_the_real_client_is_built_for_an_s3_compatible_endpoint_without_network() -> (
    None
):
    settings = StorageSettings.from_env(
        {
            "MEDIA_STORAGE": "s3",
            "MEDIA_S3_ENDPOINT": "http://minio.lab.invalid:9000",
            "MEDIA_S3_BUCKET": "learnops",
            "MEDIA_S3_ACCESS_KEY": "test-access",
            "MEDIA_S3_SECRET_KEY": "test-secret",
        }
    )
    client = create_s3_client(settings)
    assert client.meta.endpoint_url == "http://minio.lab.invalid:9000"
    assert client.meta.region_name == "us-east-1"
    # Path-style addressing: S3-compatible servers often have no wildcard DNS for bucket names.
    assert client.meta.config.s3["addressing_style"] == "path"


# boto3's managed transfer has its own exception types, which share no base class with ClientError or
# BotoCoreError (review of #307). Their text holds the local path, the bucket and the service's words.
LEAKY = "Failed to upload C:/secret/place/video.mp4 to private-bucket/key: AccessDenied for AKIAEXAMPLE"

TRANSFER_ERRORS = [
    boto3_errors.S3UploadFailedError(LEAKY),
    boto3_errors.S3TransferFailedError(LEAKY),
    boto3_errors.RetriesExceededError(OSError(LEAKY)),
    s3transfer_errors.S3UploadFailedError(LEAKY),
    s3transfer_errors.S3DownloadFailedError(LEAKY),
    s3transfer_errors.S3CopyFailedError(LEAKY),
    s3transfer_errors.RetriesExceededError(OSError(LEAKY)),
]


def _assert_safe(error: StorageError) -> None:
    shown = "".join(traceback.format_exception(error))
    for secret in ("private-bucket", "AKIAEXAMPLE", "secret/place", "AccessDenied"):
        assert secret not in shown


@pytest.mark.parametrize(
    "raised", TRANSFER_ERRORS, ids=lambda e: type(e).__module__ + "." + type(e).__name__
)
def test_a_failed_managed_upload_is_a_safe_storage_error(
    tmp_path: Path, raised: Exception
) -> None:
    class Broken(FakeS3Client):
        def upload_file(self, Filename: str, Bucket: str, Key: str) -> None:
            raise raised

    source = tmp_path / "video.mp4"
    source.write_bytes(b"x")
    with pytest.raises(StorageError) as error:
        S3Store(Broken(), "test-bucket").put_file("a/video.mp4", source)
    _assert_safe(error.value)


@pytest.mark.parametrize(
    "raised", TRANSFER_ERRORS, ids=lambda e: type(e).__module__ + "." + type(e).__name__
)
def test_a_failed_managed_download_is_a_safe_storage_error_and_leaves_no_file(
    tmp_path: Path, raised: Exception
) -> None:
    class Broken(FakeS3Client):
        def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
            Path(Filename).write_bytes(b"half")
            raise raised

    client = Broken()
    client.objects["a/video.mp4"] = b"x"
    with pytest.raises(StorageError) as error:
        S3Store(client, "test-bucket").get_file("a/video.mp4", tmp_path / "out.mp4")
    _assert_safe(error.value)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "raised", TRANSFER_ERRORS, ids=lambda e: type(e).__module__ + "." + type(e).__name__
)
def test_a_failed_managed_copy_is_a_safe_storage_error_and_keeps_the_source(
    raised: Exception,
) -> None:
    class Broken(FakeS3Client):
        def copy(self, CopySource: dict[str, str], Bucket: str, Key: str) -> None:
            raise raised

    client = Broken()
    client.objects["a/one"] = b"x"
    with pytest.raises(StorageError) as error:
        S3Store(client, "test-bucket").move("a/one", "a/two")
    _assert_safe(error.value)
    assert client.objects == {"a/one": b"x"}
