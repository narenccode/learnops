"""The B8.6 set as fixed model inputs (PRD B8.6, FR-M-03; design §11.4, §12.5).

Each grading item is one B8.4 submission. Its `GradeDraftInputV1` is made by the draft job's own
`plan_draft`, so the bench sends exactly what production sends, from fixed test files only:

- the criteria from the B8.2 marking table, read with the shared reader;
- the check results from the submission's `expected.yaml` (the author's expected outcomes). No
  check is run and no learner code runs: the sandbox is not built (FR-G-02), and the same fixed
  results go to every provider (module rule 7);
- the report and README excerpts, scrubbed and capped like the fetch worker's.

Chapters, summaries and practice are listed with the reason they are not run (§12.5, option A).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

import yaml
from contracts.marking_table import read_marking_table

from .. import messages
from ..draft_schemas import GradeDraftInputV1
from ..excerpts import ExcerptSettings, excerpt
from ..jobs.draft_job import Excerpt, plan_draft
from ..submission_content import read_submission_content

SET_DIR: Final = "b8-6-model-comparison"
B84_DIR: Final = "b8-4-synthetic-submissions"
GRADING_TASK: Final = "grade_draft"
NOT_RUN: Final = {
    "chapters": messages.BENCH_NOT_RUN_SCOPE,
    "summary": messages.BENCH_NOT_RUN_SCOPE,
    "practice": messages.BENCH_NOT_RUN_STRETCH,
}


class SetError(Exception):
    """The set's files are missing or not in the expected shape. The message names the file."""


@dataclass(frozen=True)
class GradingItem:
    submission_id: str
    split: str
    task_input: GradeDraftInputV1 | None  # None when no criterion can be drafted
    keys: tuple[str, ...]  # every criterion, in table order
    points: tuple[int, ...]  # points_max per criterion, in table order
    reference: tuple[float, ...]  # the mentor's score per criterion, in table order
    left_out: Mapping[str, str]  # criterion key -> why it is not sent to the model

    @property
    def points_total(self) -> int:
        return sum(self.points)

    @property
    def reference_total(self) -> float:
        return sum(self.reference)


@dataclass(frozen=True)
class BenchSet:
    status: str  # the manifest's own status, "provisional" until the set is fixed
    rubric_frozen: bool
    mentor_ref: str
    items: tuple[GradingItem, ...]
    not_run: Mapping[str, str]  # task -> reason


