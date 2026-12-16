"""The checker on the B8.3 planted errors and the B8.2 sample (PRD C2.7: 100 %, no false errors).

The package variants are in the repository and always run. The `.mbz` variants are files of the
GitHub release `testdata-b8-3-v1`, which are never committed: set CHECKER_B83_DIR to the folder
that holds them, and put the B8.1 template where `testdata/b8-1-template-course/download.py` puts
it. Without both, those tests are skipped and show nothing about detection from a backup.

Only rules and idnumbers are compared, so a failure never prints what a backup file holds.
"""

from __future__ import annotations

import json
import os
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
import yaml

from checker.builders import build_mbz_model
from checker.cli import main

REPO = Path(__file__).resolve().parents[3]
B82 = REPO / "testdata" / "b8-2-sample-course" / "package"
B83 = REPO / "testdata" / "b8-3-planted-errors"
TEMPLATE = REPO / "testdata" / "b8-1-template-course" / "b8-1-template-course.v1.mbz"
FOLDER = os.environ.get("CHECKER_B83_DIR", "")

VARIANTS: list[dict[str, Any]] = yaml.safe_load(
    (B83 / "expected-findings.yaml").read_text(encoding="utf-8")
)["variants"]
PACKAGES = [v for v in VARIANTS if v["input_kind"] == "package"]
BACKUPS = [v for v in VARIANTS if v["input_kind"] == "mbz"]

COURSE_LEVEL = ("course.total_points", "course-completion-criteria")
# A backup names no section, so a section is recognised by its title.
SECTION_TITLES = {"wk-02, wk-03": "Week 2", "wk-03": "Week 3"}
# These two are compared with the B8.1 template, whose course has the merged total.
MERGED_RULES = ("CK-07", "CK-08")
# The v2 lab backups were built before assignments carried their marking table in Moodle, so
# CK-09 rightly says each task has none. Remove this when the files are built again (R1 lab).
UNMARKED = {("CK-09", f"wk-0{week}-task") for week in range(1, 5)}
BASELINES = {
    "b8-2-sample-course.temporary.v2.mbz": "100",
    "b8-2-merged-with-b8-1.temporary.v2.mbz": "200",
}

needs_backups = pytest.mark.skipif(
    not (FOLDER and TEMPLATE.is_file()),
    reason="CHECKER_B83_DIR or the B8.1 template is missing: backups not checked",
)


@pytest.fixture(autouse=True)
def timezone(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITE_TIMEZONE", "Asia/Kolkata")


@pytest.fixture(scope="module")
def reference(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The template course as a B2 model, for CK-07."""
    path = tmp_path_factory.mktemp("b81") / "template.json"
    model = build_mbz_model(TEMPLATE).model
    path.write_text(json.dumps(model, default=_number), encoding="utf-8")
    return path


def _number(value: object) -> float | str:
    return float(value) if isinstance(value, Decimal) else str(value)


def errors(capsys: pytest.CaptureFixture[str], *args: str) -> list[tuple[str, Any]]:
    """(rule, item) of every error of one `checker check`."""
    code = main(["check", *args, "--json"])
    assert code in (0, 1), "the check did not run"
    report = json.loads(capsys.readouterr().out)
    return [
        (finding["rule"], finding["item"])
        for finding in report["findings"]
        if finding["severity"] == "error"
    ]


def names(found: list[tuple[str, Any]]) -> set[tuple[str, str | None]]:
    return {
        (rule, None if item is None else item["idnumber"] or item["title"])
        for rule, item in found
    }


def assert_expected(variant: dict[str, Any], found: list[tuple[str, Any]]) -> None:
    """The planted error is reported where it was planted, and nothing unexpected is."""
    rule, element = variant["expected"]["rule"], variant["expected"]["element"]
    named = names(found)
    if element in COURSE_LEVEL:
        hit: set[tuple[str, str | None]] = {f for f in named if f == (rule, None)}
    elif element in SECTION_TITLES:
        start = SECTION_TITLES[element]
        hit = {(r, n) for r, n in named if r == rule and n and n.startswith(start)}
    else:
        hit = {found for found in named if found == (rule, element)}
    assert hit, f"{variant['id']}: {rule} on {element} not reported, got {named}"
    others = {(r, n) for r, n in named - hit if r not in variant["also_expected"]}
    assert not others, f"{variant['id']}: not expected: {others}"


def test_every_rule_has_a_planted_error() -> None:
    planted = {v["expected"]["rule"] for v in VARIANTS}
    assert planted == {f"CK-{number:02d}" for number in range(1, 14)}


def test_the_sample_course_package_has_no_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert errors(capsys, str(B82)) == []


@pytest.mark.parametrize("variant", PACKAGES, ids=lambda v: str(v["id"]))
def test_a_planted_error_in_a_package_is_found(
    variant: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert_expected(variant, errors(capsys, str(B83 / variant["id"] / "package")))


def backup_args(name: str, total: str, reference: Path | None) -> list[str]:
    args = [str(Path(FOLDER) / name), "--target-points", total]
    return args + (["--reference-model", str(reference)] if reference else [])


@needs_backups
@pytest.mark.parametrize("variant", BACKUPS, ids=lambda v: str(v["id"]))
def test_a_planted_error_in_a_backup_is_found(
    variant: dict[str, Any], reference: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    merged = variant["expected"]["rule"] in MERGED_RULES
    args = backup_args(
        variant["release_asset"],
        "200" if merged else "100",
        reference if merged else None,
    )
    found = [
        (rule, item)
        for rule, item in errors(capsys, *args)
        if item is None or (rule, item["idnumber"]) not in UNMARKED
    ]
    assert_expected(variant, found)


@needs_backups
@pytest.mark.parametrize("name", BASELINES)
def test_a_sample_course_backup_has_no_error_but_the_missing_tables(
    name: str, reference: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    merged = "merged" in name
    args = backup_args(name, BASELINES[name], reference if merged else None)
    assert names(errors(capsys, *args)) == UNMARKED
