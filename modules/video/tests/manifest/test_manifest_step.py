"""FR-V-08: lesson.json written last, and cues.json. A fake ffprobe; no program is started."""

import json
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from fake_ffmpeg import FakeRunner, probe_json
from video import step_audit
from video.manifest import cli, step
from media_storage.base import StorageError
from media_storage.local import LocalStore

REPO = Path(__file__).resolve().parents[4]
SCHEMA = json.loads(
    (REPO / "contracts" / "lesson-manifest.v1.schema.json").read_text(encoding="utf-8")
)
LESSON = "courses/intro/01-basics/02-branches"
DB = {"VIDEO_DATABASE_URL": "postgresql://unused"}
META = {
    "provider": "fake",
    "model": "fake-speech",
    "duration_s": 90.0,
    "latency_ms": 1,
    "cost_estimate": 0.0,
}
REQUIRED: dict[str, bytes] = {
    "720p.mp4": b"fake-video",
    "poster.jpg": b"fake-poster",
    "captions.en.vtt": b"WEBVTT\n",
    "transcript.en.json": json.dumps({"segments": [], "meta": META}).encode(),
    "chapters.json": b'[{"start": 0, "end": 90, "title": "All"}]',
}


class RecordingStore(LocalStore):
    def __init__(self, root: Path) -> None:
        super().__init__(root)
        self.writes: list[str] = []

    def put_bytes(self, key: str, data: bytes) -> None:
        self.writes.append(key.rsplit("/", 1)[-1])
        super().put_bytes(key, data)


@pytest.fixture
def store(tmp_path: Path) -> RecordingStore:
    media = RecordingStore(tmp_path / "media")
    for name, data in REQUIRED.items():
        media.put_bytes(f"{LESSON}/{name}", data)
    media.writes.clear()
    return media


def runner(**probe: Any) -> FakeRunner:
    values: dict[str, Any] = {"width": 1280, "height": 720, "duration": 90.5, **probe}
    return FakeRunner({"video.mp4": probe_json(**values)})


def run(store: LocalStore, *args: str, fake: FakeRunner | None = None) -> int:
    return cli.main(
        [LESSON, "--title", "Branches", *args],
        store=store, runner=fake or runner(), env=DB, now=lambda: "2026-12-08T10:00:00Z",
    )  # fmt: skip


def manifest(store: LocalStore) -> Any:
    return json.loads(store.read_bytes(f"{LESSON}/lesson.json"))


def valid(document: Any) -> bool:
    return Draft202012Validator(SCHEMA, format_checker=FormatChecker()).is_valid(
        document
    )


def test_writes_cues_then_a_valid_manifest_last(store: RecordingStore) -> None:
    assert run(store) == 0
    assert store.writes == ["cues.json", "lesson.json"]
    assert json.loads(store.read_bytes(f"{LESSON}/cues.json")) == []
    document = manifest(store)
    assert valid(document)
    assert document["course_slug"] == "intro"
    assert document["lesson_id"] == "01-basics/02-branches"
    assert document["duration_s"] == 90.5
    assert document["tracks"] == [{"role": "main", "file": "720p.mp4", "height": 720}]
    assert document["cues"] == "cues.json"
    assert "slides" not in document and "summary" not in document


def test_optional_files_are_listed_when_present(store: RecordingStore) -> None:
    extra = {
        "360p.mp4": b"low",
        "camera.mp4": b"camera",
        "screen.mp4": b"screen",
        "summary.en.md": b"A summary.\n",
        "slides.json": b'[{"t": 0, "thumb": "slides/001.jpg"}]',
        "slides/001.jpg": b"thumb",
        "cues.json": b'[{"t": 1, "type": "h5p", "ref": "quiz-1", "label": "Check"}]',
    }
    for name, data in extra.items():
        store.put_bytes(f"{LESSON}/{name}", data)
    store.writes.clear()
    assert run(store) == 0
    document = manifest(store)
    assert valid(document)
    assert [t["role"] for t in document["tracks"]] == [
        "main",
        "main-low",
        "camera",
        "screen",
    ]
    assert (document["slides"], document["summary"]) == ("slides.json", "summary.en.md")
    assert store.writes == ["lesson.json"]  # an existing cues.json is never replaced


@pytest.mark.parametrize("missing", sorted(REQUIRED))
def test_a_missing_required_file_writes_nothing(
    store: RecordingStore, missing: str, capsys: pytest.CaptureFixture[str]
) -> None:
    store.delete(f"{LESSON}/{missing}")
    assert run(store) == 2
    assert store.writes == []
    assert missing in capsys.readouterr().err


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("captions.en.vtt", b"not captions"),
        ("transcript.en.json", b"{}"),
        ("chapters.json", b'[{"start": 5, "end": 1, "title": "x"}]'),
        ("chapters.json", b'[{"start": 0, "end": 91, "title": "past the end"}]'),
        ("slides.json", b'[{"t": 0, "thumb": "slides/009.jpg"}]'),
        ("cues.json", b'[{"t": 500, "type": "h5p", "ref": "a", "label": "late"}]'),
        ("cues.json", b"{}"),
        ("summary.en.md", b"  \n"),
    ],
)
def test_an_invalid_file_writes_nothing(
    store: RecordingStore, name: str, data: bytes
) -> None:
    store.put_bytes(f"{LESSON}/{name}", data)
    store.writes.clear()
    assert run(store) == 2
    assert store.writes == []


