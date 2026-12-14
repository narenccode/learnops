"""FR-V-12, C-08: a storage key is a relative path inside the media store, nothing else."""

import pytest

from media_storage.base import InvalidKeyError, check_key, check_prefix, servable

GOOD = [
    "courses/intro/01-setup/01-install/lesson.json",
    "a",
    "courses/intro/01-setup/01-install/captions.en.vtt",
]
BAD = [
    "",
    "/absolute/path.mp4",
    "../escape.mp4",
    "a/../b",
    "a/./b",
    "a//b",
    "a/b/",  # a folder, not a file
    "a\\b",
    "C:/windows/x",
    "https://media.example/x.mp4",
    "file:///etc/passwd",
    "a/b\x00c",
    "a/ b",
]


@pytest.mark.parametrize("key", GOOD)
def test_a_relative_key_is_accepted(key: str) -> None:
    assert check_key(key) == key


@pytest.mark.parametrize("key", BAD)
def test_anything_else_is_refused_before_any_storage_is_touched(key: str) -> None:
    with pytest.raises(InvalidKeyError) as error:
        check_key(key)
    assert "relative" in str(error.value)  # says what to do next (PRD UI-05)


@pytest.mark.parametrize("key", [None, 5, b"a/b", ["a"]])
def test_a_key_that_is_not_text_is_refused(key: object) -> None:
    with pytest.raises(InvalidKeyError):
        check_key(key)


def test_the_error_does_not_repeat_the_key() -> None:
    # A key can hold a name or a token; it is not echoed into messages or logs (OPS-04).
    with pytest.raises(InvalidKeyError) as error:
        check_key("https://media.example/secret-token-123.mp4")
    assert "secret-token-123" not in str(error.value)


def test_the_temporary_folder_of_the_local_backend_is_reserved() -> None:
    with pytest.raises(InvalidKeyError):
        check_key(".tmp-uploads/x")


def test_a_prefix_is_a_folder_or_empty() -> None:
    assert check_prefix("") == ""
    assert check_prefix("courses/intro") == "courses/intro"
    for bad in ("/abs", "../x", "a//b", "https://x/y", "a/"):
        with pytest.raises(InvalidKeyError):
            check_prefix(bad)


@pytest.mark.parametrize(
    "key",
    [
        "courses/intro/01-setup/01-install/lesson.json",
        "courses/intro/pending-notes/x.vtt",  # only whole segments are reserved
    ],
)
def test_normal_keys_are_servable(key: str) -> None:
    assert servable(key) is True


@pytest.mark.parametrize(
    "key",
    [
        ".pending/courses/intro/lesson.json",
        "courses/intro/.pending/01-setup/01-install/lesson.json",
        ".trash/courses/intro/x.mp4",
        "courses/intro/.trash/x.mp4",
    ],
)
def test_nothing_under_pending_or_trash_is_servable_as_media(key: str) -> None:
    # Design section 9: a waiting version and a removed lesson are never served.
    assert servable(key) is False


def test_an_invalid_key_is_not_servable() -> None:
    assert servable("../x") is False
    assert servable("") is False
