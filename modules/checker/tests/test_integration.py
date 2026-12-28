"""`checker integration`, the harness (FR-C-08), with a fake site: no Moodle, no Chromium."""

import json
import shlex
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest
from checker import integration, messages, smoke
from checker.accounts import ACCOUNTS, write_record
from checker.cli import main
from checker.roles import PageView, Profile, ViewFailed

ADDRESS = "http://secret-lab.invalid"
NEVER_SHOWN = "fixture-never-printed"


class FakeSite:
    """A lab with courses. Its role pages show what the shipped B8.2 expectations ask for."""

    def __init__(self) -> None:
        self.courses: dict[int, str] = {1: "TMP-R1-roles"}
        self.enrolled: list[tuple[int, str, str]] = []
        self.events: list[str] = []
        self.fail: str = ""
        self.closed = False
        self.accounts: Mapping[str, tuple[str, str]] = {}

    def _step(self, name: str) -> None:
        self.events.append(name)
        if self.fail == name:
            raise integration.StepFailed(f"browser step '{name}' failed (TimeoutError)")

    def require_admin(self) -> None:
        self._step("admin")

    def restore(self, backup: Path, shortname: str) -> int:
        if self.fail == "rejected":
            self.events.append("restore")
            raise integration.RestoreRejected(
                "Moodle refused the backup at the step 'x'."
            )
        self._step("restore")
        course_id = 10 + len(self.courses)
        self.courses[course_id] = shortname
        if self.fail == "after-create":
            raise integration.StepFailed("browser step 'restore' failed (TimeoutError)")
        return course_id

    def enrol(self, course_id: int, email: str, role_name: str) -> None:
        self._step("enrol")
        self.enrolled.append((course_id, email, role_name))

    def prepare(self, accounts: Mapping[str, tuple[str, str]]) -> None:
        self._step("sign-in")
        self.accounts = accounts

    def find_course(self, shortname: str) -> int | None:
        return next((i for i, n in self.courses.items() if n == shortname), None)

    def delete_course(self, course_id: int, shortname: str) -> None:
        self._step("delete")
        assert self.courses[course_id] == shortname
        del self.courses[course_id]

    def view(self, role: str, profile: Profile, course: str) -> PageView:
        if self.fail == "role":
            raise ViewFailed("browser step 'read the page' failed")
        pages = {
            "visitor": "Log in",
            "non_member": "enrol",
            "learner": "Week 1 guide Week 1 task Not available unless",
            "mentor": "Week 4 task Edit mode",
            "administrator": "Week 4 task Edit mode Site administration",
        }
        text = pages[role]
        full = text + (" Week 1 task Log in to" if role == "visitor" else "")
        full = full.replace(" Week 1 task", "") if role == "visitor" else full
        if role == "mentor":
            full += " Week 1 task"
        if role == "non_member":
            full += " Log in to"
        return PageView(text, full, b"png")

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    record = {
        a.role: {"username": a.username, "password": NEVER_SHOWN} for a in ACCOUNTS
    }
    accounts_file = tmp_path / "private" / "accounts.yaml"
    write_record(accounts_file, record)
    backup = tmp_path / "sample.mbz"
    backup.write_bytes(b"not really a backup")
    artefacts = tmp_path / "artefacts"
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")
    monkeypatch.setenv("CHECKER_MOODLE53_URL", ADDRESS)
    monkeypatch.setenv("CHECKER_TEST_ACCOUNTS_FILE", str(accounts_file))
    monkeypatch.setenv("CHECKER_ARTEFACT_DIR", str(artefacts))
    site = FakeSite()
    monkeypatch.setattr(integration, "open_site", lambda address, timeout: site)
    return {"backup": backup, "artefacts": artefacts, "site": site}


def run(lab: dict[str, Any], *extra: str) -> int:
    return main(["integration", "--backup", str(lab["backup"]), *extra])


def run_folder(lab: dict[str, Any]) -> Path:
    (folder,) = (lab["artefacts"] / "integration").iterdir()
    return folder


def report(lab: dict[str, Any]) -> dict[str, Any]:
    text = (run_folder(lab) / "report.json").read_text(encoding="utf-8")
    loaded: dict[str, Any] = json.loads(text)
    return loaded


def stages(lab: dict[str, Any]) -> dict[str, str]:
    return {s["name"]: s["status"] for s in report(lab)["stages"]}