@pytest.mark.parametrize(
    "probe",
    [
        {"height": 1080},
        {"width": 960},
        {"video": "hevc"},
        {"audio": None},
        {"audio": "mp3"},
    ],
)
def test_a_main_track_that_is_not_720p_h264_aac_is_refused(
    store: RecordingStore, probe: dict[str, Any]
) -> None:
    assert run(store, fake=runner(**probe)) == 2
    assert store.writes == []


def test_a_published_lesson_is_not_rewritten(store: RecordingStore) -> None:
    assert run(store) == 0
    before = store.read_bytes(f"{LESSON}/lesson.json")
    assert run(store) == 2
    assert run(store, "--dry-run") == 2
    assert store.read_bytes(f"{LESSON}/lesson.json") == before


def test_dry_run_writes_nothing_but_checks_everything(store: RecordingStore) -> None:
    assert run(store, "--dry-run") == 0
    assert store.writes == []
    store.delete(f"{LESSON}/poster.jpg")
    assert run(store, "--dry-run") == 2


def test_check_reads_only(store: RecordingStore) -> None:
    assert run(store, "--check") == 1
    assert run(store) == 0
    store.writes.clear()
    assert run(store, "--check") == 0
    store.delete(f"{LESSON}/chapters.json")
    assert run(store, "--check") == 1
    assert store.writes == []


@pytest.mark.parametrize(
    "lesson", ["other/intro/a/b", "courses/Intro/a/b", "courses/intro/a"]
)
def test_a_folder_that_is_not_a_lesson_path_is_refused(
    store: RecordingStore, lesson: str
) -> None:
    code = cli.main([lesson, "--title", "x"], store=store, runner=runner(), env=DB)
    assert code == 2


def test_title_is_required_and_config_can_give_it(
    store: RecordingStore, tmp_path: Path
) -> None:
    assert cli.main([LESSON], store=store, runner=runner(), env=DB) == 2
    config = tmp_path / "manifest.yaml"
    config.write_text(f"lesson: {LESSON}\ntitle: From file\n", encoding="utf-8")
    args = ["--config", str(config)]
    assert cli.main(args, store=store, runner=runner(), env=DB) == 0
    assert manifest(store)["title"] == "From file"


@pytest.mark.parametrize(
    "content",
    [
        b"dry-run: true\ndry-run: false\n",  # the last value would switch the dry run off
        b"lesson: \xff\xfe\n",  # not UTF-8
        b"dry-run: !!bool s3cretvalue\n",  # the YAML loader itself fails
        b"check: !!timestamp s3cretvalue\n",
        b"s3cretvalue: true\n",  # a value pasted where a key goes
    ],
    ids=["repeated-key", "not-utf8", "bad-bool", "bad-timestamp", "unknown-key"],
)
def test_a_hostile_config_file_changes_nothing_and_shows_nothing_from_it(
    tmp_path: Path, content: bytes, capsys: pytest.CaptureFixture[str]
) -> None:
    media = LocalStore(tmp_path / "media")
    config = tmp_path / "step.yaml"
    config.write_bytes(content)
    assert cli.main([LESSON, "--config", str(config)], store=media, env=DB) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "config" in output.err.lower()
    assert not media.exists(f"{LESSON}/lesson.json")


def test_an_unexpected_error_is_exit_2_without_its_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def boom(*args: object, **kwargs: object) -> None:
        raise RuntimeError("s3cretvalue")

    monkeypatch.setattr(step, "build", boom)
    media = LocalStore(tmp_path / "media")
    assert cli.main([LESSON, "--title", "T", "--dry-run"], store=media, env=DB) == 2
    err = capsys.readouterr().err
    assert "s3cretvalue" not in err and "RuntimeError" in err


def test_a_storage_error_is_exit_2_without_its_text(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise StorageError("/srv/private/media/s3cretvalue")

    monkeypatch.setattr(step, "build", fail)
    media = LocalStore(tmp_path / "media")
    assert cli.main([LESSON, "--title", "T", "--dry-run"], store=media, env=DB) == 2
    output = capsys.readouterr()
    assert "s3cretvalue" not in output.out + output.err
    assert "storage settings" in output.err


def test_writing_is_audited_first_and_nothing_is_written_without_a_database(
    store: RecordingStore, audit: Any, capsys: pytest.CaptureFixture[str]
) -> None:
    args = [LESSON, "--title", "T"]
    assert cli.main(args, store=store, runner=runner(), env={}) == 2
    assert "VIDEO_DATABASE_URL" in capsys.readouterr().err
    assert not store.exists(f"{LESSON}/lesson.json") and audit.entries == []
    assert cli.main([*args, "--dry-run"], store=store, runner=runner(), env={}) == 0
    assert audit.entries == []
    assert run(store) == 0
    (entry,) = audit.entries
    assert entry[1:3] == ("system:video-manifest", "manifest.start")


def test_an_entry_that_cannot_be_saved_stops_the_write_without_the_drivers_text(
    store: RecordingStore,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    def refused(url: str) -> None:
        raise OSError("postgresql://user:s3cret@db")

    monkeypatch.setattr(step_audit, "_connect", refused)
    assert run(store) == 2
    assert "s3cret" not in capsys.readouterr().err
    assert not store.exists(f"{LESSON}/lesson.json")
