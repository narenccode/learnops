"""The module smoke-test stages of `checker integration` (FR-C-08), with stand-in commands."""

import json
import shlex
import sys
from pathlib import Path

import pytest
from checker import smoke

SESSION = "fixture-session-never-printed"
ECHO_COURSE = (
    "import os, json\n"
    "print(json.dumps({'status': 'pass', 'course': os.environ['GRADING_SMOKE_COURSE']}))\n"
)


def command(tmp_path: Path, body: str) -> str:
    script = tmp_path / "fake_smoke.py"
    script.write_text(body, encoding="utf-8")
    return shlex.join([sys.executable, str(script)])


def prints(status: str, code: int) -> str:
    line = json.dumps({"status": status, "steps": []})
    return f"import sys\nprint('progress')\nprint({line!r})\nsys.exit({code})\n"


@pytest.fixture(autouse=True)
def clean(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in (
        "CHECKER_VIDEO_SMOKE_COMMAND",
        "CHECKER_GRADING_SMOKE_COMMAND",
        "GRADING_SMOKE_COURSE",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("VIDEO_SMOKE_SESSION", SESSION)


def video(tmp_path: Path, timeout: int = 30) -> tuple[str, str]:
    return smoke.run_stage(smoke.VIDEO, tmp_path, course_id=None, timeout=timeout)


def grading(tmp_path: Path, course_id: int | None) -> tuple[str, str]:
    return smoke.run_stage(smoke.GRADING, tmp_path, course_id=course_id, timeout=30)


def test_without_a_command_the_stage_is_not_run(tmp_path: Path) -> None:
    status, detail = video(tmp_path)

    assert status == "not run"
    assert "CHECKER_VIDEO_SMOKE_COMMAND" in detail


@pytest.mark.parametrize(("status", "code"), [("pass", 0), ("fail", 1), ("not run", 2)])
def test_the_commands_result_is_the_stages_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, status: str, code: int
) -> None:
    monkeypatch.setenv(
        "CHECKER_VIDEO_SMOKE_COMMAND", command(tmp_path, prints(status, code))
    )

    assert video(tmp_path)[0] == status
    saved = json.loads((tmp_path / "smoke-video.json").read_text(encoding="utf-8"))
    assert saved["status"] == status


@pytest.mark.parametrize(
    "body",
    [
        "print('no json here')\n",
        "",
        prints("pass", 1),  # the exit code and the status disagree
        prints("great", 0),
        prints("pass", 3),
        "print('[1]')\n",
    ],
)
def test_a_result_that_cannot_be_trusted_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str
) -> None:
    monkeypatch.setenv("CHECKER_VIDEO_SMOKE_COMMAND", command(tmp_path, body))

    assert video(tmp_path)[0] == "fail"
    assert not (tmp_path / "smoke-video.json").exists()


def test_a_command_that_runs_too_long_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = "import time\ntime.sleep(30)\n"
    monkeypatch.setenv("CHECKER_VIDEO_SMOKE_COMMAND", command(tmp_path, body))

    status, detail = video(tmp_path, timeout=1)

    assert status == "fail" and "1 seconds" in detail


@pytest.mark.parametrize("value", ["/no/such/program", 'python "unclosed'])
def test_a_command_that_cannot_start_fails_without_repeating_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("CHECKER_VIDEO_SMOKE_COMMAND", value)

    status, detail = video(tmp_path)

    assert status == "fail" and value not in detail


def test_the_session_and_the_commands_messages_never_reach_the_report(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    body = (
        "import os, sys, json\n"
        "session = os.environ['VIDEO_SMOKE_SESSION']\n"
        "print('lab detail', file=sys.stderr)\n"
        "print(json.dumps({'status': 'pass', 'oops': session}))\n"
    )
    monkeypatch.setenv("CHECKER_VIDEO_SMOKE_COMMAND", command(tmp_path, body))

    status, detail = video(tmp_path)

    assert status == "pass"
    assert SESSION not in detail and "lab detail" not in detail
    assert not (tmp_path / "smoke-video.json").exists()


@pytest.mark.parametrize(("preset", "expected"), [(None, "42"), ("7", "7")])
def test_grading_gets_the_restored_course_unless_one_is_set(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    preset: str | None,
    expected: str,
) -> None:
    monkeypatch.setenv("CHECKER_GRADING_SMOKE_COMMAND", command(tmp_path, ECHO_COURSE))
    if preset:
        monkeypatch.setenv("GRADING_SMOKE_COURSE", preset)

    status, detail = grading(tmp_path, course_id=42)

    assert status == "pass" and f"course {expected}" in detail
    saved = json.loads((tmp_path / "smoke-grading.json").read_text(encoding="utf-8"))
    assert saved["course"] == expected


def test_grading_is_not_run_when_there_is_no_course(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CHECKER_GRADING_SMOKE_COMMAND", command(tmp_path, ECHO_COURSE))

    assert grading(tmp_path, course_id=None)[0] == "not run"
