"""FR-X-02: read `lesson.json` and choose the tracks. Made-up lessons."""

import json
from collections.abc import Callable
from typing import Any

import pytest

from video.player.core import Unplayable, build_player

FOLDER = "courses/intro/01-basics/01-welcome"
Make = Callable[..., Any]


def sign(path: str) -> str:
    return f"https://media.invalid/{path}"


def build(store: Any) -> Any:
    return build_player(store, FOLDER, sign=sign, approved=True)


def roles(player: Any) -> list[str]:
    return [track.role for track in player.tracks]


@pytest.mark.parametrize(
    ("given", "mode"),
    [
        (("main", "camera", "screen"), "dual"),
        (("main",), "single"),
        (("main", "camera"), "single"),
        (("main", "screen"), "single"),
    ],
)
def test_two_tracks_give_dual_mode_and_anything_less_single(
    make_lesson: Make, given: tuple[str, ...], mode: str
) -> None:
    player = build(make_lesson(given))
    assert player.mode == mode and roles(player) == list(given)


def test_a_listed_track_without_its_file_is_left_out(make_lesson: Make) -> None:
    player = build(
        make_lesson(("main", "camera", "screen"), files={"camera.mp4": None})
    )
    assert player.mode == "single" and roles(player) == ["main", "screen"]


def test_unknown_roles_and_fields_are_ignored(make_lesson: Make) -> None:
    store = make_lesson(("main", "sign-language"), manifest={"added_later": True})
    assert roles(build(store)) == ["main"]


def test_every_address_is_signed_from_a_relative_path(make_lesson: Make) -> None:
    player = build(make_lesson(("main", "main-low")))
    assert player.tracks[0].url == sign(f"{FOLDER}/720p.mp4")
    assert player.captions[0].url == sign(f"{FOLDER}/captions.en.vtt")
    assert player.slides[0].url == sign(f"{FOLDER}/slides/001.jpg")
    assert player.poster == sign(f"{FOLDER}/poster.jpg")
    assert player.urls_expire_at is None


def test_the_title_chapters_and_cues_are_read(make_lesson: Make) -> None:
    player = build(make_lesson())
    assert (player.title, player.duration_s, player.approved) == ("Welcome", 60, True)
    assert [c.title for c in player.chapters] == ["Hello"]
    assert [(c.ref, c.required, c.url) for c in player.cues] == [
        ("check-01", False, None)
    ]


def test_an_image_cue_has_an_address_and_an_unknown_type_is_ignored(
    make_lesson: Make,
) -> None:
    cues = [
        {"t": 1, "type": "image", "ref": "slides/001.jpg", "label": "Board"},
        {"t": 2, "type": "quiz-2", "ref": "x", "label": "Later"},
    ]
    player = build(make_lesson(files={"cues.json": json.dumps(cues)}))
    assert [(c.type, c.url) for c in player.cues] == [
        ("image", sign(f"{FOLDER}/slides/001.jpg"))
    ]


def test_an_image_cue_whose_picture_is_missing_is_left_out(make_lesson: Make) -> None:
    cues = [
        {
            "t": 1,
            "type": "image",
            "ref": "board.png",
            "label": "Board",
            "required": True,
        },
        {"t": 2, "type": "h5p", "ref": "check-01", "label": "Check"},
    ]
    player = build(make_lesson(files={"cues.json": json.dumps(cues)}))
    assert [c.type for c in player.cues] == ["h5p"]


@pytest.mark.parametrize(
    "bad",
    [
        None,
        "not json",
        json.dumps({"not": "a list"}),
        json.dumps([{"start": 0, "end": 999, "t": 999, "title": "Past the end"}]),
    ],
)
def test_a_missing_or_invalid_optional_file_is_left_out(
    make_lesson: Make, bad: str | None
) -> None:
    store = make_lesson(
        files={"chapters.json": bad, "slides.json": bad, "cues.json": bad}
    )
    player = build(store)
    assert (player.chapters, player.slides, player.cues) == ([], [], [])


@pytest.mark.parametrize(
    "files",
    [
        {"lesson.json": None},
        {"lesson.json": "not json"},
        {"lesson.json": json.dumps({"schema": "learnops.lesson/v1"})},
        {"720p.mp4": None},
    ],
)
def test_no_usable_manifest_or_main_video_is_unplayable(
    make_lesson: Make, files: dict[str, str | None]
) -> None:
    with pytest.raises(Unplayable):
        build(make_lesson(files=files))


def test_a_path_that_climbs_out_of_the_folder_is_unplayable(make_lesson: Make) -> None:
    store = make_lesson(manifest={"tracks": [{"role": "main", "file": "../x.mp4"}]})
    with pytest.raises(Unplayable):
        build(store)
