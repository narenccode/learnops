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
    assert variable_names("STUDIO_STORAGE") == tuple(
        f"STUDIO_STORAGE_{ending}" for ending in VIDEO_ENDINGS
    )


def test_a_prefix_reads_only_its_own_variables(tmp_path: Path) -> None:
    env = {
        "MEDIA_ROOT": str(tmp_path / "video"),
        "STUDIO_STORAGE_ROOT": str(tmp_path / "studio"),
    }
    assert StorageSettings.from_env(env).root == str(tmp_path / "video")
    studio = StorageSettings.from_env(env, prefix="STUDIO_STORAGE")
    assert studio.root == str(tmp_path / "studio")


def test_a_prefix_does_not_read_the_media_variables(tmp_path: Path) -> None:
    # Studio must not pick up Video's root or backend by accident.
    env = {"MEDIA_STORAGE": "s3", "MEDIA_ROOT": str(tmp_path)}
    settings = StorageSettings.from_env(
        {**env, "STUDIO_STORAGE_ROOT": str(tmp_path / "studio")},
        prefix="STUDIO_STORAGE",
    )
    assert settings.backend == "local"
    assert settings.root == str(tmp_path / "studio")


def test_only_the_media_prefix_has_a_default_root() -> None:
    # Two modules on one host must never share a folder because a root was left unset.
    assert StorageSettings.from_env({}).root == "/srv/learnops-media"
    for prefix in ("STUDIO_STORAGE", "OTHER_MEDIA"):
        with pytest.raises(StorageConfigError) as error:
            StorageSettings.from_env({}, prefix=prefix)
        assert f"{prefix}_ROOT" in str(error.value)
        assert "Set" in str(error.value)  # says what to do next (PRD UI-05)


def test_a_blank_root_is_refused_for_every_prefix() -> None:
    with pytest.raises(StorageConfigError):
        StorageSettings.from_env({"STUDIO_STORAGE_ROOT": "  "}, prefix="STUDIO_STORAGE")


def test_another_prefix_with_s3_needs_no_root() -> None:
    env = {
        "STUDIO_STORAGE_STORAGE": "s3",
        "STUDIO_STORAGE_S3_BUCKET": "learnops",
        "STUDIO_STORAGE_S3_ACCESS_KEY": "test-access-key-1",
        "STUDIO_STORAGE_S3_SECRET_KEY": "test-secret-key-2",
    }
    assert StorageSettings.from_env(env, prefix="STUDIO_STORAGE").backend == "s3"


def test_two_prefixes_give_two_independent_stores(tmp_path: Path) -> None:
    env = {
        "MEDIA_ROOT": str(tmp_path / "video"),
        "STUDIO_STORAGE_ROOT": str(tmp_path / "studio"),
    }
    video = create_store(StorageSettings.from_env(env))
    studio = create_store(StorageSettings.from_env(env, prefix="STUDIO_STORAGE"))
    assert isinstance(video, LocalStore) and isinstance(studio, LocalStore)
    video.put_bytes("a/one.txt", b"video")
    assert not studio.exists("a/one.txt")
    assert studio.list_keys("") == []


def test_an_error_names_the_prefixed_variable() -> None:
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env(
            {"STUDIO_STORAGE_STORAGE": "ftp"}, prefix="STUDIO_STORAGE"
        )
    assert "STUDIO_STORAGE_STORAGE" in str(error.value)
    assert "MEDIA_STORAGE" not in str(error.value).replace("STUDIO_STORAGE_STORAGE", "")


def test_a_missing_s3_setting_names_the_prefixed_variable() -> None:
    env = {"STUDIO_STORAGE_STORAGE": "s3", "STUDIO_STORAGE_S3_BUCKET": "learnops"}
    with pytest.raises(StorageConfigError) as error:
        StorageSettings.from_env(env, prefix="STUDIO_STORAGE")
    assert "STUDIO_STORAGE_S3_ACCESS_KEY" in str(error.value)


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


def test_the_backend_variable_is_the_prefix_plus_storage() -> None:
    # `STUDIO_STORAGE_STORAGE` reads oddly but is the rule: the prefix, then a fixed ending.
    # A module that only uses the local backend leaves it unset (local is the default).
    assert variable_names("STUDIO_STORAGE")[0] == "STUDIO_STORAGE_STORAGE"
    assert variable_names("MEDIA")[0] == "MEDIA_STORAGE"
    assert (
        StorageSettings.from_env(
            {"STUDIO_STORAGE_ROOT": "/srv/studio"}, prefix="STUDIO_STORAGE"
        ).backend
        == "local"
    )
