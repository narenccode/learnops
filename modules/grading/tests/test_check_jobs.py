"""FR-G-02: when check jobs are on, and which check config a course gets."""

from pathlib import Path

import pytest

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


def test_the_wait_for_a_sandbox_is_bounded() -> None:
    assert load_wait_s({}) == 3600
    assert load_wait_s({"GRADING_SANDBOX_WAIT_S": "60"}) == 60
    for wrong in ("0", "86401", "soon", ""):
        with pytest.raises(SettingsError):
            load_wait_s({"GRADING_SANDBOX_WAIT_S": wrong})
