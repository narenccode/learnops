"""FR-V-14 (part): drafting the questions of a lesson, with the fake model, a fake store and a fake
repository. The SQL has its own tests (`test_checkpoint_repository_postgres.py`)."""

import json
from pathlib import Path
from typing import Any

import pytest
from media_storage.local import LocalStore
from model_interface.config import ConfigError as ModelConfigError
from model_interface.errors import ProviderUnavailable
from model_interface.providers import get_provider, reset_provider

from video.checkpoints import cli, drafting, step
from video.checkpoints.repository import LessonRecord, Row

FOLDER = "courses/python-101/01-intro/02-variables"
COURSE, LESSON_ID = "python-101", "01-intro/02-variables"
WORDS = "PRIVATE-SPOKEN-WORDS"
CHAPTERS = [
    {"start": 0, "end": 60, "title": "Setup"},
    {"start": 60, "end": 120, "title": "Commits"},
]
SEGMENTS = [
    {"start": 5.0, "end": 50.0, "text": f"Install the tool. {WORDS}", "words": []},
    {"start": 65.0, "end": 110.0, "text": "A commit records a snapshot.", "words": []},
]
ON = {"FEATURE_CHECKPOINTS": "true"}


class FakeRepo:
    def __init__(self, *, ready: bool = True, approved: bool = True) -> None:
        self.record = LessonRecord("uuid-1", "iss", "ctx", ready, approved)
        self.rows: list[dict[str, Any]] = []
        self.known = True
        self.removed = 0

    def lesson(self, course: str, lesson_id: str) -> LessonRecord | None:
        assert (course, lesson_id) == (COURSE, LESSON_ID)
        return self.record if self.known else None

    def rows_of(self, lesson: LessonRecord) -> list[Row]:
        return [Row(r["revision"], r["chapter"], r["state"]) for r in self.rows]

    def save_draft(self, lesson: LessonRecord, **row: Any) -> None:
        self.rows = [
            r
            for r in self.rows
            if (r["revision"], r["chapter"]) != (row["revision"], row["chapter"])
        ]
        self.rows.append(
            {**row, "state": "draft"}
        )  # the real method writes only drafts

    def remove(self, lesson: LessonRecord, *, dry_run: bool) -> int:
        count = len(self.rows)
        if not dry_run:
            self.rows = []
            self.removed = count
        return count


@pytest.fixture
def store(tmp_path: Path) -> LocalStore:
    media = LocalStore(tmp_path / "media")
    media.put_bytes(f"{FOLDER}/chapters.json", json.dumps(CHAPTERS).encode())
    meta = {
        "provider": "fake",
        "model": "m",
        "duration_s": 120.0,
        "latency_ms": 1,
        "cost_estimate": 0.0,
    }
    document = {"segments": SEGMENTS, "meta": meta}
    media.put_bytes(f"{FOLDER}/transcript.en.json", json.dumps(document).encode())
    return media


def item(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The lecture says so.",
    }
    return {**values, **changes}


def answers(*outputs: Any, first: int = 1, count: int = 3) -> Any:
    """Queue one model answer for each chapter from `first`, keyed by what that chapter sends."""
    fake: Any = get_provider()
    step.task_spec()
    for offset, output in enumerate(outputs):
        chapter = CHAPTERS[first - 1 + offset]
        data = step.model_inputs(
            SEGMENTS,
            start=float(chapter["start"]),
            end=float(chapter["end"]),
            count=count,
            budget=4000,
        )
        fake.add_response(step.TASK, data, output)
    return fake


def run(
    store: LocalStore,
    repo: FakeRepo,
    *args: str,
    env: dict[str, str] | None = None,
) -> int:
    return cli.main(
        [FOLDER, *args],
        env=ON if env is None else env,
        store=store,
        repository=repo,
        log_calls=False,
    )


