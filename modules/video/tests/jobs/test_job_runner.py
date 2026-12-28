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
ORDER = [
    "validate",
    "transcode",
    "transcribe",
    "chapters",
    "summary",
    "slides",
    "manifest",
]


class FakeStore:
    def __init__(self, job: Job | None, done: set[str] | None = None) -> None:
        self.job = job
        self.done = done or set()
        self.steps: list[tuple[str, str]] = []
        self.finished: list[tuple[str, str | None, bool]] = []
        self.beats = 0
        self.requeued_after: float | None = None
        self.held_for = 99

    def recover_stale(self, older_than_s: float) -> int:
        return 0

    def claim(self, worker: str) -> Job | None:
        job, self.job = self.job, None
        return job

    def lesson(self, lesson_id: str) -> Lesson:
        return LESSON

    def succeeded_steps(self, job_id: str) -> set[str]:
        return set(self.done)

    def heartbeat(self, job_id: str, worker: str) -> bool:
        self.beats += 1
        return self.beats <= self.held_for

    def step_started(self, job_id: str, name: str, worker: str) -> None:
        self.steps.append((name, "running"))

    def step_finished(
        self, job_id: str, name: str, worker: str, state: str, error: str | None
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
    assert ran == ["validate", "transcode", "transcribe", "chapters"]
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


@pytest.mark.parametrize("optional", ["validate", "summary", "slides"])
def test_an_optional_step_that_fails_does_not_stop_the_job(optional: str) -> None:
    store, ran = FakeStore(job()), []
    runner.run_one(store, execute({optional}, ran), "w1")
    assert ran == ORDER and states(store)[optional] == "failed"
    assert store.finished == [("succeeded", None, False)]


def test_a_retry_does_not_repeat_the_steps_that_succeeded() -> None:
    store, ran = (
        FakeStore(job(attempts=2), done={"validate", "transcode", "transcribe"}),
        [],
    )
    runner.run_one(store, execute(ran=ran), "w1")
    assert ran == ORDER[3:]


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


def test_a_worker_that_lost_its_job_stops() -> None:
    store, ran = FakeStore(job()), []
    store.held_for = 2
    runner.run_one(store, execute(ran=ran), "w1")
    assert ran == ["validate", "transcode"] and store.finished == []


def test_the_wait_grows_with_each_attempt_and_transcribe_is_required() -> None:
    store = FakeStore(job(attempts=2))
    runner.run_one(store, execute({"transcribe"}), "w1")
    assert store.requeued_after == 120 and store.finished[0][0] == "failed"


def steps_that_print(
    stderr: str, root: Any, seen: dict[str, Any] | None = None, env: Any = None
) -> Any:
    def fails(command: list[str], **kwargs: Any) -> Any:
        if seen is not None:
            seen.update(kwargs)
        return SimpleNamespace(returncode=2, stderr=stderr)

    return Steps(env or {}, root, 5, run=fails)


def reason(stderr: str, root: Any) -> str:
    with pytest.raises(StepFailed) as error:
        steps_that_print(stderr, root)("chapters", LESSON)
    return str(error.value)


def test_a_warning_printed_last_does_not_become_the_reason(tmp_path: Any) -> None:
    stderr = (
        "The transcript is empty.\n"
        "/usr/lib/x.py:3: ResourceWarning: unclosed file 'secret.mp4'\n"
        "WARNING:root:secret\n"
    )
    assert reason(stderr, tmp_path) == "The transcript is empty."


def test_the_reason_has_no_control_characters_no_media_root_and_a_limit(
    tmp_path: Any,
) -> None:
    said = reason(f"Cannot read {tmp_path}/a.mp4\x00\u202e now.\n", tmp_path)
    assert said == "Cannot read <media>/a.mp4 now."
    assert len(reason("x" * 900, tmp_path)) == 500


@pytest.mark.parametrize(
    "change",
    [
        {"course_slug": "../.."},
        {"lesson_id": "../../x"},
        {"source_key": "../x"},
        {"source_key": "/etc/x"},
    ],
)
def test_a_path_that_leaves_the_store_starts_nothing(
    change: dict[str, str], tmp_path: Any
) -> None:
    with pytest.raises(StepFailed):
        commands("transcode", Lesson(**{**LESSON.__dict__, **change}), tmp_path)


def test_a_step_gets_only_the_settings_it_needs_and_a_time_limit(tmp_path: Any) -> None:
    env = {
        "PATH": "p", "MEDIA_ROOT": "m", "FFMPEG_PATH": "f", "MODEL_HOSTED_API_KEY": "k",
        "SPEECH_HOSTED_API_KEY": "s", "VIDEO_DATABASE_URL": "d", "BBB_SECRET": "b", "FEATURE_SUMMARIES": "true",
    }  # fmt: skip
    given: dict[str, set[str]] = {}
    for name in ORDER:
        seen: dict[str, Any] = {}
        with pytest.raises(StepFailed):
            steps_that_print("no", tmp_path, seen, env)(
                name, with_tracks(camera_key=CAMERA)
            )
        assert seen["timeout"] == 5 and seen["env"]["PYTHONWARNINGS"] == "ignore"
        given[name] = set(env) & set(seen["env"])
    common = {"PATH", "MEDIA_ROOT", "FFMPEG_PATH", "FEATURE_SUMMARIES"}
    audited = common | {"VIDEO_DATABASE_URL"}  # they write their own audit entry
    assert (
        given["validate"]
        == given["transcode"]
        == given["slides"]
        == given["manifest"]
        == audited
    )
    # The call logger writes shared.model_calls, so the transcribe step needs the database address.
    assert given["transcribe"] == common | {
        "SPEECH_HOSTED_API_KEY",
        "VIDEO_DATABASE_URL",
    }
    # Chapters and summary log their model call to shared.model_calls, so both need the database address.
    assert given["chapters"] == common | {"MODEL_HOSTED_API_KEY", "VIDEO_DATABASE_URL"}
    assert given["summary"] == common | {"MODEL_HOSTED_API_KEY", "VIDEO_DATABASE_URL"}


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("Error:\tspaced out", "Error: spaced out"),
        ("Keeps a joiner: क्‍ष", "Keeps a joiner: क्‍ष"),
        ("Error: Warning: low disk space", "Error: Warning: low disk space"),
        ("ERROR: the disk is full", "ERROR: the disk is full"),
        (
            "Could not reach https://user:s3cret@host.invalid/v1 now.",
            "Could not reach <address> now.",
        ),
    ],
)
def test_the_reason_keeps_the_words_and_hides_addresses(
    line: str, said: str, tmp_path: Any
) -> None:
    assert reason(line + "\n", tmp_path) == said


