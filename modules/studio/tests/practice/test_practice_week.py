"""FR-S-12 (slice 3b, design 15.2 and 15.7): the text of one week that goes to the model.

Only the week's own page and label text is read, from a stored version, without unpacking it. The test data
is the B8.2 sample course and small made-up zips; nothing here is real course content.
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from test_package_store import B82

from studio.package_zip import export_zip
from studio.practice import week

COURSE = """\
schema: learnops.course/v1
course:
  shortname: MADE-UP-1
  fullname: A made-up course
  slug: made-up
  total_points: 10
  mode: full
sections:
  - number: 4
    title: "Week 1: Setting up"
    idnumber: wk-01
    activities:
      - type: page
        idnumber: wk-01-guide
        title: Guide
        body: weeks/01-guide.md
      - type: label
        idnumber: wk-01-note
        title: Note
        body: weeks/01-note.md
      - type: assignment
        idnumber: wk-01-task
        title: Task
        body: weeks/01-task.md
        points: 10
  - number: 5
    title: "Week 2: Only a task"
    idnumber: wk-02
    activities:
      - type: assignment
        idnumber: wk-02-task
        title: Task
        body: weeks/02-task.md
        points: 10
"""


def zip_of(tmp_path: Path, files: dict[str, str | bytes]) -> Path:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    path = tmp_path / "version.zip"
    path.write_bytes(buffer.getvalue())
    return path


def package(tmp_path: Path, **changes: str | bytes) -> Path:
    files: dict[str, str | bytes] = {
        "course.yaml": COURSE,
        "weeks/01-guide.md": "# Guide\n\nInstall the tools first.\n",
        "weeks/01-note.md": "Remember to save your work.\n",
        "weeks/01-task.md": "Submit the secret task answer.\n",
        "weeks/02-task.md": "Only a task here.\n",
    }
    files.update(changes)
    return zip_of(tmp_path, files)


def test_the_week_is_found_by_its_idnumber_and_gives_its_title_and_page_and_label_text(
    tmp_path: Path,
) -> None:
    title, text = week.week_of(package(tmp_path), "wk-01")
    assert title == "Week 1: Setting up"
    assert "Install the tools first." in text
    assert "Remember to save your work." in text
    assert text.index("Install the tools") < text.index("Remember to save")


def test_an_assignment_is_not_sent(tmp_path: Path) -> None:
    _, text = week.week_of(package(tmp_path), "wk-01")
    assert "secret task answer" not in text


def test_the_b82_sample_gives_week_one_and_not_week_two(tmp_path: Path) -> None:
    archive = tmp_path / "b82.zip"
    export_zip(B82, archive)
    title, text = week.week_of(archive, "wk-01")
    assert "Week 1" in title
    assert "smallest useful version" in text
    week_two = (B82 / "weeks" / "02-guide.md").read_text(encoding="utf-8")
    assert week_two.splitlines()[0] not in text


def test_an_unknown_week_is_refused_by_name(tmp_path: Path) -> None:
    with pytest.raises(week.WeekError, match="wk-99"):
        week.week_of(package(tmp_path), "wk-99")


def test_a_week_with_no_page_or_label_text_is_refused(tmp_path: Path) -> None:
    with pytest.raises(week.WeekError, match="wk-02"):
        week.week_of(package(tmp_path), "wk-02")


def test_a_page_whose_file_is_missing_is_left_out_and_the_others_are_kept(
    tmp_path: Path,
) -> None:
    files: dict[str, str | bytes] = {
        "course.yaml": COURSE,
        "weeks/01-note.md": "Remember to save your work.\n",
    }
    _, text = week.week_of(zip_of(tmp_path, files), "wk-01")
    assert "Remember to save your work." in text and "Install" not in text


def test_a_body_path_that_leaves_the_package_reads_nothing(tmp_path: Path) -> None:
    course = COURSE.replace("weeks/01-guide.md", "../outside.md")
    with pytest.raises(week.WeekError):
        week.week_of(
            package(tmp_path, **{"course.yaml": course, "weeks/01-note.md": "  \n"}),
            "wk-01",
        )


def test_control_characters_are_removed_and_line_ends_are_made_alike(
    tmp_path: Path,
) -> None:
    _, text = week.week_of(
        package(
            tmp_path, **{"weeks/01-guide.md": "One\r\nTwo\x00\x1b[31m\rThree\tTab"}
        ),
        "wk-01",
    )
    assert "\x00" not in text and "\x1b" not in text and "\r" not in text
    assert "One\nTwo" in text and "Three\tTab" in text


def test_a_long_week_is_cut_at_a_line_end_inside_the_limit(tmp_path: Path) -> None:
    lines = "".join(f"Line number {n} of the long guide.\n" for n in range(3000))
    _, text = week.week_of(package(tmp_path, **{"weeks/01-guide.md": lines}), "wk-01")
    assert 0 < len(text) <= week.MAX_CHARS
    assert text.rstrip().endswith(
        "of the long guide."
    )  # a whole line, never half of one


def test_a_title_longer_than_the_models_limit_is_cut(tmp_path: Path) -> None:
    course = COURSE.replace("Week 1: Setting up", "T" * 400)
    title, _ = week.week_of(package(tmp_path, **{"course.yaml": course}), "wk-01")
    assert title == "T" * 200


@pytest.mark.parametrize(
    "files",
    [
        {"weeks/01-guide.md": "no course file"},
        {"course.yaml": "sections: [unclosed"},
        {"course.yaml": "just: a mapping"},
    ],
    ids=["no-course-yaml", "not-yaml", "no-sections"],
)
def test_a_version_that_cannot_be_read_is_refused_with_a_sentence(
    tmp_path: Path, files: dict[str, str | bytes]
) -> None:
    with pytest.raises(week.WeekError) as refused:
        week.week_of(zip_of(tmp_path, files), "wk-01")
    assert "Save the package again" in str(refused.value)


def test_a_file_that_is_not_a_zip_is_refused_with_a_sentence(tmp_path: Path) -> None:
    broken = tmp_path / "version.zip"
    broken.write_bytes(b"not a zip")
    with pytest.raises(week.WeekError, match="Save the package again"):
        week.week_of(broken, "wk-01")
