"""FR-V-12, EXT-04, OPS-02: the backend is chosen by configuration; secrets stay out of every printout."""

from pathlib import Path

import pytest
from fake_s3 import FakeS3Client  # noqa: F401  (keeps the test folder on the path)

from video.storage.config import StorageConfigError, StorageSettings, create_store
from video.storage.local import LocalStore
from video.storage.s3 import S3Store

S3_ENV = {
    "MEDIA_STORAGE": "s3",
    "MEDIA_S3_ENDPOINT": "https://s3.lab.invalid",
    "MEDIA_S3_BUCKET": "learnops",
    "MEDIA_S3_ACCESS_KEY": "test-access-key-1",
    "MEDIA_S3_SECRET_KEY": "test-secret-key-2",
}


def test_local_is_the_default_with_the_documented_root() -> None:
    settings = StorageSettings.from_env({})
    assert settings.backend == "local"
    assert settings.root == "/srv/learnops-media"


def test_the_local_backend_is_chosen_by_configuration(tmp_path: Path) -> None:
    store = create_store(
        StorageSettings.from_env(
            {"MEDIA_STORAGE": "local", "MEDIA_ROOT": str(tmp_path)}
        )
    )
    assert isinstance(store, LocalStore)


def test_the_s3_backend_is_chosen_by_configuration() -> None:
    store = create_store(StorageSettings.from_env(S3_ENV))
    assert isinstance(store, S3Store)


def test_the_region_defaults_and_can_be_set() -> None:
    assert StorageSettings.from_env(S3_ENV).region == "us-east-1"
    assert (
        StorageSettings.from_env({**S3_ENV, "MEDIA_S3_REGION": "eu-west-1"}).region
        == "eu-west-1"
    )


@pytest.mark.parametrize(
    ("env", "name"),
    [
        ({"MEDIA_STORAGE": "ftp"}, "MEDIA_STORAGE"),
        ({"MEDIA_STORAGE": "local", "MEDIA_ROOT": "  "}, "MEDIA_ROOT"),
        ({**S3_ENV, "MEDIA_S3_BUCKET": ""}, "MEDIA_S3_BUCKET"),
        ({**S3_ENV, "MEDIA_S3_ACCESS_KEY": ""}, "MEDIA_S3_ACCESS_KEY"),
        ({**S3_ENV, "MEDIA_S3_SECRET_KEY": ""}, "MEDIA_S3_SECRET_KEY"),
        ({**S3_ENV, "MEDIA_S3_SECRET_KEY": "CHANGE_ME"}, "MEDIA_S3_SECRET_KEY"),
        ({**S3_ENV, "MEDIA_S3_ENDPOINT": "ftp://x"}, "MEDIA_S3_ENDPOINT"),
        (
            {**S3_ENV, "MEDIA_S3_ENDPOINT": "https://user:pw@x.invalid"},
            "MEDIA_S3_ENDPOINT",
        ),
    ],
)
def test_a_bad_setting_is_refused_and_the_message_names_the_variable(
    env: dict[str, str], name: str
) -> None:
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env(env)
    assert name in str(error.value)
    assert "Set" in str(error.value)  # says what to do next (PRD UI-05)


def test_a_secret_never_appears_in_an_error_message() -> None:
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env(
            {**S3_ENV, "MEDIA_S3_ENDPOINT": "https://user:pw-secret@x.invalid"}
        )
    assert "pw-secret" not in str(error.value)


def test_secrets_stay_out_of_repr_and_str() -> None:
    settings = StorageSettings.from_env(S3_ENV)
    for text in (repr(settings), str(settings)):
        assert "test-access-key-1" not in text
        assert "test-secret-key-2" not in text


def test_the_s3_settings_are_ignored_by_the_local_backend(tmp_path: Path) -> None:
    # A shared .env may hold the S3 values while the local backend is selected.
    settings = StorageSettings.from_env(
        {
            **S3_ENV,
            "MEDIA_STORAGE": "local",
            "MEDIA_ROOT": str(tmp_path),
            "MEDIA_S3_BUCKET": "",
        }
    )
    assert settings.backend == "local"
