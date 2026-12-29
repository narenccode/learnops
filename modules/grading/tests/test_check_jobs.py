"""FR-G-02: when check jobs are on, and which check config a course gets."""

import logging
import os
from pathlib import Path

import pytest

from grading import messages
from grading.check_config import MAX_BYTES
from grading.check_jobs import SandboxChecks, load_wait_s
from grading.jobs.queue import SettingsError

CONFIG = """schema: learnops.checks/v1
image: python312
commands:
  setup:
    argv: ["python", "-m", "compileall", "-q", "."]
    timeout_s: 60
"""


def test_off_unless_enabled(tmp_path: Path) -> None:
    assert SandboxChecks.from_env({"GRADING_CHECKS_DIR": str(tmp_path)}) is None
    on = SandboxChecks.from_env({"GRADING_SANDBOX_CHECKS_ENABLED": "true"})
    assert on == SandboxChecks(None)
    assert on.config("moodle53", "PY1") is None


def test_the_config_is_the_courses_own_file(tmp_path: Path) -> None:
    (tmp_path / "moodle53").mkdir()
    (tmp_path / "moodle53" / "T&1.yaml").write_text(CONFIG, encoding="utf-8")
    checks = SandboxChecks(tmp_path)
    found = checks.config("moodle53", "T&amp;1")  # as Moodle formats it for display
    assert found is not None and list(found.commands) == ["setup"]
    assert checks.config("moodle53", "other") is None


@pytest.mark.parametrize("name", ["", "../secret", "a/b", "a\\b"])
def test_a_course_name_cannot_leave_the_folder(tmp_path: Path, name: str) -> None:
    (tmp_path / "secret.yaml").write_text(CONFIG, encoding="utf-8")
    (tmp_path / "moodle53").mkdir()
    assert SandboxChecks(tmp_path).config("moodle53", name) is None


def site(tmp_path: Path) -> Path:
    folder = tmp_path / "moodle53"
    folder.mkdir()
    return folder


def test_a_link_is_not_followed(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "elsewhere.yaml").write_text(CONFIG, encoding="utf-8")
    try:
        os.symlink(tmp_path / "elsewhere.yaml", site(tmp_path) / "DEMO.yaml")
    except (OSError, NotImplementedError):
        pytest.skip("this machine does not allow links")
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert "not a plain file" in caplog.text


def test_a_folder_in_place_of_the_file_is_refused(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (site(tmp_path) / "DEMO.yaml").mkdir()
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert "not a plain file" in caplog.text


def test_a_file_over_the_limit_is_refused_and_the_log_says_so(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (site(tmp_path) / "DEMO.yaml").write_bytes(b"#" * (MAX_BYTES + 1))
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert "larger than" in caplog.text


def test_a_file_that_is_not_utf8_is_refused_and_the_log_says_so(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (site(tmp_path) / "DEMO.yaml").write_bytes(b"schema: \xff\xfe\n")
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert "UTF-8" in caplog.text


def test_a_broken_file_is_logged_with_the_field_to_fix_and_never_a_value(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    broken = CONFIG.replace("timeout_s: 60", "timeout_s: hunter2-pasted-by-mistake")
    (site(tmp_path) / "DEMO.yaml").write_text(broken, encoding="utf-8")
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert "timeout_s" in caplog.text
    assert "hunter2" not in caplog.text


def test_a_course_without_a_file_is_not_a_warning(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    site(tmp_path)
    with caplog.at_level(logging.WARNING):
        assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
    assert caplog.text == ""


def test_the_mentor_is_told_the_check_file_may_be_unusable_not_only_missing() -> None:
    text = messages.CHECK_COURSE_CHECKS_MISSING
    assert "usable" in text and "operator" in text


def test_the_wait_for_a_sandbox_is_bounded() -> None:
    assert load_wait_s({}) == 3600
    assert load_wait_s({"GRADING_SANDBOX_WAIT_S": "60"}) == 60
    for wrong in ("0", "86401", "soon", ""):
        with pytest.raises(SettingsError):
            load_wait_s({"GRADING_SANDBOX_WAIT_S": wrong})


def test_a_file_over_the_limit_is_not_even_opened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (site(tmp_path) / "DEMO.yaml").write_bytes(b"#" * (MAX_BYTES + 1))

    def opened(*_: object, **__: object) -> int:
        raise AssertionError("an oversize file was opened")

    monkeypatch.setattr("grading.check_jobs.os.open", opened)
    assert SandboxChecks(tmp_path).config("moodle53", "DEMO") is None
