"""FR-S-02, OPS-02, SEC-03: Studio's storage settings, read through libs/media_storage with its own prefix.

Studio has no default folder: a default would be Video's, and two modules must never share one by
accident. Only the `local` backend ships in Release 2 (design §12 item 29).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from studio import messages
from studio.config import ConfigError, Settings

REPO = Path(__file__).resolve().parents[3]


def test_without_any_storage_variable_storage_is_not_configured() -> None:
    assert Settings.from_env({}).storage is None


def test_a_root_alone_gives_the_local_backend() -> None:
    settings = Settings.from_env({"STUDIO_STORAGE_ROOT": "/srv/studio"})
    assert settings.storage is not None
    assert (settings.storage.backend, settings.storage.root) == ("local", "/srv/studio")


def test_video_variables_are_never_read() -> None:
    settings = Settings.from_env(
        {"MEDIA_ROOT": "/srv/video", "STUDIO_STORAGE_ROOT": "/srv/studio"}
    )
    assert settings.storage is not None
    assert settings.storage.root == "/srv/studio"
    assert Settings.from_env({"MEDIA_ROOT": "/srv/video"}).storage is None


@pytest.mark.parametrize(
    "env",
    [
        {
            "STUDIO_STORAGE_STORAGE": "local"
        },  # a backend but no folder: no default is used
        {"STUDIO_STORAGE_ROOT": "   "},
        {"STUDIO_STORAGE_STORAGE": "ftp", "STUDIO_STORAGE_ROOT": "/srv/studio"},
    ],
)
def test_a_wrong_or_incomplete_storage_setting_names_the_variable(
    env: dict[str, str],
) -> None:
    with pytest.raises(ConfigError) as caught:
        Settings.from_env(env)
    assert "STUDIO_STORAGE_" in str(caught.value)
    assert "MEDIA_" not in str(caught.value)


def test_the_s3_backend_is_refused_in_release_2() -> None:
    env = {
        "STUDIO_STORAGE_STORAGE": "s3",
        "STUDIO_STORAGE_S3_BUCKET": "learnops",
        "STUDIO_STORAGE_S3_ACCESS_KEY": "test-access-key-1",
        "STUDIO_STORAGE_S3_SECRET_KEY": "test-secret-key-2",
    }
    with pytest.raises(ConfigError) as caught:
        Settings.from_env(env)
    assert str(caught.value) == messages.CONFIG_STORAGE_ONLY_LOCAL
    assert "test-secret-key-2" not in str(caught.value)


def test_the_settings_show_no_s3_key_in_their_text() -> None:
    settings = Settings.from_env({"STUDIO_STORAGE_ROOT": "/srv/studio"})
    assert "secret" not in repr(settings).lower()


def test_env_example_names_the_two_storage_variables_studio_uses() -> None:
    from media_storage.config import variable_names

    text = (REPO / ".env.example").read_text(encoding="utf-8")
    names = variable_names(
        "STUDIO_STORAGE"
    )  # the library's own list, in the order backend, root, ...
    assert names[0] == "STUDIO_STORAGE_STORAGE" and names[1] == "STUDIO_STORAGE_ROOT"
    for name in names[:2]:
        assert f"\n{name}=" in text, name
    # Release 2 refuses the s3 backend, so its settings are not offered.
    for name in names[2:]:
        assert name not in text, name


def test_an_empty_storage_root_stops_studio_and_only_no_storage_variable_turns_storage_off() -> (
    None
):
    assert Settings.from_env({}).storage is None
    with pytest.raises(ConfigError):
        Settings.from_env({"STUDIO_STORAGE_ROOT": ""})
    with pytest.raises(ConfigError):
        Settings.from_env({"STUDIO_STORAGE_STORAGE": "local"})


def test_env_example_does_not_say_an_empty_storage_root_is_allowed() -> None:
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    [line] = [x for x in text.splitlines() if x.startswith("STUDIO_STORAGE_ROOT=")]
    assert "empty or unset" not in line
    assert (
        "remove" in line.lower()
    )  # the way to switch storage off is to remove the variables