def test_only_network_steps_get_the_proxy_and_every_step_the_log_level(
    tmp_path: Any,
) -> None:
    env = {"HTTPS_PROXY": "http://u:p@proxy.invalid", "VIDEO_LOG_LEVEL": "DEBUG"}
    for name in ORDER:
        seen: dict[str, Any] = {}
        with pytest.raises(StepFailed):
            steps_that_print(
                "no", tmp_path, seen, {**env, "FEATURE_SUMMARIES": "true"}
            )(name, with_tracks(camera_key=CAMERA))
        assert seen["env"]["VIDEO_LOG_LEVEL"] == "DEBUG"
        assert ("HTTPS_PROXY" in seen["env"]) is (
            name in {"transcribe", "chapters", "summary"}
        )


CAMERA = ".pending/uploads/cam"
SCREEN = ".pending/uploads/scr"


def with_tracks(**keys: str | None) -> Lesson:
    return Lesson(**{**LESSON.__dict__, **keys})


def test_the_tracks_step_comes_first_and_a_failure_of_it_does_not_fail_the_lesson() -> (
    None
):
    from video.jobs.pipeline import OPTIONAL, PIPELINE

    assert PIPELINE[0] == "validate" and "validate" in OPTIONAL


def test_without_a_camera_or_screen_file_the_step_is_skipped_and_starts_nothing(
    tmp_path: Any,
) -> None:
    def never(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("no program may start")

    assert Steps({}, tmp_path, 5, run=never)("validate", LESSON) == "skipped"


def test_the_command_names_the_folder_and_each_uploaded_file(tmp_path: Any) -> None:
    key = "courses/intro/01-basics/01-welcome"
    both = commands(
        "validate", with_tracks(camera_key=CAMERA, screen_key=SCREEN), tmp_path
    )
    assert both[1:3] == ["-m", "video.tracks"]
    assert both[3:] == [
        str(tmp_path / key),
        "--camera",
        str(tmp_path / CAMERA),
        "--screen",
        str(tmp_path / SCREEN),
    ]
    only = commands("validate", with_tracks(screen_key=SCREEN), tmp_path)
    assert "--camera" not in only and only[-2:] == ["--screen", str(tmp_path / SCREEN)]


def test_a_re_run_puts_the_tracks_in_the_waiting_folder_with_the_new_files(
    tmp_path: Any,
) -> None:
    waiting = with_tracks(camera_key=CAMERA, reprocess=True)
    command = commands("validate", waiting, tmp_path)
    assert command[3] == str(
        tmp_path / ".pending" / "courses/intro/01-basics/01-welcome"
    )
    assert command[5] == str(
        tmp_path / CAMERA
    )  # the file itself is read from the real storage root


@pytest.mark.parametrize("key", ["../x", "/etc/x", "a/../../x"])
def test_an_upload_key_that_leaves_the_media_folder_is_refused(
    key: str, tmp_path: Any
) -> None:
    with pytest.raises(StepFailed):
        commands("validate", with_tracks(camera_key=key), tmp_path)
    with pytest.raises(StepFailed):
        commands("validate", with_tracks(screen_key=key), tmp_path)