def test_a_clean_run_restores_enrols_tests_and_writes_one_report(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab) == 0

    assert stages(lab) == {
        "build": "not run",
        "check": "pass",
        "restore": "pass",
        "enrol": "pass",
        "role tests": "pass",
        "grading smoke test": "not run",
        "video smoke test": "not run",
    }
    site: FakeSite = lab["site"]
    (course_id,) = set(site.courses) - {1}
    assert site.courses[course_id].startswith("TMP-R1-h-")
    assert [e[2] for e in site.enrolled] == ["Student", "Teacher"]
    assert site.closed
    assert report(lab)["result"] == "pass"
    assert (run_folder(lab) / "report.txt").exists()
    out = capsys.readouterr().out
    assert "build: not run" in out and "--build-id" in out
    assert "Release 2" not in out
    assert "checker integration --undo" in out


def test_the_report_holds_no_address_or_password(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    run(lab)
    everything = capsys.readouterr().out
    for file in run_folder(lab).iterdir():
        everything += file.read_text(encoding="utf-8")
    assert "secret-lab" not in everything and NEVER_SHOWN not in everything


def test_the_check_stage_reads_the_sample_course_and_saves_its_report(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab) == 0
    saved = json.loads((run_folder(lab) / "check.json").read_text(encoding="utf-8"))
    assert saved["input"]["name"] == "b8-2-sample-course"
    assert saved["summary"]["errors"] == 0
    assert "0 errors" in capsys.readouterr().out


def test_an_error_in_the_course_fails_the_run_but_the_other_stages_still_run(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    broken = tmp_path / "broken-course"
    broken.mkdir()
    (broken / "course.yaml").write_text("not: a course\n", encoding="utf-8")
    monkeypatch.setattr(integration, "SAMPLE_PACKAGE", broken)

    assert run(lab) == 1
    assert stages(lab)["check"] == "fail"
    assert stages(lab)["role tests"] == "pass"
    assert report(lab)["result"] == "fail"


def test_a_missing_time_zone_stops_the_run_before_any_sign_in(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SITE_TIMEZONE")
    assert run(lab) == 2
    assert lab["site"].events == []
    assert not (lab["artefacts"] / "integration").exists()


def test_a_failed_restore_stops_the_later_stages_and_exits_1(
    lab: dict[str, Any],
) -> None:
    lab["site"].fail = "restore"
    assert run(lab) == 1
    result = stages(lab)
    assert result["restore"] == "fail"
    assert result["enrol"] == result["role tests"] == "not run"
    assert report(lab)["result"] == "fail"


def test_a_failed_step_keeps_the_list_of_the_page_controls(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def restore(backup: Path, shortname: str) -> int:
        raise integration.StepFailed("failed", b"png", "input|text|a|b|shown|")

    monkeypatch.setattr(lab["site"], "restore", restore)
    assert run(lab) == 1
    kept = (run_folder(lab) / "failure-controls.txt").read_text(encoding="utf-8")
    assert kept.startswith("input|text|a")


def test_a_failing_role_check_makes_the_run_fail(lab: dict[str, Any]) -> None:
    lab["site"].fail = "role"
    assert run(lab) == 1
    assert stages(lab)["role tests"] == "fail"


def test_undo_deletes_exactly_the_courses_of_that_run_and_its_files(
    lab: dict[str, Any],
) -> None:
    run(lab)
    run_id = run_folder(lab).name
    site: FakeSite = lab["site"]
    assert len(site.courses) == 2

    assert main(["integration", "--undo", run_id, "--check"]) == 1
    assert len(site.courses) == 2
    assert main(["integration", "--undo", run_id]) == 0
    assert site.courses == {1: "TMP-R1-roles"}
    assert not (lab["artefacts"] / "integration" / run_id).exists()
    assert not list((lab["artefacts"] / "role-runs").iterdir())
    assert main(["integration", "--undo", run_id, "--check"]) == 0


def test_a_course_made_before_a_failure_is_still_found_and_deleted(
    lab: dict[str, Any],
) -> None:
    lab["site"].fail = "after-create"
    assert run(lab) == 1
    run_id = run_folder(lab).name
    lab["site"].fail = ""
    assert main(["integration", "--undo", run_id]) == 0
    assert lab["site"].courses == {1: "TMP-R1-roles"}


def test_a_course_that_cannot_be_deleted_stays_recorded(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    run(lab)
    run_id = run_folder(lab).name
    lab["site"].fail = "delete"
    assert main(["integration", "--undo", run_id]) == 1
    assert "TMP-R1-h-" in capsys.readouterr().out
    assert (lab["artefacts"] / "integration" / run_id).exists()
    assert main(["integration", "--check"]) == 1


def test_check_reports_the_site_and_leftover_courses_without_a_browser(
    lab: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(integration, "site_answers", lambda address: True)
    assert main(["integration", "--check"]) == 0
    run(lab)
    assert main(["integration", "--check"]) == 1
    assert "TMP-R1-h-" in capsys.readouterr().out
    assert lab["site"].events.count("admin") == 1


def test_a_run_needs_a_backup_file(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["integration"]) == 2
    assert "--backup" in capsys.readouterr().err
    lab["backup"].unlink()
    assert run(lab) == 2
    assert lab["site"].events == []


@pytest.mark.parametrize("bad", ["..", "../x", "integration-1"])
def test_undo_takes_only_a_run_id(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    assert main(["integration", "--undo", bad]) == 2
    assert messages.INTEGRATION_BAD_ID in "".join(capsys.readouterr())
    assert lab["site"].events == []


@pytest.mark.parametrize("field, value", [("shortname", "TMP-R1-roles"), ("id", "1")])
def test_undo_refuses_a_record_that_was_changed(
    lab: dict[str, Any], field: str, value: str
) -> None:
    run(lab)
    folder = run_folder(lab)
    record = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    record["courses"][0][field] = value
    (folder / "run.json").write_text(json.dumps(record), encoding="utf-8")
    courses, events = dict(lab["site"].courses), list(lab["site"].events)
    assert main(["integration", "--undo", folder.name]) == 2
    assert lab["site"].courses == courses and lab["site"].events == events
    assert folder.is_dir()


def test_dry_run_opens_nothing(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab, "--dry-run") == 0
    out = capsys.readouterr().out
    assert out.startswith("Dry run:") and "not built yet" not in out
    assert str(lab["backup"]) not in out
    assert lab["site"].events == [] and not lab["artefacts"].exists()


def test_stage_order_puts_enrolment_before_sign_in(lab: dict[str, Any]) -> None:
    run(lab)
    events = lab["site"].events
    assert events == ["admin", "restore", "enrol", "enrol", "sign-in"]


def test_the_open_site_hook_gets_the_stage_time_limit(
    lab: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[int] = []
    site: FakeSite = lab["site"]

    def opener(address: str, timeout: int) -> FakeSite:
        seen.append(timeout)
        return site

    monkeypatch.setattr(integration, "open_site", opener)
    monkeypatch.setenv("CHECKER_HARNESS_TIMEOUT_SECONDS", "90")
    run(lab)
    assert seen == [90]


BUILD = "0b6f2c1e-9d34-4a57-8e0a-5c1d7f3a9b42"


def build_result(lab: dict[str, Any]) -> dict[str, Any]:
    text = (run_folder(lab) / f"restore-{BUILD}-5.3.json").read_text(encoding="utf-8")
    loaded: dict[str, Any] = json.loads(text)
    return loaded


@pytest.fixture
def readable(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake backup is not a zip, so the build's own check is answered with the sample's."""
    monkeypatch.setattr(
        integration, "check_build", lambda backup: (integration.check_sample(), "")
    )


def test_a_studio_build_that_restores_writes_one_json_with_four_fields(
    lab: dict[str, Any], readable: None
) -> None:
    assert run(lab, "--build-id", BUILD) == 0

    assert stages(lab)["build"] == "pass"
    saved = build_result(lab)
    assert set(saved) == {"build_id", "moodle_version", "outcome", "message"}
    assert saved["build_id"] == BUILD
    assert saved["moodle_version"] == "5.3"
    assert saved["outcome"] == "passed"
    assert saved["message"].startswith("Course TMP-R1-h-")


def test_a_build_that_moodle_rejects_is_reported_failed(
    lab: dict[str, Any], readable: None
) -> None:
    lab["site"].fail = "rejected"
    assert run(lab, "--build-id", BUILD) == 1

    assert stages(lab)["build"] == "fail"
    saved = build_result(lab)
    assert saved["outcome"] == "failed"
    assert "refused" in saved["message"] and "secret-lab" not in saved["message"]


def test_a_harness_fault_writes_no_result_so_the_build_stays_pending(
    lab: dict[str, Any], readable: None
) -> None:
    lab["site"].fail = "restore"  # a timeout: Moodle did not say the backup is bad
    assert run(lab, "--build-id", BUILD) == 1

    assert stages(lab)["build"] == "fail"
    assert stages(lab)["restore"] == "fail"
    assert not list(run_folder(lab).glob("restore-*.json"))


def test_a_course_id_not_found_after_the_restore_writes_no_result(
    lab: dict[str, Any], readable: None
) -> None:
    lab["site"].fail = "after-create"
    assert run(lab, "--build-id", BUILD) == 1

    assert not list(run_folder(lab).glob("restore-*.json"))


def test_a_build_the_checker_cannot_read_fails_the_check_but_is_still_restored(
    lab: dict[str, Any],
) -> None:
    assert run(lab, "--build-id", BUILD) == 1

    result = stages(lab)
    assert result["check"] == "fail"
    assert result["restore"] == result["build"] == "pass"
    assert build_result(lab)["outcome"] == "passed"


def test_a_run_without_a_build_id_writes_no_build_result(lab: dict[str, Any]) -> None:
    assert run(lab) == 0
    assert not list(run_folder(lab).glob("restore-*.json"))
    assert stages(lab)["build"] == "not run"


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "_x", "x" * 65, "a b"])
def test_a_build_id_that_is_not_a_plain_id_stops_the_run_before_any_sign_in(
    lab: dict[str, Any], bad: str
) -> None:
    assert run(lab, "--build-id", bad) == 2
    assert lab["site"].events == []
    assert not (lab["artefacts"] / "integration").exists()


def test_a_studio_build_run_names_the_backup_not_the_sample_package(
    lab: dict[str, Any], readable: None, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab, "--build-id", BUILD) == 0
    out = capsys.readouterr().out
    assert "Studio backup:" in out
    assert "sample package" not in out


def test_a_run_without_a_build_id_still_names_the_sample_package(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab) == 0
    assert "B8.2 sample package:" in capsys.readouterr().out


@pytest.mark.parametrize("failed_step", ["", "restore"])
def test_the_smoke_commands_are_stages_of_the_run(
    lab: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failed_step: str,
) -> None:
    """Through the harness itself: status, the restored course's id and the time limit reach each
    command, and they still run after an earlier stage failed."""
    stand_in = tmp_path / "smoke.py"
    stand_in.write_text(
        "import json, os, sys\n"
        "status, code = sys.argv[1], int(sys.argv[2])\n"
        "course = os.environ.get('GRADING_SMOKE_COURSE', '')\n"
        "print(json.dumps({'status': status, 'course': course}))\n"
        "sys.exit(code)\n",
        encoding="utf-8",
    )
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(stand_in))}"
    monkeypatch.setenv("CHECKER_GRADING_SMOKE_COMMAND", f"{command} fail 1")
    monkeypatch.setenv("CHECKER_VIDEO_SMOKE_COMMAND", f"{command} pass 0")
    monkeypatch.delenv("GRADING_SMOKE_COURSE", raising=False)
    monkeypatch.setenv("CHECKER_HARNESS_TIMEOUT_SECONDS", "60")
    seen: list[int] = []
    real = smoke.run_stage

    def recording(*args: Any, **kwargs: Any) -> tuple[str, str]:
        seen.append(kwargs["timeout"])
        return real(*args, **kwargs)

    monkeypatch.setattr(smoke, "run_stage", recording)
    lab["site"].fail = failed_step

    assert run(lab) == 1

    result = stages(lab)
    assert result["video smoke test"] == "pass"
    assert seen == [60, 60]
    if failed_step:  # no course was restored, so Grading has none to look at
        assert result["grading smoke test"] == "not run"
    else:
        assert result["grading smoke test"] == "fail"
        saved = json.loads(
            (run_folder(lab) / "smoke-grading.json").read_text(encoding="utf-8")
        )
        (course_id,) = [i for i in lab["site"].courses if i != 1]
        assert saved["course"] == str(course_id)
