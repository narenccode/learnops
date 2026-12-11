"""FR-V-12, OPS-02: two modules can use the adapter with their own setting names (a prefix)."""

from pathlib import Path

import pytest

from media_storage import messages
from media_storage.config import (
    StorageConfigError,
    StorageSettings,
    create_store,
    variable_names,
)
from media_storage.local import LocalStore

VIDEO_ENDINGS = (
    "STORAGE",
    "ROOT",
    "S3_ENDPOINT",
    "S3_BUCKET",
    "S3_REGION",
    "S3_ACCESS_KEY",
    "S3_SECRET_KEY",
)


def test_the_default_prefix_is_media_so_video_keeps_its_names() -> None:
    assert variable_names() == tuple(f"MEDIA_{ending}" for ending in VIDEO_ENDINGS)
    assert variable_names("MEDIA") == variable_names()


def test_another_prefix_gives_its_own_names() -> None:
    assert variable_names("STUDIO_MEDIA") == tuple(
        f"STUDIO_MEDIA_{ending}" for ending in VIDEO_ENDINGS
    )


def test_a_prefix_reads_only_its_own_variables(tmp_path: Path) -> None:
    env = {
        "MEDIA_ROOT": str(tmp_path / "video"),
        "STUDIO_MEDIA_ROOT": str(tmp_path / "studio"),
    }
    assert StorageSettings.from_env(env).root == str(tmp_path / "video")
    studio = StorageSettings.from_env(env, prefix="STUDIO_MEDIA")
    assert studio.root == str(tmp_path / "studio")


def test_a_prefix_without_its_variables_does_not_read_the_media_ones(
    tmp_path: Path,
) -> None:
    # Studio must not pick up Video's root or backend by accident.
    env = {"MEDIA_STORAGE": "s3", "MEDIA_ROOT": str(tmp_path)}
    settings = StorageSettings.from_env(env, prefix="STUDIO_MEDIA")
    assert settings.backend == "local"
    assert settings.root == "/srv/learnops-media"


def test_two_prefixes_give_two_independent_stores(tmp_path: Path) -> None:
    env = {
        "MEDIA_ROOT": str(tmp_path / "video"),
        "STUDIO_MEDIA_ROOT": str(tmp_path / "studio"),
    }
    video = create_store(StorageSettings.from_env(env))
    studio = create_store(StorageSettings.from_env(env, prefix="STUDIO_MEDIA"))
    assert isinstance(video, LocalStore) and isinstance(studio, LocalStore)
    video.put_bytes("a/one.txt", b"video")
    assert not studio.exists("a/one.txt")
    assert studio.list_keys("") == []


def test_an_error_names_the_prefixed_variable() -> None:
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env({"STUDIO_MEDIA_STORAGE": "ftp"}, prefix="STUDIO_MEDIA")
    assert "STUDIO_MEDIA_STORAGE" in str(error.value)
    assert "MEDIA_STORAGE" not in str(error.value).replace("STUDIO_MEDIA_STORAGE", "")


def test_a_missing_s3_setting_names_the_prefixed_variable() -> None:
    env = {"STUDIO_MEDIA_STORAGE": "s3", "STUDIO_MEDIA_S3_BUCKET": "learnops"}
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env(env, prefix="STUDIO_MEDIA")
    assert "STUDIO_MEDIA_S3_ACCESS_KEY" in str(error.value)


@pytest.mark.parametrize(
    "prefix", ["", "media", "MEDIA_", "_MEDIA", "ME DIA", "1MEDIA"]
)
def test_a_bad_prefix_is_refused(prefix: str) -> None:
    with pytest.raises(StorageConfigError):
        variable_names(prefix)
    with pytest.raises(StorageConfigError):
        StorageSettings.from_env({}, prefix=prefix)


def test_the_store_messages_do_not_name_one_modules_variables() -> None:
    # The stores do not know their prefix, so these two texts must fit every module.
    assert "MEDIA_" not in messages.LOCAL_FAILED
    assert "MEDIA_" not in messages.S3_FAILED
    assert "{error}" in messages.LOCAL_FAILED and "{code}" in messages.S3_FAILED


def test_the_studio_storage_prefix_works_with_its_own_root(tmp_path: Path) -> None:
    env = {
        "STUDIO_STORAGE_ROOT": str(tmp_path / "studio"),
        "MEDIA_ROOT": str(tmp_path / "video"),
    }
    settings = StorageSettings.from_env(env, prefix="STUDIO_STORAGE")
    assert settings.backend == "local"
    assert settings.root == str(tmp_path / "studio")
    assert "STUDIO_STORAGE_ROOT" in variable_names("STUDIO_STORAGE")