def _yaml(path: Path) -> Any:
    try:
        with path.open(encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except (OSError, yaml.YAMLError) as error:
        raise SetError(
            messages.BENCH_SET_FILE.format(path=path, error=type(error).__name__)
        ) from None


def _check_results(
    expected: Mapping[str, Any], table: Any, path: Path
) -> dict[str, dict[str, Any]]:
    """Check key ("1.1") -> result, in the shape the draft job reads from grading.submission_check."""
    rows = expected.get("criteria") or []
    if len(rows) != len(table.criteria):
        raise SetError(messages.BENCH_SET_SHAPE.format(path=path))
    results: dict[str, dict[str, Any]] = {}
    for i, (row, criterion) in enumerate(zip(rows, table.criteria), 1):
        given = row.get("checks") or []
        if len(given) != len(criterion.checks):
            raise SetError(messages.BENCH_SET_SHAPE.format(path=path))
        for j, (outcome, check) in enumerate(zip(given, criterion.checks), 1):
            name, _, arg = str(outcome.get("check", "")).partition(":")
            if name != check.name or (arg or None) != check.argument:
                raise SetError(messages.BENCH_SET_SHAPE.format(path=path))
            result = outcome.get("expected")
            if result not in ("pass", "fail", "error"):
                raise SetError(messages.BENCH_SET_SHAPE.format(path=path))
            results[f"{i}.{j}"] = {
                "name": check.name,
                "arg": check.argument,
                "result": result,
                "evidence": messages.BENCH_CHECK_EVIDENCE.format(result=result),
            }
    return results


def _excerpts(folder: Path, record: Mapping[str, Any], cap: int) -> list[Excerpt]:
    files = {
        name: (folder / name).read_text(encoding="utf-8")
        for name in record.get("files") or []
    }
    content = read_submission_content(
        str(record.get("onlinetext", "")),
        record.get("onlinetext_format", "plain"),
        files,
    )
    found: list[Excerpt] = []
    readme = folder / str(record.get("repo_dir", "repo")) / "README.md"
    if readme.is_file():
        cut = excerpt(readme.read_text(encoding="utf-8"), cap)
        found.append(Excerpt("excerpt:readme", "readme", cut.text, cut.truncated))
    if content.report.value:
        cut = excerpt(content.report.value, cap)
        found.append(Excerpt("excerpt:report", "report", cut.text, cut.truncated))
    return found


def _item(
    b84: Path,
    entry: Mapping[str, Any],
    rubric: Mapping[str, Any],
    mentor: str,
    settings: ExcerptSettings,
) -> GradingItem:
    sid = str(entry["id"])
    root = b84.parents[1]
    table = read_marking_table(
        (root / str(rubric["task_body"])).read_text(encoding="utf-8")
    )
    if table.kind != "table":
        raise SetError(messages.BENCH_SET_SHAPE.format(path=rubric["task_body"]))
    folder = b84 / "submissions" / sid
    expected_path = folder / "expected.yaml"
    results = _check_results(_yaml(expected_path), table, expected_path)
    parsed = {
        "criteria": [
            {
                "name": c.name,
                "points": c.points,
                "full_marks_when": c.full_marks_when,
                "checks": list(c.checks),
            }
            for c in table.criteria
        ]
    }
    plan = plan_draft(
        str(rubric["assignment_idnumber"]),
        parsed,
        results,
        _excerpts(folder, _yaml(folder / "submission.yaml"), settings.report_max_chars),
    )
    grade_path = b84 / "reference-grades" / mentor / f"{sid}.yaml"
    grade = _yaml(grade_path)
    scores = [c.get("score") for c in grade.get("criteria") or []]
    if len(scores) != len(table.criteria) or not all(
        isinstance(s, (int, float)) for s in scores
    ):
        raise SetError(messages.BENCH_SET_SHAPE.format(path=grade_path))
    return GradingItem(
        submission_id=sid,
        split=str(entry.get("split", "")),
        task_input=plan.task_input,
        keys=plan.keys,
        points=tuple(c.points for c in table.criteria),
        reference=tuple(float(s) for s in scores),
        left_out=dict(plan.left_out),
    )


def load_set(testdata: Path, settings: ExcerptSettings | None = None) -> BenchSet:
    """The B8.6 set under `testdata`, with every grading input built. Raises SetError."""
    settings = settings or ExcerptSettings()
    folder = testdata / SET_DIR
    manifest = _yaml(folder / "manifest.yaml")
    rubric = _yaml(folder / str(manifest.get("rubric", "rubric.yaml")))
    items = manifest.get("items") or []
    grading = [i for i in items if i.get("task") == GRADING_TASK]
    if len(grading) != 1:
        raise SetError(messages.BENCH_SET_SHAPE.format(path=folder / "manifest.yaml"))
    mentor = Path(str(grading[0]["expected"])).name
    b84 = testdata / B84_DIR
    b84_manifest = _yaml(b84 / "manifest.yaml")
    rubrics = {r["id"]: r for r in b84_manifest.get("rubrics") or []}
    built = tuple(
        _item(b84, entry, rubrics[entry["rubric"]], mentor, settings)
        for entry in b84_manifest.get("submissions") or []
    )
    not_run = {
        str(i["task"]): NOT_RUN.get(str(i["task"]), messages.BENCH_NOT_RUN_SCOPE)
        for i in items
        if i.get("task") != GRADING_TASK
    }
    return BenchSet(
        status=str(manifest.get("status", "")),
        rubric_frozen=rubric.get("frozen") is True,
        mentor_ref=mentor,
        items=built,
        not_run=not_run,
    )
