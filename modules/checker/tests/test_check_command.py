"""`checker check` on a course package folder (FR-C-04; checker design §3.6, §6.2, §11.3)."""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import shutil
import sys
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
import yaml

from checker import check
from checker.builders import BuiltModel, build_package_model
from checker.cli import main

REPO_ROOT = Path(__file__).resolve().parents[3]
SAMPLE = REPO_ROOT / "testdata" / "b8-2-sample-course" / "package"
PLANTED = REPO_ROOT / "testdata" / "b8-3-planted-errors"
ANSWERS = yaml.safe_load((PLANTED / "answer.yaml").read_text(encoding="utf-8"))
B1_CASES = ANSWERS["cases"]


@pytest.fixture(autouse=True)
def site_timezone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")


def run(
    capsys: pytest.CaptureFixture[str], *argv: str
) -> tuple[int, dict[str, Any], str]:
    code = main(["check", *argv, "--json"])
    out = capsys.readouterr()
    return code, json.loads(out.out) if out.out else {}, out.err


def rules_of(entries: list[dict[str, Any]]) -> list[str]:
    return [entry["rule"] for entry in entries]


def test_the_sample_package_has_no_finding_and_is_never_called_clean(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, report, _ = run(capsys, str(SAMPLE))
    assert code == 0
    assert report["findings"] == []
    assert report["input"]["kind"] == "package"
    assert report["summary"]["errors"] == 0
    assert report["summary"]["not_checked"] == len(report["not_checked"]) > 0
    main(["check", str(SAMPLE)])
    text = capsys.readouterr().out
    assert text.splitlines()[-1].startswith("0 errors, ")
    assert "clean" not in text.lower()


def test_rules_that_are_not_built_are_listed_as_not_checked(
    capsys: pytest.CaptureFixture[str],
) -> None:
    _, report, _ = run(capsys, str(SAMPLE))
    listed = {
        entry["rule"]: entry["reason_code"]
        for entry in report["not_checked"]
        if entry["reason_code"] == check.REASON_RULE_NOT_BUILT
    }
    # Written out on purpose: a rule must be removed here in the pull request that builds it.
    assert set(listed) == {"CK-01", "CK-02"}


@pytest.mark.parametrize("case", B1_CASES, ids=[c["id"] for c in B1_CASES])
def test_a_package_that_fails_b1_reports_only_the_b1_errors(
    case: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    code, report, _ = run(capsys, str(PLANTED / case["package"]))
    assert code == case["expected_exit_code"] == 1
    assert rules_of(report["findings"]) == [e["code"] for e in case["errors"]]
    assert report["summary"]["errors"] == case["expected_error_count"]
    for expected, finding in zip(case["errors"], report["findings"]):
        assert expected["rule"] in finding["message"]
        assert finding["fix_hint"]
    # No CK finding for a package that fails B1, and every CK rule is listed once.
    assert rules_of(report["not_checked"]) == list(check.CK_RULES)
    assert {e["reason_code"] for e in report["not_checked"]} == {
        check.REASON_PACKAGE_FAILED_B1
    }
    assert report["summary"]["not_checked"] == len(report["not_checked"])


@pytest.mark.parametrize(
    ("variant", "rule"),
    [
        ("ck-03-points-total-mismatch", "CK-03"),
        ("ck-09-marking-table-sum", "CK-09"),
        ("ck-12-full-url-media", "CK-12"),
    ],
)
def test_a_planted_error_is_reported_with_exit_1(
    variant: str, rule: str, capsys: pytest.CaptureFixture[str]
) -> None:
    code, report, _ = run(capsys, str(PLANTED / variant / "package"))
    assert code == 1
    assert rules_of(report["findings"]) == [rule]
    assert report["findings"][0]["fix_hint"]


def test_not_checked_alone_does_not_change_the_exit_code(
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, report, _ = run(capsys, str(SAMPLE))
    assert report["summary"]["not_checked"] > 0
    assert code == 0


def test_a_name_the_builder_could_not_resolve_is_not_checked(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def build(*args: Any, **kwargs: Any) -> BuiltModel:
        built = build_package_model(*args, **kwargs)
        return BuiltModel(built.model, unresolved=("template-activity", "second-one"))

    monkeypatch.setattr(check, "build_package_model", build)
    _, report, _ = run(capsys, str(SAMPLE))
    entries = [
        e
        for e in report["not_checked"]
        if e["reason_code"] == check.REASON_UNRESOLVED_NAME
    ]
    assert len(entries) == 2
    assert "template-activity" in entries[0]["reason"] + entries[1]["reason"]
    # The report's shape for CK-01: once as "not built", plus once for each name it could not judge.
    assert sorted(
        e["reason_code"] for e in report["not_checked"] if e["rule"] == "CK-01"
    ) == [
        check.REASON_RULE_NOT_BUILT,
        check.REASON_UNRESOLVED_NAME,
        check.REASON_UNRESOLVED_NAME,
    ]


def test_a_folder_called_package_is_named_by_its_parent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, report, _ = run(capsys, str(PLANTED / "ck-03-points-total-mismatch" / "package"))
    assert report["input"]["name"] == "ck-03-points-total-mismatch"
    copy = tmp_path / "my-course"
    shutil.copytree(SAMPLE, copy)
    _, report, _ = run(capsys, str(copy))
    assert report["input"]["name"] == "my-course"


def test_as_of_is_the_run_date(capsys: pytest.CaptureFixture[str]) -> None:
    _, report, _ = run(capsys, str(SAMPLE), "--as-of", "2026-12-03")
    assert report["input"]["run_date"] == "2026-12-03"


def test_the_default_run_date_is_today_in_the_site_time_zone(
    capsys: pytest.CaptureFixture[str],
) -> None:
    before = datetime.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    _, report, _ = run(capsys, str(SAMPLE))
    after = datetime.datetime.now(ZoneInfo("Asia/Kolkata")).date()
    assert report["input"]["run_date"] in (before.isoformat(), after.isoformat())


def test_the_text_report_is_the_default_and_json_is_a_flag(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["check", str(SAMPLE)]) == 0
    text = capsys.readouterr().out
    assert text.startswith("Course checker ")
    with pytest.raises(json.JSONDecodeError):
        json.loads(text)


def test_json_can_come_from_the_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "checker.yaml"
    config.write_text("json: true\n", encoding="utf-8")
    assert main(["check", str(SAMPLE), "--config", str(config)]) == 0
    assert json.loads(capsys.readouterr().out)["input"]["kind"] == "package"


def test_nothing_is_written(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    copy = tmp_path / "course"
    shutil.copytree(PLANTED / "ck-03-points-total-mismatch" / "package", copy)

    def fingerprint() -> dict[str, str]:
        return {
            str(p.relative_to(tmp_path)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(tmp_path.rglob("*"))
            if p.is_file()
        }

    before = fingerprint()
    assert main(["check", str(copy)]) == 1
    capsys.readouterr()
    assert fingerprint() == before


def test_a_console_that_is_not_utf8_does_not_crash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = tmp_path / "ಕನ್ನಡ"
    shutil.copytree(SAMPLE, folder)
    raw = io.BytesIO()
    console = io.TextIOWrapper(raw, encoding="cp1252", errors="strict")
    monkeypatch.setattr(sys, "stdout", console)
    assert main(["check", str(folder)]) == 0
    console.flush()
    assert "ಕನ್ನಡ" in raw.getvalue().decode("utf-8")


@pytest.mark.parametrize(
    ("env", "fragment"),
    [(None, "SITE_TIMEZONE"), ("Mars/Olympus", "Mars/Olympus")],
)
def test_a_missing_or_wrong_time_zone_is_an_error_not_a_result(
    env: str | None,
    fragment: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    if env is None:
        monkeypatch.delenv("SITE_TIMEZONE")
    else:
        monkeypatch.setenv("SITE_TIMEZONE", env)
    assert main(["check", str(SAMPLE)]) == 2
    out = capsys.readouterr()
    assert out.out == "" and fragment in out.err


def test_input_that_is_not_a_package_folder_is_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "course.zip"
    other.write_bytes(b"not a folder")
    for argument in (str(tmp_path / "missing"), str(other)):
        assert main(["check", argument]) == 2
        out = capsys.readouterr()
        assert out.out == "" and "package folder" in out.err and ".mbz" in out.err


def test_dry_run_reads_nothing_and_says_it_is_built(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["check", "does-not-exist", "--dry-run"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Dry run:") and "does-not-exist" in out
    assert "not built yet" not in out


def test_a_template_model_is_read_and_given_to_the_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    model = build_package_model(check.DirectorySource(SAMPLE), "Asia/Kolkata").model
    path = tmp_path / "template.json"
    path.write_text(json.dumps(model, default=float), encoding="utf-8")
    seen: list[Any] = []
    real = check.run_rules

    def spy(built: Any, reference: Any = None) -> Any:
        seen.append(reference)
        return real(built, reference)

    monkeypatch.setattr(check, "run_rules", spy)
    run(capsys, str(SAMPLE), "--reference-model", str(path))
    assert seen[0]["course"]["shortname"] == model["course"]["shortname"]


@pytest.mark.parametrize(
    "text", [None, "not json", "[]", "{}", pytest.param("[" * 100_000, id="deep")]
)
def test_a_template_model_that_cannot_be_read_is_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str | None
) -> None:
    path = tmp_path / "template.json"
    if text is not None:
        path.write_text(text, encoding="utf-8")
    assert main(["check", str(SAMPLE), "--reference-model", str(path)]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "template course model" in out.err


def test_a_lone_surrogate_in_a_title_still_gives_json() -> None:
    title = "a\ud800b"  # one lone surrogate character, as a broken backup can hold
    text = check._json_text({"name": title, "other": "\u0915"})
    text.encode("utf-8")  # would raise before the fix
    assert "\\ud800" in text and "\u0915" in text
    assert json.loads(text)["name"] == title
