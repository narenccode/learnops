"""OPS-10: how one job is run. A fake store and a fake step executor; no database, no programs."""

from types import SimpleNamespace
from typing import Any

import pytest

from video.jobs import runner
from video.jobs.pipeline import Lesson, StepFailed, Steps, commands
from video.jobs.store import Job

LESSON = Lesson(
    id="11111111-1111-1111-1111-111111111111",
    course_slug="intro",
    lesson_id="01-basics/01-welcome",
    title="-Welcome",
    iss="https://moodle.invalid",
    lti_context_id="42",
    source_key=".pending/uploads/abc",
)
ORDER = ["transcode", "transcribe", "chapters", "summary", "slides", "manifest"]


class FakeStore:
    def __init__(self, job: Job | None, done: set[str] | None = None) -> None:
        self.job = job
        self.done = done or set()
        self.steps: list[tuple[str, str]] = []
        self.finished: list[tuple[str, str | None, bool]] = []
        self.beats = 0
        self.requeued_after: float | None = None

    def recover_stale(self, older_than_s: float) -> int:
        return 0

    def claim(self, worker: str) -> Job | None:
        job, self.job = self.job, None
        return job

    def lesson(self, lesson_id: str) -> Lesson:
        return LESSON

    def succeeded_steps(self, job_id: str) -> set[str]:
        return set(self.done)

    def heartbeat(self, job_id: str, worker: str) -> None:
        self.beats += 1

    def step_started(self, job_id: str, name: str) -> None:
        self.steps.append((name, "running"))

    def step_finished(
        self, job_id: str, name: str, state: str, error: str | None
    ) -> None:
        self.steps.append((name, state))

    def succeed(self, job: Job, lesson: Lesson, worker: str) -> None:
        self.finished.append(("succeeded", None, False))

    def fail(
        self,
        job: Job,
        lesson: Lesson,
        worker: str,
        error: str,
        retry_in_s: float | None,
    ) -> None:
        self.finished.append(("failed", error, retry_in_s is not None))
        self.requeued_after = retry_in_s


def job(attempts: int = 1, max_attempts: int = 3) -> Job:
    return Job(
        id="j1", lesson_id=LESSON.id, attempts=attempts, max_attempts=max_attempts
    )


def states(store: FakeStore) -> dict[str, str]:
    return {name: state for name, state in store.steps}


def execute(fail: set[str] = frozenset(), ran: list[str] | None = None) -> Any:  # type: ignore[assignment]
    def run(name: str, lesson: Lesson) -> None:
        if ran is not None:
            ran.append(name)
        if name in fail:
            raise StepFailed(f"{name} could not be done. Try again.")

    return run


def test_nothing_queued_does_nothing() -> None:
    store = FakeStore(None)
    assert runner.run_one(store, execute(), "w1") is False
    assert store.steps == [] and store.finished == []


def test_the_steps_run_in_order_and_the_job_succeeds() -> None:
    store, ran = FakeStore(job()), []
    assert runner.run_one(store, execute(ran=ran), "w1") is True
    assert ran == ORDER
    assert set(states(store).values()) == {"succeeded"}
    assert store.finished == [("succeeded", None, False)]
    assert store.beats == len(ORDER)


def test_a_required_step_that_fails_stops_the_job_and_asks_for_a_retry() -> None:
    store, ran = FakeStore(job()), []
    runner.run_one(store, execute({"chapters"}, ran), "w1")
    assert ran == ["transcode", "transcribe", "chapters"]
    assert states(store)["chapters"] == "failed"
    [(state, error, retried)] = store.finished
    assert (
        state == "failed"
        and retried
        and error == "chapters could not be done. Try again."
    )
    assert store.requeued_after == 60


def test_the_last_attempt_is_not_retried() -> None:
    store = FakeStore(job(attempts=3))
    runner.run_one(store, execute({"transcode"}), "w1")
    assert store.finished[0][2] is False


@pytest.mark.parametrize("optional", ["summary", "slides"])
def test_an_optional_step_that_fails_does_not_stop_the_job(optional: str) -> None:
    store, ran = FakeStore(job()), []
    runner.run_one(store, execute({optional}, ran), "w1")
    assert ran == ORDER and states(store)[optional] == "failed"
    assert store.finished == [("succeeded", None, False)]


def test_a_retry_does_not_repeat_the_steps_that_succeeded() -> None:
    store, ran = FakeStore(job(attempts=2), done={"transcode", "transcribe"}), []
    runner.run_one(store, execute(ran=ran), "w1")
    assert ran == ORDER[2:]


def test_an_unexpected_error_is_recorded_without_its_text() -> None:
    def boom(name: str, lesson: Lesson) -> None:
        raise RuntimeError("s3cretvalue /srv/media")

    store = FakeStore(job())
    runner.run_one(store, boom, "w1")
    error = store.finished[0][1]
    assert error is not None and "RuntimeError" in error and "s3cretvalue" not in error


def test_each_command_is_a_list_and_a_title_cannot_become_an_option(
    tmp_path: Any,
) -> None:
    made = {name: commands(name, LESSON, tmp_path) for name in ORDER}
    key = "courses/intro/01-basics/01-welcome"
    assert made["transcode"][-2:] == [
        str(tmp_path / LESSON.source_key),
        str(tmp_path / key),
    ]
    assert made["transcribe"][1:4] == ["-m", "video.captions", key]
    assert made["manifest"][1:] == ["-m", "video.manifest", key, "--title=-Welcome"]


def test_a_missing_upload_fails_the_transcode_with_a_next_step(tmp_path: Any) -> None:
    without = Lesson(**{**LESSON.__dict__, "source_key": None})
    with pytest.raises(StepFailed, match="Upload"):
        commands("transcode", without, tmp_path)


def test_a_switched_off_step_is_skipped_and_starts_nothing(tmp_path: Any) -> None:
    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no program may start")

    steps = Steps({"FEATURE_SLIDE_INDEX": "false"}, tmp_path, 5, run=never)
    assert (
        steps("summary", LESSON) == "skipped" and steps("slides", LESSON) == "skipped"
    )


@pytest.mark.parametrize(
    ("stderr", "expected"),
    [
        (
            "noise\nThe transcript is empty. Check the recording.\n",
            "Check the recording.",
        ),
        (
            "Traceback (most recent call last):\n  File /srv/secret\nKeyError: 'x'\n",
            "unexpectedly",
        ),
        ("", "unexpectedly"),
    ],
)
def test_the_reason_is_the_steps_message_and_never_a_traceback(
    stderr: str, expected: str, tmp_path: Any
) -> None:
    def fails(*args: Any, **kwargs: Any) -> Any:
        return SimpleNamespace(returncode=2, stderr=stderr)

    with pytest.raises(StepFailed) as error:
        Steps({}, tmp_path, 5, run=fails)("chapters", LESSON)
    assert expected in str(error.value) and "secret" not in str(error.value)
