"""The idnumber of a checkpoint activity and the cues.json entries of the approved chapters
(FR-V-14, design sections 15.3 and 15.4). Pure code: no database, no model, no storage."""

import json
import re
from pathlib import Path

import pytest
from contracts import validate_cues

from video.checkpoints import cues

B1_RULE_6 = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
EXAMPLES = Path(__file__).resolve().parents[4] / "contracts" / "examples" / "cues.v1"


def chapter(
    number: int = 1, *, end: float = 120.0, title: str = "Variables"
) -> cues.ApprovedChapter:
    return cues.ApprovedChapter(
        number=number,
        title=title,
        end=end,
        idnumber=cues.idnumber("01-intro/02-variables", 1, number),
    )


# --- the idnumber --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lesson_id", "revision", "number", "expected"),
    [
        ("01-intro/02-variables", 1, 1, "cp-01-02-r1-01"),
        ("03-loops-and-more/10-while-loops", 2, 7, "cp-03-10-r2-07"),
        ("99-last/99-last-one", 12, 99, "cp-99-99-r12-99"),
        ("live-2026a/03-loops", 1, 4, "cp-live-2026a-03-r1-04"),
        ("live-spring-2027/12-recap", 3, 10, "cp-live-spring-2027-12-r3-10"),
    ],
)
def test_the_idnumber_is_built_from_the_folder_numbers_the_revision_and_the_chapter(
    lesson_id: str, revision: int, number: int, expected: str
) -> None:
    assert cues.idnumber(lesson_id, revision, number) == expected


def test_every_idnumber_follows_b1_2_rule_6() -> None:
    for lesson_id in ("01-intro/02-variables", "live-2026a/03-loops"):
        for revision in (1, 9, 10, 123):
            for number in (1, 9, 10, 99):
                value = cues.idnumber(lesson_id, revision, number)
                assert B1_RULE_6.fullmatch(value), value


def test_a_new_revision_never_reuses_an_idnumber() -> None:
    seen = {
        cues.idnumber("01-intro/02-variables", revision, number)
        for revision in range(1, 30)
        for number in range(1, 30)
    }
    assert len(seen) == 29 * 29


def test_two_lessons_of_one_course_get_different_idnumbers() -> None:
    assert cues.idnumber("01-intro/01-a", 1, 1) != cues.idnumber("01-intro/02-a", 1, 1)
    assert cues.idnumber("01-intro/01-a", 1, 1) != cues.idnumber("02-intro/01-a", 1, 1)
    assert cues.idnumber("live-2026a/01-a", 1, 1) != cues.idnumber("01-a/01-a", 1, 1)


@pytest.mark.parametrize(
    "lesson_id",
    [
        "",
        "intro/welcome",  # no numbers
        "1-intro/2-welcome",  # numbers are two digits (B6.1)
        "001-intro/02-welcome",
        "01-intro",  # no lesson folder
        "01-intro/02-welcome/extra",
        "01-Intro/02-welcome",  # uppercase
        "01-intro/02-wel_come",
        "01-intro/02-welcome ",
        "/01-intro/02-welcome",
        "courses/x/01-intro/02-welcome",  # a lesson folder is relative to the course
        "live-/03-loops",
        "live-2026a/3-loops",
        "live-2026A/03-loops",
        "../01-intro/02-welcome",
    ],
)
def test_a_lesson_id_that_is_not_a_b6_folder_is_refused_with_a_message(
    lesson_id: str,
) -> None:
    with pytest.raises(cues.CueError, match="lesson"):
        cues.idnumber(lesson_id, 1, 1)


@pytest.mark.parametrize("revision", [0, -1, True, 1.5, "1"])
def test_a_revision_must_be_a_whole_number_from_1(revision: object) -> None:
    with pytest.raises(cues.CueError, match="revision"):
        cues.idnumber("01-intro/02-variables", revision, 1)  # type: ignore[arg-type]


@pytest.mark.parametrize("number", [0, -1, 100, True, 2.0, "1"])
def test_a_chapter_number_must_be_a_whole_number_from_1_to_99(number: object) -> None:
    with pytest.raises(cues.CueError, match="chapter"):
        cues.idnumber("01-intro/02-variables", 1, number)  # type: ignore[arg-type]


# --- the cues -------------------------------------------------------------------------------


def test_no_approved_chapter_gives_an_empty_list_that_is_a_valid_cues_file() -> None:
    result = cues.build_cues([], duration_s=600.0)
    assert result == []
    assert not validate_cues(result).errors


def test_a_cue_sits_at_the_end_of_its_chapter_and_names_the_activity() -> None:
    [cue] = cues.build_cues([chapter(1, end=120.5)], duration_s=600.0)
    assert cue == {
        "t": 120.5,
        "type": "h5p",
        "ref": "cp-01-02-r1-01",
        "label": "Check: Variables",
        "required": False,
    }


def test_a_checkpoint_cue_can_always_be_skipped() -> None:
    result = cues.build_cues([chapter(1), chapter(2, end=240.0)], duration_s=600.0)
    assert [cue["required"] for cue in result] == [False, False]


def test_cues_come_in_time_order_whatever_the_order_given() -> None:
    result = cues.build_cues(
        [chapter(3, end=300.0), chapter(1, end=100.0), chapter(2, end=200.0)],
        duration_s=600.0,
    )
    assert [cue["t"] for cue in result] == [100.0, 200.0, 300.0]
    assert [cue["ref"] for cue in result] == [
        "cp-01-02-r1-01",
        "cp-01-02-r1-02",
        "cp-01-02-r1-03",
    ]


