"""The shared rule library as Course Studio calls it (design item 10; FR-S-03, FR-C-03)."""

from __future__ import annotations

import inspect
import json
import subprocess
import sys
from pathlib import Path

import course_rules
from contracts import DirectorySource

REPO_ROOT = Path(__file__).resolve().parents[3]
TESTDATA = REPO_ROOT / "testdata"
EXAMPLE = REPO_ROOT / "contracts" / "examples" / "course-model.v1" / "from-package.json"


def test_run_rules_has_the_interface_of_design_item_10() -> None:
    parameters = inspect.signature(course_rules.run_rules).parameters
    assert list(parameters)[:3] == ["model", "reference", "protected_idnumbers"]
    assert parameters["reference"].default is None
    assert parameters["protected_idnumbers"].default == ()


def test_a_contract_example_has_no_finding() -> None:
    model = course_rules.parse_model(EXAMPLE.read_text(encoding="utf-8"))
    results = course_rules.run_rules(model)
    assert [r for r in results if r.state is course_rules.State.FINDING] == []


def test_a_planted_error_is_found_from_the_package() -> None:
    package = TESTDATA / "b8-3-planted-errors" / "ck-09-marking-table-sum" / "package"
    built = course_rules.build_package_model(DirectorySource(package), "Asia/Kolkata")
    findings = [
        (r.rule, r.item.idnumber if r.item else None)
        for r in course_rules.run_rules(built.model)
        if r.state is course_rules.State.FINDING
    ]
    assert findings == [("CK-09", "wk-02-task")]


def test_importing_the_library_loads_nothing_from_the_checker() -> None:
    # A fresh interpreter: another test in this run may already have imported the checker.
    code = (
        "import json, sys\n"
        f"sys.path[:0] = [{str(REPO_ROOT / 'libs')!r}, {str(REPO_ROOT / 'modules' / 'checker')!r}]\n"
        "import course_rules\n"
        "print(json.dumps([m for m in sys.modules if m.split('.')[0] == 'checker']))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert json.loads(done.stdout) == []