@pytest.mark.parametrize(
    "env", [{}, {"FEATURE_CHECKPOINTS": "false"}, {"FEATURE_CHECKPOINTS": "yes"}]
)
def test_it_is_off_unless_the_flag_is_true(
    store: LocalStore, env: dict[str, str]
) -> None:
    repo = FakeRepo()
    assert run(store, repo, env=env) == 2
    assert repo.rows == []


def test_the_flag_message_says_what_to_set(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    run(store, FakeRepo(), env={})
    assert "FEATURE_CHECKPOINTS=true" in capsys.readouterr().err


def test_every_chapter_is_drafted_and_stored_as_a_draft(store: LocalStore) -> None:
    repo = FakeRepo()
    answers({"questions": [item()]}, {"questions": [item(question="Why install?")]})
    assert run(store, repo) == 0
    first, second = sorted(repo.rows, key=lambda r: r["chapter"])
    assert (first["revision"], first["chapter"], first["state"]) == (1, 1, "draft")
    assert (first["start"], first["end"], first["title"]) == (0, 60, "Setup")
    assert first["idnumber"] == "cp-01-02-r1-01"
    assert second["idnumber"] == "cp-01-02-r1-02"
    assert first["questions"][0] == {
        "question": "What does a commit record?",
        "correct_answer": "A snapshot",
        "distractors": ["A branch", "A remote"],
        "explanation": "The lecture says so.",
    }


def test_the_model_gets_only_the_speech_of_the_chapter_it_drafts(
    store: LocalStore,
) -> None:
    fake = answers({"questions": [item()]}, {"questions": [item()]})
    run(store, FakeRepo())
    sent = [call for call in fake.requests if call.task == step.TASK]
    assert WORDS in json.dumps(sent[0].inputs)
    assert WORDS not in json.dumps(sent[1].inputs)


def test_one_chapter_can_be_drafted_alone(store: LocalStore) -> None:
    repo = FakeRepo()
    answers({"questions": [item()]}, first=2)
    assert run(store, repo, "--chapter", "2") == 0
    assert [r["chapter"] for r in repo.rows] == [2]


@pytest.mark.parametrize("chapter", ["0", "3", "100", "x", "1.5"])
def test_a_chapter_that_does_not_exist_is_refused(
    store: LocalStore, chapter: str
) -> None:
    repo = FakeRepo()
    assert run(store, repo, "--chapter", chapter) == 2
    assert repo.rows == []


def test_drafting_again_replaces_the_draft_of_the_same_revision(
    store: LocalStore,
) -> None:
    repo = FakeRepo()
    answers({"questions": [item()]}, {"questions": [item()]})
    run(store, repo)
    reset_provider()  # a new run, with a new model answer for the same chapter
    answers({"questions": [item(question="A new one?")]})
    run(store, repo, "--chapter", "1")
    first = next(r for r in repo.rows if r["chapter"] == 1)
    assert first["revision"] == 1
    assert first["questions"][0]["question"] == "A new one?"
    assert len(repo.rows) == 2


def test_an_approved_chapter_is_not_drafted_again_here(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "approved"}]
    assert run(store, repo, "--chapter", "1") == 2
    assert "approved" in capsys.readouterr().err
    assert repo.rows == [{"revision": 1, "chapter": 1, "state": "approved"}]


def test_a_whole_lesson_run_keeps_the_approved_chapters_and_drafts_the_rest(
    store: LocalStore,
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "approved"}]
    answers({"questions": [item()]}, first=2)
    assert run(store, repo) == 0
    states = {r["chapter"]: r["state"] for r in repo.rows}
    assert states == {1: "approved", 2: "draft"}


def test_stale_rows_start_the_next_revision(store: LocalStore) -> None:
    repo = FakeRepo()
    repo.rows = [
        {"revision": 1, "chapter": 1, "state": "stale"},
        {"revision": 1, "chapter": 2, "state": "stale"},
    ]
    answers({"questions": [item()]}, {"questions": [item()]})
    assert run(store, repo) == 0
    fresh = sorted(
        (r for r in repo.rows if r["state"] == "draft"), key=lambda r: r["chapter"]
    )
    assert {r["revision"] for r in fresh} == {2}
    assert fresh[0]["idnumber"].endswith("-r2-01")


