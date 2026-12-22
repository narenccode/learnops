"""FR-M-03: the B8.6 comparison study (`python -m grading.bench`), against fakes only."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

import pytest

import model_interface as model
from model_interface.call_log import reset_call_logger
from model_interface.providers import reset_provider

from grading import draft_task
from grading.bench import cli
from grading.bench.dataset import SetError, _check_results, load_set
from grading.bench.run import run_item
from grading.bench.scoring import ItemResult, band, summarise, wilson, wrong_by_score
from grading.draft_schemas import GradeDraftInputV1, GradeDraftV1
from grading.draft_task import DraftOutputInvalid, GradeDraftRun
from grading.draft_validation import validate_grade_draft

TESTDATA = Path(__file__).resolve().parents[3] / "testdata"
# A sentence of submission s001's report: it must never reach a report file.
REPORT_TEXT = "Word overlap cannot tell a near match from a correct one"


@pytest.fixture(scope="module")
def bench() -> Any:
    return load_set(TESTDATA)


def _output(task_input: GradeDraftInputV1, scores: dict[str, float]) -> dict[str, Any]:
    criteria = []
    for c in task_input.criteria:
        evidence = (
            {"kind": "check", "id": c.checks[0].check_id}
            if c.checks
            else {"kind": "excerpt", "id": c.excerpts[0].excerpt_id}
        )
        failed = any(check.result == "fail" for check in c.checks)
        criteria.append(
            {
                "key": c.key,
                "score": 0.0 if failed else scores[c.key],
                "evidence": [evidence],
                "feedback": "Fixture feedback.",
                "needs_mentor_attention": False,
            }
        )
    return {"criteria": criteria}


def _fake_draft(bench: Any, cost: float | None = 0.01) -> Any:
    reference = {
        i.task_input.model_dump_json(): dict(zip(i.keys, i.reference))
        for i in bench.items
        if i.task_input
    }

    def draft(task_input: GradeDraftInputV1) -> GradeDraftRun:
        response = GradeDraftV1.model_validate(
            _output(task_input, reference[task_input.model_dump_json()])
        )
        return GradeDraftRun(
            validation=validate_grade_draft(task_input, response),
            prompt_version="grade_draft/v1",
            meta={
                "provider": "local",
                "model": "fixture",
                "prompt_version": "grade_draft/v1",
                "cost_estimate": cost,
                "latency_ms": 120,
            },
            response=response,
        )

    return draft


# --- the measures --------------------------------------------------------------------------------


def test_bands_are_tenths_of_the_total_and_full_marks_are_in_the_top_band() -> None:
    assert [band(s, 25) for s in (0, 2.4, 2.5, 12.5, 24.9, 25)] == [0, 0, 1, 5, 9, 9]
    with pytest.raises(ValueError):
        band(1, 0)


def test_wrong_by_score_is_one_point_on_small_criteria_and_a_quarter_on_larger() -> (
    None
):
    assert not wrong_by_score(3, 4, 4) and wrong_by_score(2, 4, 4)
    assert not wrong_by_score(7.5, 10, 10) and wrong_by_score(7, 10, 10)


def test_the_wilson_interval_matches_the_design_figures() -> None:
    low_30 = wilson(24, 30)
    low_60 = wilson(48, 60)
    assert round(low_30.low, 2) == 0.63 and round(low_30.high, 2) == 0.9
    assert round(low_60.low, 2) == 0.68 and round(low_60.high, 2) == 0.88


def test_failures_are_reliability_and_partial_drafts_have_no_total() -> None:
    pts, ref = (5, 5), (5.0, 5.0)
    results = [
        ItemResult(
            "a", "drafted", pts, ref, (5.0, 4.0), cost_estimate=0.02, latency_ms=100
        ),
        ItemResult(
            "b", "drafted", pts, ref, (0.0, 0.0), cost_estimate=None, latency_ms=300
        ),
        ItemResult("c", "partial", pts, ref, (5.0, None), cost_estimate=0.01),
        ItemResult("d", "transport_failure", pts, ref, (None, None), error_type="X"),
        ItemResult(
            "e", "unavailable", pts, ref, (None, None), error_type="InvalidOutput"
        ),
    ]
    s = summarise(results)
    assert (s.items, s.drafted, s.partial, s.unavailable, s.transport_failures) == (
        5,
        2,
        1,
        1,
        1,
    )
    assert (
        s.within_one_band == 0.5 and s.exact_band == 0.5
    )  # 9 of 10 is still the top band
    assert s.mean_absolute_error == 5.5 and s.lenient_over_two_bands == 0.0
    assert s.criteria_scored == 5 and s.criterion_exact == 0.4
    assert s.criterion_wrong_by_score == 0.4
    assert s.cost_total == pytest.approx(0.03) and s.calls_without_cost == 2
    assert s.latency_median_ms == 200


# --- the set ---------------------------------------------------------------------------------------


def test_every_b8_4_submission_becomes_a_valid_input_with_its_reference(
    bench: Any,
) -> None:
    assert len(bench.items) == 33 and bench.mentor_ref == "mentor-01"
    assert not bench.rubric_frozen and bench.status == "provisional"
    for item in bench.items:
        assert item.task_input is not None
        GradeDraftInputV1.model_validate(item.task_input.model_dump())
        assert len(item.reference) == len(item.keys) == len(item.points)
        assert item.reference_total <= item.points_total
    assert set(bench.not_run) == {"chapters", "summary", "practice"}


def test_check_results_are_the_expected_outcomes_and_say_the_check_was_not_run(
    bench: Any,
) -> None:
    first = bench.items[0].task_input
    check = first.criteria[0].checks[0]
    assert (check.check_id, check.name, check.result) == ("1.1", "repo_clone", "pass")
    assert "not run" in check.evidence and "hosting" not in check.evidence
    judged = first.criteria[3]
    assert judged.judgement_only and [e.source for e in judged.excerpts] == [
        "readme",
        "report",
    ]


def test_expected_outcomes_that_do_not_match_the_table_are_refused() -> None:
    from contracts.marking_table import read_marking_table

    table = read_marking_table(
        (TESTDATA / "b8-2-sample-course/package/weeks/02-task.md").read_text(
            encoding="utf-8"
        )
    )
    wrong_check = {
        "criteria": [
            {"checks": [{"check": "http_ok:demo_url", "expected": "pass"}]},
            {"checks": []},
            {"checks": []},
            {"checks": []},
        ]
    }
    with pytest.raises(SetError):
        _check_results(wrong_check, table, Path("expected.yaml"))
    with pytest.raises(SetError):
        _check_results({"criteria": []}, table, Path("expected.yaml"))


# --- one item ----------------------------------------------------------------------------------------


def test_an_item_is_drafted_with_its_cost_and_latency(bench: Any) -> None:
    result = run_item(bench.items[0], _fake_draft(bench))
    assert result.outcome == "drafted" and result.scores == bench.items[0].reference
    assert (result.cost_estimate, result.latency_ms) == (0.01, 120)


@pytest.mark.parametrize(
    ("error", "outcome"),
    [
        (model.InvalidOutput("bad"), "unavailable"),
        (DraftOutputInvalid("bad"), "unavailable"),
        (model.ProviderUnavailable("down"), "transport_failure"),
        (model.InvalidMeta("odd"), "transport_failure"),
    ],
)
def test_invalid_output_and_transport_failures_are_counted_not_raised(
    bench: Any, error: Exception, outcome: str
) -> None:
    def failing(_: GradeDraftInputV1) -> GradeDraftRun:
        raise error

    result = run_item(bench.items[0], failing)
    assert result.outcome == outcome and result.error_type == type(error).__name__
    assert result.scores == (None, None, None, None)


def test_any_other_error_stops_the_run(bench: Any) -> None:
    def broken(_: GradeDraftInputV1) -> GradeDraftRun:
        raise model.InvalidInput("a bug")

    with pytest.raises(model.InvalidInput):
        run_item(bench.items[0], broken)


# --- the command line ---------------------------------------------------------------------------------


def _main(argv: list[str], env: dict[str, str], **kw: Any) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(argv, env=env, stdout=out, stderr=err, **kw)
    return code, out.getvalue(), err.getvalue()


def _never_connect(_: str) -> Any:
    raise AssertionError("no database may be opened")


def _never_draft(_: GradeDraftInputV1) -> GradeDraftRun:
    raise AssertionError("no model may be called")


LOCAL = {"MODEL_PROVIDER": "local", "LEARNOPS_ENV": "test"}


def test_the_provider_flag_must_match_model_provider(tmp_path: Path) -> None:
    code, _, err = _main(
        ["run", "--set", "b8.6", "--provider", "hosted", "--out", str(tmp_path / "r")],
        LOCAL,
        connect=_never_connect,
        draft=_never_draft,
    )
    assert (
        code == 2 and "MODEL_PROVIDER=hosted" in err and not (tmp_path / "r").exists()
    )


def test_dry_run_lists_the_calls_and_calls_and_writes_nothing(tmp_path: Path) -> None:
    code, out, _ = _main(
        [
            "run",
            "--set",
            "b8.6",
            "--provider",
            "local",
            "--out",
            str(tmp_path / "r"),
            "--dry-run",
        ],
        LOCAL,
        connect=_never_connect,
        draft=_never_draft,
    )
    assert code == 0 and "Would draft 33 of 33" in out and "PROVISIONAL" in out
    assert "practice: not run" in out and not (tmp_path / "r").exists()


def test_check_reports_a_missing_provider_and_database_and_calls_nothing(
    tmp_path: Path,
) -> None:
    code, out, _ = _main(
        [
            "run",
            "--set",
            "b8.6",
            "--provider",
            "local",
            "--out",
            str(tmp_path / "r"),
            "--check",
        ],
        LOCAL,
        connect=_never_connect,
        draft=_never_draft,
    )
    assert code == 1 and "set: ok, 33" in out
    assert "GRADING_DATABASE_URL is not set" in out and "Spend cap" in out
    assert "NOT frozen" in out and not (tmp_path / "r").exists()


def test_an_existing_folder_and_the_results_folder_are_refused(tmp_path: Path) -> None:
    taken = tmp_path / "taken"
    taken.mkdir()
    (taken / "x").write_text("keep", encoding="utf-8")
    code, _, err = _main(
        ["run", "--set", "b8.6", "--provider", "local", "--out", str(taken)],
        LOCAL,
        connect=_never_connect,
        draft=_never_draft,
    )
    assert code == 2 and "already exists" in err and (taken / "x").read_text() == "keep"
    results = TESTDATA / "b8-6-model-comparison" / "results" / "run-1"
    code, _, err = _main(
        ["run", "--set", "b8.6", "--provider", "local", "--out", str(results)],
        LOCAL,
        connect=_never_connect,
        draft=_never_draft,
    )
    assert code == 2 and "not frozen" in err and not results.exists()


def test_a_run_writes_a_provisional_report_of_numbers_only(
    bench: Any, tmp_path: Path
) -> None:
    out_dir = tmp_path / "local"
    code, out, _ = _main(
        ["run", "--set", "b8.6", "--provider", "local", "--out", str(out_dir)],
        LOCAL,
        connect=_never_connect,
        draft=_fake_draft(bench),
    )
    assert code == 0 and "Drafted" in out and "delete that folder" in out
    report = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert report["provisional"] is True and report["run"]["model"] == "fixture"
    assert report["run"]["prompt_version"] == "grade_draft/v1"
    assert report["summary"]["items"] == 33 and len(report["items"]) == 33
    assert report["notes"]["splits"] == {"development": 33}
    text = (out_dir / "report.json").read_text(encoding="utf-8")
    text += (out_dir / "report.md").read_text(encoding="utf-8")
    assert REPORT_TEXT not in text and "Fixture feedback" not in text
    assert "student acting as mentor" in text and "not measured" in text


def test_compare_puts_runs_side_by_side_and_needs_the_same_prompts(
    bench: Any, tmp_path: Path
) -> None:
    paths = []
    for name in ("a", "b"):
        _main(
            [
                "run",
                "--set",
                "b8.6",
                "--provider",
                "local",
                "--out",
                str(tmp_path / name),
            ],
            LOCAL,
            connect=_never_connect,
            draft=_fake_draft(bench),
        )
        paths.append(str(tmp_path / name / "report.json"))
    code, out, _ = _main(["compare", *paths, "--out", str(tmp_path / "c.md")], {})
    assert code == 0 and out.count("local (fixture)") == 2
    assert (tmp_path / "c.md").read_text(encoding="utf-8") == out
    code, out, _ = _main(["compare", *paths, "--dry-run"], {})
    assert code == 0 and "Within one band" in out
    other = json.loads(Path(paths[1]).read_text(encoding="utf-8"))
    other["run"]["prompt_version"] = "grade_draft/v2"
    Path(paths[1]).write_text(json.dumps(other), encoding="utf-8")
    code, _, err = _main(["compare", *paths, "--check"], {})
    assert code == 1 and "same prompts" in err


def test_a_run_through_model_run_logs_every_call(
    bench: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The production path: run_grade_draft -> model.run -> the fake provider and the call log."""
    for name, value in {
        "LEARNOPS_ENV": "test",
        "MODEL_ALLOW_FAKE": "true",
        "MODEL_PROVIDER": "fake",
    }.items():
        monkeypatch.setenv(name, value)
    reset_provider()
    reset_call_logger()
    # A registry of this test's own: the shared one must stay empty (a model_interface test).
    registry = model.TaskRegistry()
    shared_run = model.run
    monkeypatch.setattr(model, "get_task", registry.get)
    monkeypatch.setattr(model, "register_task", registry.register)
    monkeypatch.setattr(model, "run", lambda **kw: shared_run(**kw, registry=registry))
    spec = draft_task.task_spec()
    fake = model.get_provider()
    for item in bench.items:
        assert item.task_input is not None
        fake.add_response(  # type: ignore[attr-defined]
            "grade_draft",
            item.task_input.model_dump(mode="json"),
            _output(item.task_input, dict(zip(item.keys, item.reference))),
        )
    try:
        code, out, _ = _main(
            [
                "run",
                "--set",
                "b8.6",
                "--provider",
                "fake",
                "--out",
                str(tmp_path / "f"),
            ],
            {"MODEL_PROVIDER": "fake", "LEARNOPS_ENV": "test"},
            connect=_never_connect,
        )
        assert code == 0, out
        records = model.get_call_logger().records  # type: ignore[attr-defined]
        assert [r.outcome for r in records] == ["ok"] * 33
        assert {r.task for r in records} == {spec.name}
        report = json.loads(
            (tmp_path / "f" / "report.json").read_text(encoding="utf-8")
        )
        assert (
            report["run"]["provider"] == "fake" and report["summary"]["drafted"] == 33
        )
    finally:
        reset_provider()
        reset_call_logger()
