"""The runner side of FR-V-11: where a re-run writes, and what it starts from."""

from pathlib import Path
from typing import Any

import pytest

from video.jobs.pipeline import Lesson, Steps, commands

LESSON = Lesson("1", "intro", "01-a/01-b", "T", "iss", "7", "raw/1/main.mp4")
AGAIN = Lesson("1", "intro", "01-a/01-b", "T", "iss", "7", "raw/1/main.mp4", True, True)


class Done:
    returncode, stderr = 0, ""


def ran(lesson: Lesson, root: Path, name: str) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    def run(command: list[str], **kwargs: Any) -> Done:
        seen.update(kwargs, command=command)
        return Done()

    Steps({"MEDIA_ROOT": str(root)}, root, 10, run)(name, lesson)
    return seen


def test_a_rerun_of_an_approved_lesson_writes_to_the_waiting_folder(
    tmp_path: Path,
) -> None:
    seen = ran(AGAIN, tmp_path, "transcode")
    assert seen["env"]["MEDIA_ROOT"] == str(tmp_path / ".pending")
    assert seen["command"][-2:] == [
        str(tmp_path / "raw/1/main.mp4"),
        str(tmp_path / ".pending" / "courses/intro/01-a/01-b"),
    ]


@pytest.mark.parametrize(
    "lesson",
    [
        LESSON,
        Lesson(
            "1", "intro", "01-a/01-b", "T", "iss", "7", "raw/1/main.mp4", False, True
        ),
    ],
)
def test_a_first_run_or_a_draft_lesson_is_written_in_place(
    lesson: Lesson, tmp_path: Path
) -> None:
    assert ran(lesson, tmp_path, "transcribe")["env"]["MEDIA_ROOT"] == str(tmp_path)


def test_a_new_rerun_empties_only_its_own_waiting_folder(tmp_path: Path) -> None:
    mine = tmp_path / ".pending/courses/intro/01-a/01-b"
    other = tmp_path / ".pending/courses/intro/01-a/02-c"
    served = tmp_path / "courses/intro/01-a/01-b"
    for folder in (mine, other, served):
        folder.mkdir(parents=True)
        (folder / "720p.mp4").write_bytes(b"x")
    Steps({}, tmp_path, 10).prepare(AGAIN)
    Steps({}, tmp_path, 10).prepare(LESSON)
    assert not mine.exists()
    assert (other / "720p.mp4").exists() and (served / "720p.mp4").exists()
    assert commands("manifest", AGAIN, tmp_path)[-2] == "courses/intro/01-a/01-b"