def test_a_chapter_that_fails_leaves_the_others_and_the_exit_code_says_so(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    answers({"questions": [{"question": "bad"}]}, {"questions": [item()]})
    assert run(store, repo) == 1
    assert [r["chapter"] for r in repo.rows] == [2]
    assert "Chapter 1" in capsys.readouterr().out


@pytest.mark.parametrize("which", ["ready", "approved"])
def test_only_an_approved_lesson_is_drafted(
    store: LocalStore, which: str, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo(ready=which != "ready", approved=which != "approved")
    assert run(store, repo) == 2
    assert "approved" in capsys.readouterr().err
    assert repo.rows == []


def test_an_unknown_lesson_is_refused(store: LocalStore) -> None:
    repo = FakeRepo()
    repo.known = False
    assert run(store, repo) == 2


@pytest.mark.parametrize(
    "folder", ["", "courses", "courses/a/b", "../x/y/z/w", "courses/A/b/c", "x/a/b/c"]
)
def test_a_name_that_is_not_a_lesson_folder_is_refused(
    store: LocalStore, folder: str
) -> None:
    code = cli.main(
        [folder], env=ON, store=store, repository=FakeRepo(), log_calls=False
    )
    assert code == 2


def test_a_dry_run_calls_no_model_and_writes_nothing(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    fake = answers({"questions": [item()]})
    assert run(store, repo, "--dry-run") == 0
    assert repo.rows == [] and not fake.requests
    out = capsys.readouterr().out
    assert "2 chapters" in out and "Setup" not in out and WORDS not in out


def test_check_reports_a_chapter_without_questions(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    assert run(store, repo, "--check") == 1
    assert "Chapter 2" in capsys.readouterr().out


def test_check_is_zero_when_every_chapter_has_questions(store: LocalStore) -> None:
    repo = FakeRepo()
    repo.rows = [
        {"revision": 1, "chapter": 1, "state": "draft"},
        {"revision": 1, "chapter": 2, "state": "approved"},
    ]
    assert run(store, repo, "--check") == 0


def test_check_calls_no_model_and_writes_nothing(store: LocalStore) -> None:
    repo = FakeRepo()
    fake = answers({"questions": [item()]})
    run(store, repo, "--check")
    assert repo.rows == [] and not fake.requests


def test_remove_deletes_the_lessons_rows(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    assert run(store, repo, "--remove") == 0
    assert repo.rows == [] and repo.removed == 1
    assert "1" in capsys.readouterr().out


def test_remove_with_dry_run_deletes_nothing(store: LocalStore) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    assert run(store, repo, "--remove", "--dry-run") == 0
    assert len(repo.rows) == 1


def test_remove_and_check_together_are_refused(store: LocalStore) -> None:
    assert run(store, FakeRepo(), "--remove", "--check") == 2


def test_a_lesson_with_no_chapters_file_is_refused(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = LocalStore(tmp_path / "empty")
    assert run(empty, FakeRepo()) == 2
    assert "chapters.json" in capsys.readouterr().err


def test_more_than_99_chapters_are_refused(store: LocalStore) -> None:
    many = [{"start": i, "end": i + 0.5, "title": f"C{i}"} for i in range(100)]
    store.put_bytes(f"{FOLDER}/chapters.json", json.dumps(many).encode())
    assert run(store, FakeRepo()) == 2


def test_a_config_file_gives_the_options(store: LocalStore, tmp_path: Path) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\n", encoding="utf-8")
    repo = FakeRepo()
    fake = answers({"questions": [item()]})
    assert run(store, repo, "--config", str(config)) == 0
    assert repo.rows == [] and not fake.requests


@pytest.mark.parametrize("text", ["nope: 1\n", "dry-run: maybe\n", "- a\n", "a: [\n"])
def test_a_bad_config_is_refused_without_quoting_it(
    store: LocalStore, tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "c.yaml"
    config.write_text(text, encoding="utf-8")
    assert run(store, FakeRepo(), "--config", str(config)) == 2
    assert text.strip() not in capsys.readouterr().err


def test_no_message_holds_lesson_text(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    answers({"questions": [{"question": "bad"}]}, {"questions": [{"question": "bad"}]})
    run(store, FakeRepo())
    captured = capsys.readouterr()
    assert WORDS not in captured.out + captured.err
    assert "Setup" not in captured.out + captured.err


def test_the_question_count_setting_reaches_the_model(store: LocalStore) -> None:
    fake = answers({"questions": [item()]}, {"questions": [item()]}, count=5)
    run(store, FakeRepo(), env={**ON, "VIDEO_CHECKPOINT_QUESTIONS": "5"})
    sent = [call for call in fake.requests if call.task == step.TASK]
    assert sent[0].inputs["max_questions"] == 5


def test_a_bad_question_count_stops_before_any_call(store: LocalStore) -> None:
    fake = answers({"questions": [item()]})
    assert run(store, FakeRepo(), env={**ON, "VIDEO_CHECKPOINT_QUESTIONS": "0"}) == 2
    assert not fake.requests


def test_the_command_has_the_standard_options(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit):
        cli.main(["--help"], env=ON)
    out = capsys.readouterr().out
    for option in ("--dry-run", "--check", "--remove", "--config", "--chapter"):
        assert option in out


def test_the_flag_check_reads_only_the_exact_word_true() -> None:
    assert drafting.enabled({"FEATURE_CHECKPOINTS": "true"})
    assert drafting.enabled({"FEATURE_CHECKPOINTS": " TRUE "})
    assert not drafting.enabled({})


@pytest.mark.parametrize("which", ["ready", "approved"])
def test_remove_works_even_when_the_lesson_is_no_longer_approved_or_ready(
    store: LocalStore, which: str
) -> None:
    repo = FakeRepo(ready=which != "ready", approved=which != "approved")
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    assert run(store, repo, "--remove") == 0
    assert repo.rows == [] and repo.removed == 1


def test_remove_does_not_open_the_media_store(
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    code = cli.main([FOLDER, "--remove"], env=ON, repository=repo, log_calls=False)
    assert code == 0 and repo.rows == []


def test_remove_still_needs_the_lesson_to_exist(store: LocalStore) -> None:
    repo = FakeRepo()
    repo.known = False
    assert run(store, repo, "--remove") == 2


def test_a_provider_failure_on_one_chapter_does_not_stop_the_others(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    fake = answers({"questions": [item()]}, {"questions": [item()]})
    fake.fail_next(ProviderUnavailable("PRIVATE-PROVIDER-DETAIL"))
    assert run(store, repo) == 1
    assert [r["chapter"] for r in repo.rows] == [2]
    out = capsys.readouterr()
    assert "Chapter 1" in out.out
    assert "PRIVATE-PROVIDER-DETAIL" not in out.out + out.err


def test_a_model_setting_error_on_a_chapter_is_recorded_and_the_rest_are_tried(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    repo = FakeRepo()
    answers({"questions": [item()]}, {"questions": [item()]})
    real = step.draft_questions
    calls: list[int] = []

    def flaky(inputs: dict[str, Any]) -> Any:
        calls.append(1)
        if len(calls) == 1:
            raise ModelConfigError("PRIVATE-SETTING-DETAIL")
        return real(inputs)

    monkeypatch.setattr(step, "draft_questions", flaky)
    assert run(store, repo) == 1
    assert len(calls) == 2 and [r["chapter"] for r in repo.rows] == [2]
    out = capsys.readouterr()
    assert "PRIVATE-SETTING-DETAIL" not in out.out + out.err


SECRET_TITLE = "PRIVATE-CHAPTER-TITLE"


def test_a_model_error_at_the_top_level_shows_only_its_type(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from video.checkpoints import drafting

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise ProviderUnavailable("PRIVATE-PROVIDER-DETAIL")

    monkeypatch.setattr(drafting, "draft_lesson", boom)
    assert run(store, FakeRepo()) == 2
    shown = capsys.readouterr()
    assert "PRIVATE-PROVIDER-DETAIL" not in shown.out + shown.err
    assert "ProviderUnavailable" in shown.err


def test_a_model_setting_error_at_the_top_level_shows_only_its_type(
    store: LocalStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from video.checkpoints import drafting

    def boom(*args: Any, **kwargs: Any) -> Any:
        raise ModelConfigError("PRIVATE-SETTING-DETAIL")

    monkeypatch.setattr(drafting, "draft_lesson", boom)
    assert run(store, FakeRepo()) == 2
    shown = capsys.readouterr()
    assert "PRIVATE-SETTING-DETAIL" not in shown.out + shown.err


@pytest.mark.parametrize(
    "content",
    [
        b"not json PRIVATE-CHAPTER-TITLE",
        json.dumps([{"start": 9, "end": 5, "title": SECRET_TITLE}]).encode(),
        json.dumps({"title": SECRET_TITLE}).encode(),
    ],
)
def test_a_broken_chapters_file_is_refused_without_quoting_it_or_its_path(
    store: LocalStore, capsys: pytest.CaptureFixture[str], content: bytes
) -> None:
    store.put_bytes(f"{FOLDER}/chapters.json", content)
    assert run(store, FakeRepo()) == 2
    shown = capsys.readouterr()
    assert "PRIVATE-CHAPTER-TITLE" not in shown.out + shown.err
    assert FOLDER not in shown.out + shown.err


def test_a_missing_chapters_file_message_does_not_repeat_the_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    empty = LocalStore(tmp_path / "empty")
    assert run(empty, FakeRepo()) == 2
    shown = capsys.readouterr()
    assert FOLDER not in shown.out + shown.err and "chapters.json" in shown.err


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "c.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_command_line_can_turn_off_what_the_config_turned_on(
    store: LocalStore, tmp_path: Path
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    config = _config(tmp_path, "remove: true\n")
    assert run(store, repo, "--config", config, "--no-remove", "--check") == 1
    assert repo.rows != [] and repo.removed == 0


def test_the_command_line_can_turn_on_what_the_config_turned_off(
    store: LocalStore, tmp_path: Path
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    config = _config(tmp_path, "remove: false\n")
    assert run(store, repo, "--config", config, "--remove") == 0
    assert repo.rows == [] and repo.removed == 1


def test_the_command_line_can_turn_off_a_dry_run_from_the_config(
    store: LocalStore, tmp_path: Path
) -> None:
    repo = FakeRepo()
    answers({"questions": [item()]}, {"questions": [item()]})
    config = _config(tmp_path, "dry-run: true\n")
    assert run(store, repo, "--config", config, "--no-dry-run") == 0
    assert [r["chapter"] for r in repo.rows] == [1, 2]


def test_a_dry_run_remove_from_the_config_deletes_nothing_unless_the_command_line_says_so(
    store: LocalStore, tmp_path: Path
) -> None:
    repo = FakeRepo()
    repo.rows = [{"revision": 1, "chapter": 1, "state": "draft"}]
    config = _config(tmp_path, "remove: true\ndry-run: true\n")
    assert run(store, repo, "--config", config) == 0
    assert repo.rows != [] and repo.removed == 0
    assert run(store, repo, "--config", config, "--no-dry-run") == 0
    assert repo.rows == [] and repo.removed == 1


def test_the_dry_run_names_the_revision_it_would_use(
    store: LocalStore, capsys: pytest.CaptureFixture[str]
) -> None:
    repo = FakeRepo()
    repo.rows = [
        {"revision": 1, "chapter": 1, "state": "stale"},
        {"revision": 1, "chapter": 2, "state": "stale"},
    ]
    assert run(store, repo, "--dry-run") == 0
    out = capsys.readouterr().out
    assert "revision 2" in out and "the current" not in out
