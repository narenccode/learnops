"""`checker check` on a Moodle backup (FR-C-01, FR-C-04; checker design §6.2, §10)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from builders.test_mbz_builder import course_files, write  # reuse the backup maker
from checker import check
from checker.builders import build_mbz_model
from checker.cli import main


@pytest.fixture(autouse=True)
def site_timezone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")


def run(
    capsys: pytest.CaptureFixture[str], *argv: str
) -> tuple[int, dict[str, Any], str]:
    code = main(["check", *argv, "--json"])
    out = capsys.readouterr()
    return code, json.loads(out.out) if out.out else {}, out.err


def test_a_backup_is_checked_and_reported_as_mbz(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    backup = write(tmp_path / "demo-course.mbz", course_files())
    code, report, _ = run(capsys, str(backup))
    assert report["input"]["kind"] == "mbz"
    assert report["input"]["name"] == "demo-course"
    assert code == (1 if report["summary"]["errors"] else 0)


def test_the_backup_suffix_may_be_in_capitals(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    backup = write(tmp_path / "COURSE.MBZ", course_files())
    _, report, _ = run(capsys, str(backup))
    assert report["input"]["kind"] == "mbz"


def test_a_planted_error_in_a_backup_is_found(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    files = course_files()
    # CK-10: the week 1 task has its marking workflow off.
    files["activities/assign_11/assign.xml"] = files[
        "activities/assign_11/assign.xml"
    ].replace(
        "<markingworkflow>1</markingworkflow>", "<markingworkflow>0</markingworkflow>"
    )
    code, report, _ = run(capsys, str(write(tmp_path / "bad.mbz", files)))
    assert code == 1
    assert "CK-10" in [entry["rule"] for entry in report["findings"]]


def test_an_unreadable_backup_is_exit_2_not_a_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.mbz"
    broken.write_bytes(b"this is not a gzip tar")
    code, report, err = run(capsys, str(broken))
    assert code == 2 and report == {}
    assert "backup" in err.lower()


def test_a_backup_over_the_limit_is_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    backup = write(tmp_path / "demo.mbz", course_files())
    monkeypatch.setenv("CHECKER_MAX_ARCHIVE_ENTRIES", "3")
    code, report, err = run(capsys, str(backup))
    assert code == 2 and report == {}
    assert "CHECKER_MAX_ARCHIVE_ENTRIES" in err


@pytest.mark.parametrize("value", ["0", "-1", "ten", "1.5", "\u0663"])
def test_a_bad_limit_setting_is_exit_2(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    backup = write(tmp_path / "demo.mbz", course_files())
    monkeypatch.setenv("CHECKER_MAX_UNPACKED_MB", value)
    code, report, err = run(capsys, str(backup))
    assert code == 2 and report == {}
    assert "CHECKER_MAX_UNPACKED_MB must be a whole number above zero" in err


def test_input_that_is_not_a_package_folder_or_backup_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "course.zip"
    other.write_bytes(b"x")
    for argument in (str(tmp_path / "missing.mbz"), str(other)):
        assert main(["check", argument]) == 2
        out = capsys.readouterr()
        assert out.out == "" and ".mbz" in out.err


@pytest.mark.parametrize("value", ["abc", "0", "-1", "nan", "inf", "1000001"])
def test_a_target_that_is_not_a_positive_number_is_a_usage_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], value: str
) -> None:
    path = tmp_path / "c.mbz"
    path.write_bytes(b"")
    assert main(["check", str(path), f"--target-points={value}"]) == 2
    assert "--target-points" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("target", "state"), [(None, "not checked"), ("999", "finding")]
)
def test_ck03_on_a_backup_is_judged_only_against_a_given_target(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], target: str | None, state: str
) -> None:
    path = write(tmp_path / "c.mbz", course_files())
    extra = [] if target is None else ["--target-points", target]
    main(["check", str(path), "--json", *extra])
    report = json.loads(capsys.readouterr().out)
    found = [f for f in report["findings"] if f["rule"] == "CK-03"]
    skipped = [e for e in report["not_checked"] if e["rule"] == "CK-03"]
    assert (bool(found), bool(skipped)) == (state == "finding", state == "not checked")


def test_a_package_takes_no_target(capsys: pytest.CaptureFixture[str]) -> None:
    sample = Path(__file__).parents[3] / "testdata" / "b8-2-sample-course" / "package"
    assert main(["check", str(sample), "--target-points", "100"]) == 2
    assert "--target-points" in capsys.readouterr().err


def test_the_run_date_of_a_backup_reaches_the_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    seen: list[Any] = []
    real = check.run_rules

    def spy(model: Any, reference: Any = None, *, as_of: Any = None) -> Any:
        seen.append(as_of)
        return real(model, reference, as_of=as_of)

    monkeypatch.setattr(check, "run_rules", spy)
    path = write(tmp_path / "c.mbz", course_files())
    run(capsys, str(path), "--as-of", "2020-05-17")
    assert [str(day) for day in seen] == ["2020-05-17"]


def test_a_backup_gets_the_template_model_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    backup = write(tmp_path / "c.mbz", course_files())
    template = tmp_path / "template.json"
    model = build_mbz_model(backup).model
    template.write_text(json.dumps(model, default=float), encoding="utf-8")
    seen: list[Any] = []
    real = check.run_rules

    def spy(built: Any, reference: Any = None, **options: Any) -> Any:
        seen.append(reference)
        return real(built, reference, **options)

    monkeypatch.setattr(check, "run_rules", spy)
    run(capsys, str(backup), "--reference-model", str(template))
    assert seen[0] is not None
    assert seen[0]["course"]["shortname"] == model["course"]["shortname"]