def test_the_result_is_valid_against_the_b6_cues_schema_and_the_duration() -> None:
    result = cues.build_cues(
        [chapter(1, end=100.0), chapter(2, end=600.0)], duration_s=600.0
    )
    assert not validate_cues(result).errors
    json.dumps(result)  # plain JSON types only


def test_a_cue_at_exactly_the_end_of_the_video_is_allowed() -> None:
    [cue] = cues.build_cues([chapter(1, end=600.0)], duration_s=600.0)
    assert cue["t"] == 600.0


def test_a_chapter_ending_after_the_video_is_refused_and_nothing_is_built() -> None:
    with pytest.raises(cues.CueError, match="after the end of the video"):
        cues.build_cues(
            [chapter(1, end=100.0), chapter(2, end=600.001)], duration_s=600.0
        )


@pytest.mark.parametrize("end", [float("nan"), float("inf"), -1.0, True])
def test_a_time_that_is_not_a_time_is_refused(end: object) -> None:
    with pytest.raises(cues.CueError, match="time"):
        cues.build_cues([chapter(1, end=end)], duration_s=600.0)  # type: ignore[arg-type]


@pytest.mark.parametrize("duration", [float("nan"), float("inf"), -1.0])
def test_a_duration_that_is_not_a_length_is_refused(duration: float) -> None:
    with pytest.raises(cues.CueError, match="length"):
        cues.build_cues([chapter(1)], duration_s=duration)


def test_the_label_is_the_chapter_title_on_one_line() -> None:
    [cue] = cues.build_cues(
        [chapter(1, title="  Loops \n and   branches\t")], duration_s=600.0
    )
    assert cue["label"] == "Check: Loops and branches"


@pytest.mark.parametrize("title", ["", "   ", "\n\t"])
def test_a_chapter_without_a_title_is_refused(title: str) -> None:
    with pytest.raises(cues.CueError, match="title"):
        cues.build_cues([chapter(1, title=title)], duration_s=600.0)


def test_a_title_with_markup_stays_text() -> None:
    [cue] = cues.build_cues([chapter(1, title="<b>Tags</b> & SQL")], duration_s=600.0)
    assert cue["label"] == "Check: <b>Tags</b> & SQL"


def test_the_same_chapter_twice_is_refused() -> None:
    with pytest.raises(cues.CueError, match="twice"):
        cues.build_cues([chapter(1), chapter(1, end=200.0)], duration_s=600.0)


def test_the_same_idnumber_twice_is_refused() -> None:
    first = chapter(1)
    second = cues.ApprovedChapter(
        number=2, title="Other", end=200.0, idnumber=first.idnumber
    )
    with pytest.raises(cues.CueError, match="twice"):
        cues.build_cues([first, second], duration_s=600.0)


def test_an_idnumber_that_breaks_the_rule_is_refused() -> None:
    bad = cues.ApprovedChapter(number=1, title="T", end=10.0, idnumber="CP_01")
    with pytest.raises(cues.CueError, match="idnumber"):
        cues.build_cues([bad], duration_s=600.0)


@pytest.mark.parametrize("number", [0, -1, 100, True, 2.0, "1", None])
def test_a_supplied_chapter_number_must_be_a_whole_number_from_1_to_99(
    number: object,
) -> None:
    bad = cues.ApprovedChapter(
        number=number,
        title="T",
        end=10.0,
        idnumber="cp-01-02-r1-01",  # type: ignore[arg-type]
    )
    with pytest.raises(cues.CueError, match="chapter number"):
        cues.build_cues([bad], duration_s=600.0)


@pytest.mark.parametrize(
    "name", ["cp-01-02-r1-01", "cp-01-02-r1-1", "cp-01-02-r1-021", "cp-01-02-r1"]
)
def test_chapter_2_with_an_idnumber_that_ends_in_another_chapter_is_refused(
    name: str,
) -> None:
    bad = cues.ApprovedChapter(number=2, title="T", end=10.0, idnumber=name)
    with pytest.raises(cues.CueError, match="does not match"):
        cues.build_cues([bad], duration_s=600.0)


def test_an_idnumber_that_ends_in_its_own_chapter_is_accepted() -> None:
    ok = cues.ApprovedChapter(number=2, title="T", end=10.0, idnumber="cp-01-02-r1-02")
    assert cues.build_cues([ok], duration_s=600.0)[0]["ref"] == "cp-01-02-r1-02"


def test_a_mismatch_builds_nothing_even_when_other_chapters_are_fine() -> None:
    bad = cues.ApprovedChapter(number=2, title="T", end=10.0, idnumber="cp-01-02-r1-01")
    with pytest.raises(cues.CueError):
        cues.build_cues([chapter(1), bad], duration_s=600.0)


def test_the_input_is_not_changed() -> None:
    given = [chapter(2, end=200.0), chapter(1, end=100.0)]
    cues.build_cues(given, duration_s=600.0)
    assert [c.number for c in given] == [2, 1]


def test_the_messages_say_what_to_do_and_never_hold_a_title() -> None:
    secret = "Alice Example's salary"
    with pytest.raises(cues.CueError) as caught:
        cues.build_cues([chapter(1, end=700.0, title=secret)], duration_s=600.0)
    assert secret not in str(caught.value)
    assert "Process the lesson again" in str(caught.value)


def test_the_published_example_is_still_valid() -> None:
    """The contract's own example is what a reader sees; a builder result must look like it."""
    example = json.loads((EXAMPLES / "cues.json").read_text(encoding="utf-8"))
    assert not validate_cues(example).errors
    [cue] = cues.build_cues([chapter(1)], duration_s=600.0)
    assert set(cue) <= {"t", "type", "ref", "label", "required"}
