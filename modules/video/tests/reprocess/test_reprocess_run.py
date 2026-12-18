"""The runner side of FR-V-11: where a re-run writes, and what it starts from."""

from dataclasses import replace
from pathlib import Path
from typing import Any


from video.jobs.pipeline import Lesson, Steps, commands, publish_draft
from video.jobs.runner import run_one
from video.jobs.store import Job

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


DRAFT = Lesson(
    "1", "intro", "01-a/01-b", "T", "iss", "7", "raw/1/main.mp4", False, True
)
FOLDER = "courses/intro/01-a/01-b"


def test_only_a_first_run_is_written_in_place(tmp_path: Path) -> None:
    assert ran(LESSON, tmp_path, "transcribe")["env"]["MEDIA_ROOT"] == str(tmp_path)
    aside = str(tmp_path / ".pending")
    assert ran(DRAFT, tmp_path, "transcribe")["env"]["MEDIA_ROOT"] == aside


class OneJob:
    """The queue with one `reprocess` job for a draft lesson."""

    def __init__(self) -> None:
        self.ended: list[str] = []
        self.job = Job("j1", "1", 1, 1, "reprocess")

    def claim(self, worker: str) -> Job:
        return self.job

    def lesson(self, lesson_id: str) -> Lesson:
        return replace(DRAFT, reprocess=False)

    def succeeded_steps(self, job_id: str) -> set[str]:
        return set()

    def heartbeat(self, job_id: str, worker: str) -> bool:
        return True

    def step_started(self, *args: Any) -> None:
        pass

    def step_finished(self, *args: Any) -> None:
        pass

    def succeed(self, *args: Any) -> None:
        self.ended.append("succeeded")

    def fail(self, *args: Any) -> None:
        self.ended.append("failed")


def rerun(root: Path, broken_step: str = "") -> list[str]:
    """Each step writes one file under its media root, as the real commands do."""

    def run(command: list[str], **kwargs: Any) -> Done:
        step_name = command[2].removeprefix("video.")
        folder = Path(kwargs["env"].get("MEDIA_ROOT", str(root))) / FOLDER
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{step_name}.txt").write_text("new")
        done = Done()
        if step_name == broken_step:
            done.returncode, done.stderr = 1, "It failed."
        return done

    live = root / FOLDER
    live.mkdir(parents=True)
    (live / "transcode.txt").write_text("old")
    steps, store = Steps({"MEDIA_ROOT": str(root)}, root, 10, run), OneJob()
    run_one(store, steps, "w", steps.prepare, steps.publish)
    return store.ended


def test_a_draft_rerun_that_fails_midway_changes_no_served_file(tmp_path: Path) -> None:
    assert rerun(tmp_path, broken_step="chapters") == ["failed"]
    live = tmp_path / FOLDER
    assert [path.name for path in live.iterdir()] == ["transcode.txt"]
    assert (live / "transcode.txt").read_text() == "old"


def test_a_finished_draft_rerun_replaces_the_files_and_keeps_the_old_ones(
    tmp_path: Path,
) -> None:
    assert rerun(tmp_path) == ["succeeded"]
    assert (tmp_path / FOLDER / "transcode.txt").read_text() == "new"
    kept = tmp_path / ".trash" / FOLDER / "reprocess-j1" / "transcode.txt"
    assert kept.read_text() == "old"
    publish_draft(DRAFT, tmp_path, "j1")  # repeated after a recovery: nothing to do
    assert (tmp_path / FOLDER / "transcode.txt").read_text() == "new"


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
