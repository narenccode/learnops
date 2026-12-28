"""PRD G-4, acceptance A2 (design §11.2, Q46): the timed study's recording sheet v2 and figures."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from grading import messages
from grading.timing import cli
from grading.timing.sheet import SheetError, read_plan, read_sheet
from grading.timing.stats import figures, pair_rows

HEADER = (
    "mentor,submission,mode,session,attempt,status,reason,authorised_by,"
    "start,end,idle_gaps,idle_seconds,machine_seconds"
)
DAYS = {1: "2026-12-28", 2: "2026-12-29"}


def row(
    submission: str,
    mode: str,
    session: int,
    minutes: float,
    *,
    mentor: str = "mentor-01",
    idle_gaps: int = 0,
    idle_seconds: float = 0,
    machine: str = "",
    attempt: int = 1,
    status: str = "valid",
    reason: str = "",
    authorised_by: str = "",
    time: str = "10:00:00",
    zone: str = "",
) -> str:
    """One attempt. The date follows the session, so session 1 starts before session 2 unless `time` is moved."""
    hours, minutes_, seconds = (int(part) for part in time.split(":"))
    total = hours * 3600 + minutes_ * 60 + seconds + int(minutes * 60 + idle_seconds)
    end = f"{DAYS[session]}T{total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}{zone}"
    return (
        f"{mentor},{submission},{mode},{session},{attempt},{status},{reason},{authorised_by},"
        f"{DAYS[session]}T{time}{zone},{end},{idle_gaps},{idle_seconds},{machine}"
    )


def invalid(
    submission: str, mode: str, session: int, minutes: float, **kwargs: object
) -> str:
    fields: dict[str, object] = {
        "status": "invalid",
        "reason": "tool-failed",
        "authorised_by": "peer-01",
        **kwargs,
    }
    return row(submission, mode, session, minutes, **fields)  # type: ignore[arg-type]


def sheet(tmp_path: Path, *lines: str, name: str = "times.csv") -> Path:
    path = tmp_path / name
    path.write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8")
    return path


def plan_file(tmp_path: Path, *pairs: tuple[str, str]) -> Path:
    path = tmp_path / "plan.csv"
    body = "".join(f"{submission},{first}\n" for submission, first in pairs)
    path.write_text("submission,first\n" + body, encoding="utf-8")
    return path


def run(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(argv, stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


def balanced_lines() -> list[str]:
    """Four submissions: manual 10 min, assisted 4 min (a 60 % reduction); two each way round."""
    lines = []
    for index in range(4):
        manual_first = index % 2 == 0
        lines.append(row(f"s{index:03d}", "manual", 1 if manual_first else 2, 10))
        lines.append(row(f"s{index:03d}", "assisted", 2 if manual_first else 1, 4))
    return lines


def balanced_plan(tmp_path: Path) -> Path:
    return plan_file(
        tmp_path,
        *((f"s{i:03d}", "manual" if i % 2 == 0 else "assisted") for i in range(4)),
    )


def test_the_medians_the_reduction_and_the_balance(tmp_path: Path) -> None:
    rows, problems = read_sheet(sheet(tmp_path, *balanced_lines()))
    pairs, left_out = pair_rows(rows)
    result = figures(rows, pairs)
    assert problems == [] and left_out == []
    assert (result.pairs, result.manual_median, result.assisted_median) == (4, 600, 240)
    assert result.reduction == pytest.approx(0.6) and result.meets_target
    assert (result.manual_first, result.assisted_first, result.counterbalanced) == (
        2,
        2,
        True,
    )
    assert result.reduction_manual_first == pytest.approx(0.6)


def test_a_reduction_below_half_does_not_meet_the_target(tmp_path: Path) -> None:
    lines = [row("s001", "manual", 1, 10), row("s001", "assisted", 2, 6)]
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "**not**" in out and "40 %" in out


def test_exactly_half_meets_the_target(tmp_path: Path) -> None:
    lines = [row("s001", "manual", 1, 10), row("s001", "assisted", 2, 5)]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    assert figures(rows, pair_rows(rows)[0]).meets_target


def test_the_median_not_the_mean_decides(tmp_path: Path) -> None:
    """One slow manual submission must not change the median manual time."""
    lines = []
    for index, manual in enumerate([10, 10, 10, 60]):
        lines.append(row(f"s{index:03d}", "manual", 1 + index % 2, manual))
        lines.append(row(f"s{index:03d}", "assisted", 2 - index % 2, 4))
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows)[0])
    assert result.manual_median == 600
    assert result.reduction == pytest.approx(0.6)  # the mean would give 82 %


def test_idle_time_is_taken_off_and_counted(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10, idle_gaps=2, idle_seconds=400),
        row("s001", "assisted", 2, 4),
    ]
    rows, problems = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows)[0])
    assert problems == [] and result.manual_median == 600
    assert (result.idle_gaps, result.idle_seconds) == (2, 400)


def test_machine_time_is_reported_separately_and_not_counted(tmp_path: Path) -> None:
    lines = [row("s001", "manual", 1, 10), row("s001", "assisted", 2, 4, machine="90")]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows)[0])
    assert result.machine_median == 90 and result.assisted_median == 240


def test_an_unbalanced_order_is_flagged(tmp_path: Path) -> None:
    lines = []
    for index in range(4):
        lines.append(row(f"s{index:03d}", "manual", 1, 10))
        lines.append(row(f"s{index:03d}", "assisted", 2, 4))
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "Not counterbalanced" in out


def test_unpaired_and_duplicate_rows_are_left_out_and_said(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        row("s002", "manual", 1, 10),  # no assisted attempt at all
        row("s001", "manual", 2, 99),  # the same attempt number again
    ]
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "1 submissions with" in out
    assert "s002 has no valid assisted attempt" in out
    assert "attempt 1 was already recorded on line 2" in out


def test_the_interval_is_the_same_every_time(tmp_path: Path) -> None:
    path = sheet(tmp_path, *balanced_lines())
    first = run([str(path)])[1]
    second = run([str(path)])[1]
    assert first == second and "95 % interval" in first


def test_one_submission_has_no_interval(tmp_path: Path) -> None:
    lines = [row("s001", "manual", 1, 10), row("s001", "assisted", 2, 4)]
    assert messages.TIMING_NO_INTERVAL in run([str(sheet(tmp_path, *lines))])[1]


GOOD = "2026-12-28T10:00:00,2026-12-28T10:05:00"


@pytest.mark.parametrize(
    ("bad_line", "why"),
    [
        (f"mentor-01,s001,manual,3,1,valid,,,{GOOD},0,0,", "session must be 1 or 2"),
        (f"mentor-01,s001,both,1,1,valid,,,{GOOD},0,0,", "mode must be"),
        ("mentor-01,s001,manual,1,1,valid,,,10:00,10:05,0,0,", "ISO 8601"),
        (
            "mentor-01,s001,manual,1,1,valid,,,2026-12-28T10:05:00,2026-12-28T10:00:00,0,0,",
            "end must be after start",
        ),
        (
            f"mentor-01,s001,manual,1,1,valid,,,{GOOD},2,100,",
            "must add up to at least 180",
        ),
        (f"mentor-01,s001,manual,1,1,valid,,,{GOOD},1,300,", "nothing was worked"),
        (f"mentor-01,s001,manual,1,1,valid,,,{GOOD},x,0,", "idle_gaps must be"),
        (f"mentor-01,s001,manual,1,1,valid,,,{GOOD},0,0,-4", "machine_seconds"),
        (f",s001,manual,1,1,valid,,,{GOOD},0,0,", "must not be empty"),
        (
            "mentor-01,s001,manual,1,1,valid,,,2026-12-28T10:00:00,2026-12-28T10:05:00Z,0,0,",
            "time zone",
        ),
        (f"mentor-01,s001,manual,1,0,valid,,,{GOOD},0,0,", "attempt must be"),
        (f"mentor-01,s001,manual,1,x,valid,,,{GOOD},0,0,", "attempt must be"),
        (f"mentor-01,s001,manual,1,1,maybe,,,{GOOD},0,0,", "status must be"),
        (f"mentor-01,s001,manual,1,1,valid,tool-failed,,{GOOD},0,0,", "no reason"),
        (f"mentor-01,s001,manual,1,1,valid,,peer-01,{GOOD},0,0,", "no reason"),
        (f"mentor-01,s001,manual,1,1,invalid,,peer-01,{GOOD},0,0,", "needs a reason"),
        (
            f"mentor-01,s001,manual,1,1,invalid,too-slow,peer-01,{GOOD},0,0,",
            "needs a reason",
        ),
        (
            f"mentor-01,s001,manual,1,1,invalid,tool-failed,,{GOOD},0,0,",
            "needs authorised_by",
        ),
        (
            f"mentor-01,s001,manual,1,1,invalid,tool-failed,mentor-01,{GOOD},0,0,",
            "must not be the mentor",
        ),
    ],
)
def test_each_bad_row_is_named_by_line_and_left_out(
    tmp_path: Path, bad_line: str, why: str
) -> None:
    path = sheet(
        tmp_path, row("s009", "manual", 1, 10), row("s009", "assisted", 2, 4), bad_line
    )
    rows, problems = read_sheet(path)
    assert len(rows) == 2
    assert (
        len(problems) == 1 and problems[0].startswith("Line 4:") and why in problems[0]
    )


def test_an_invalid_attempt_never_pairs_and_its_rerun_does(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5, reason="tool-failed"),
        row("s001", "assisted", 2, 4, attempt=2, time="10:20:00"),
    ]
    rows, problems = read_sheet(sheet(tmp_path, *lines))
    pairs, left_out = pair_rows(rows)
    result = figures(rows, pairs)
    assert problems == [] and left_out == [] and len(pairs) == 1
    assert result.assisted_median == 240  # the rerun's time, not the failed attempt's
    assert result.rerun_pairs == 1
    assert [(i.submission, i.mode, i.attempt, i.reason) for i in result.invalid] == [
        ("s001", "assisted", 1, "tool-failed")
    ]


def test_the_report_lists_every_invalid_attempt_with_reason_and_authoriser(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5, reason="draft-missing"),
        row("s001", "assisted", 2, 4, attempt=2, time="10:20:00"),
    ]
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert messages.TIMING_INVALID_HEADER in out
    assert "- s001 assisted attempt 1: draft-missing, authorised by peer-01" in out


def test_two_valid_attempts_in_one_mode_are_an_error_and_the_submission_is_left_out(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        row("s002", "manual", 1, 10),
        row("s002", "assisted", 2, 4),
        row("s002", "assisted", 2, 5, attempt=2, time="10:30:00"),
    ]
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "1 submissions with" in out
    assert "s002 has more than one valid assisted attempt" in out


def test_a_submission_with_only_invalid_attempts_in_a_mode_is_named(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        row("s002", "manual", 1, 10),
        invalid("s002", "assisted", 2, 1.5),
    ]
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert "s002 has no valid assisted attempt" in out and "1 submissions with" in out


def test_the_actual_order_comes_from_the_start_times_not_the_session(
    tmp_path: Path,
) -> None:
    """Assisted was meant first but failed; manual was done in the same sitting, then the assisted rerun in session 2."""
    lines = [
        invalid("s001", "assisted", 1, 1.5),
        row("s001", "manual", 1, 10, time="10:30:00"),
        row("s001", "assisted", 2, 4, attempt=2),
    ]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    pair = pair_rows(rows, {"s001": "assisted"})[0][0]
    assert pair.first == "manual" and pair.assigned == "assisted"


def test_both_modes_in_one_sitting_are_ordered_by_their_start_times(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10, time="10:00:00"),
        row("s001", "assisted", 1, 4, time="10:30:00"),
    ]
    rows, problems = read_sheet(sheet(tmp_path, *lines))
    pairs, left_out = pair_rows(rows)
    assert problems == [] and left_out == [] and pairs[0].first == "manual"


def test_with_a_plan_the_assigned_order_is_the_main_result_and_differences_are_named(
    tmp_path: Path,
) -> None:
    lines = [
        # s000 was planned manual first and done so; s001 was planned assisted first but a failed try pushed it second
        row("s000", "manual", 1, 10),
        row("s000", "assisted", 2, 4),
        invalid("s001", "assisted", 1, 1.5),
        row("s001", "manual", 1, 10, time="10:30:00"),
        row("s001", "assisted", 2, 4, attempt=2),
    ]
    plan = plan_file(tmp_path, ("s000", "manual"), ("s001", "assisted"))
    code, out, _ = run([str(sheet(tmp_path, *lines)), "--plan", str(plan)])
    assert code == 0
    assert "assigned order (the main result), manual first: 60 % over 1" in out
    assert "assigned order (the main result), assisted first: 60 % over 1" in out
    assert "actual order (a check), manual first: 60 % over 2" in out
    assert "Assigned and actual order differ for: s001." in out


def test_without_a_plan_only_the_actual_order_is_shown_and_it_says_so(
    tmp_path: Path,
) -> None:
    out = run([str(sheet(tmp_path, *balanced_lines()))])[1]
    assert messages.TIMING_NO_PLAN in out and "assigned order (the main" not in out


def test_a_plan_that_matches_says_so_and_a_submission_missing_from_it_is_left_out(
    tmp_path: Path,
) -> None:
    out = run(
        [
            str(sheet(tmp_path, *balanced_lines())),
            "--plan",
            str(balanced_plan(tmp_path)),
        ]
    )[1]
    assert messages.TIMING_SAME_ORDER in out
    short = plan_file(tmp_path, ("s000", "manual"), ("s001", "assisted"))
    out = run([str(sheet(tmp_path, *balanced_lines())), "--plan", str(short)])[1]
    assert "s002 is not in the plan" in out and "2 submissions with" in out


def test_a_bad_plan_is_named_by_line_and_a_missing_one_is_refused(
    tmp_path: Path,
) -> None:
    path = tmp_path / "plan.csv"
    path.write_text(
        "submission,first\ns001,manual\ns001,assisted\ns002,both\n,manual\nJane Doe,manual\n",
        encoding="utf-8",
    )
    plan, problems = read_plan(path)
    assert plan == {"s001": "manual"} and len(problems) == 4
    assert "already in the plan on line 2" in problems[0]
    assert "first must be" in problems[1] and "must not be empty" in problems[2]
    assert "must be a B8.4 id" in problems[3]
    path.write_text("a,b\n", encoding="utf-8")
    with pytest.raises(SheetError, match="lacks the column"):
        read_plan(path)
    code, _, err = run(
        [str(sheet(tmp_path, *balanced_lines())), "--plan", str(tmp_path / "none.csv")]
    )
    assert code == 2 and "could not be read" in err


def test_the_counterbalance_is_reported_for_the_assigned_and_the_actual_order_apart(
    tmp_path: Path,
) -> None:
    """The plan alternates (2 and 2), but every submission was in fact done manual first (4 and 0)."""
    lines = []
    for index in range(4):
        lines.append(row(f"s{index:03d}", "manual", 1, 10))
        lines.append(row(f"s{index:03d}", "assisted", 2, 4))
    plan = balanced_plan(tmp_path)
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows, read_plan(plan)[0])[0])
    assert result.assigned_counterbalanced is True and result.counterbalanced is False
    out = run([str(sheet(tmp_path, *lines)), "--plan", str(plan)])[1]
    assert (
        "Counterbalanced (assigned order): 2 submissions manual first, 2 assisted first"
        in out
    )
    assert (
        "Not counterbalanced** (actual order): 4 submissions manual first, 0 assisted first"
        in out
    )


def test_without_a_plan_only_the_actual_counterbalance_is_reported(
    tmp_path: Path,
) -> None:
    out = run([str(sheet(tmp_path, *balanced_lines()))])[1]
    assert "(actual order)" in out and "(assigned order)" not in out


def test_the_result_is_also_shown_without_the_pairs_that_include_a_rerun(
    tmp_path: Path,
) -> None:
    lines = [
        row("s000", "manual", 1, 10),
        row("s000", "assisted", 2, 4),  # no rerun: a 60 % reduction
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5),
        row("s001", "assisted", 2, 8, attempt=2, time="10:20:00"),  # a rerun: 20 %
    ]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows)[0])
    assert result.rerun_pairs == 1
    assert result.reduction_without_rerun == pytest.approx(0.6)
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert "1 submission(s) include a rerun. Reduction without them: 60 % over 1" in out


def test_when_every_pair_includes_a_rerun_there_is_no_result_without_them(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5),
        row("s001", "assisted", 2, 4, attempt=2, time="10:20:00"),
    ]
    assert messages.TIMING_RERUN_NONE_LEFT in run([str(sheet(tmp_path, *lines))])[1]


def test_a_dropped_row_stops_the_figures_but_an_unknown_column_does_not(
    tmp_path: Path,
) -> None:
    """A malformed invalid attempt would otherwise vanish from the exposure and invalid-attempt counts."""
    bad = f"mentor-01,s001,assisted,2,1,invalid,,peer-01,{GOOD},0,0,"  # no reason
    lines = [*balanced_lines(), bad]
    code, out, err = run([str(sheet(tmp_path, *lines))])
    assert code == 1 and out == ""
    assert "Line 10" in err and messages.TIMING_BAD_ROWS in err
    assert run([str(sheet(tmp_path, *lines)), "--check"])[0] == 1
    # an unknown column is only a warning for the figures
    path = tmp_path / "extra.csv"
    path.write_text(
        HEADER + ",notes\n" + "".join(f"{line},\n" for line in balanced_lines()),
        encoding="utf-8",
    )
    assert run([str(path)])[0] == 0


def test_a_bad_line_in_the_plan_also_stops_the_figures(tmp_path: Path) -> None:
    plan = tmp_path / "plan.csv"
    plan.write_text("submission,first\ns000,sideways\n", encoding="utf-8")
    code, out, err = run([str(sheet(tmp_path, *balanced_lines())), "--plan", str(plan)])
    assert code == 1 and out == "" and "Plan line 2" in err


@pytest.mark.parametrize(
    ("line", "why"),
    [
        (f"Jane Doe,s001,manual,1,1,valid,,,{GOOD},0,0,", "mentor must be a label"),
        (f"Mentor-01,s001,manual,1,1,valid,,,{GOOD},0,0,", "mentor must be a label"),
        (f"mentor-01,the essay,manual,1,1,valid,,,{GOOD},0,0,", "must be a B8.4 id"),
        (f"mentor-01,s01,manual,1,1,valid,,,{GOOD},0,0,", "must be a B8.4 id"),
        (
            f"mentor-01,s001,manual,1,1,invalid,tool-failed,Dr Smith,{GOOD},0,0,",
            "authorised_by must be a label",
        ),
    ],
)
def test_names_and_text_cannot_be_written_as_identifiers(
    tmp_path: Path, line: str, why: str
) -> None:
    path = tmp_path / "ids.csv"
    path.write_text(
        "\n".join([HEADER, row("s000", "manual", 1, 10), line]) + "\n",
        encoding="utf-8",
    )
    rows, problems = read_sheet(path)
    assert len(rows) == 1 and any(why in problem for problem in problems)


def test_the_gap_between_the_assigned_orders_is_given_in_percentage_points(
    tmp_path: Path,
) -> None:
    lines = [
        row("s000", "manual", 1, 10),  # planned manual first: 60 %
        row("s000", "assisted", 2, 4),
        row("s001", "manual", 2, 10),  # planned assisted first: 40 %
        row("s001", "assisted", 1, 6),
    ]
    plan = plan_file(tmp_path, ("s000", "manual"), ("s001", "assisted"))
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows, read_plan(plan)[0])[0])
    assert result.assigned_gap_points == pytest.approx(20)
    out = run([str(sheet(tmp_path, *lines)), "--plan", str(plan)])[1]
    assert "Gap between the assigned orders: 20 percentage points" in out


def test_an_earlier_invalid_attempt_is_an_exposure_shown_with_and_without(
    tmp_path: Path,
) -> None:
    lines = [
        # s000: clean, manual 10 min and assisted 4 min.
        row("s000", "manual", 1, 10),
        row("s000", "assisted", 2, 4),
        # s001: a failed assisted try came before the valid one; the rerun took 8 min.
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5),
        row("s001", "assisted", 2, 8, attempt=2, time="10:20:00"),
    ]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    pairs, _ = pair_rows(rows)
    result = figures(rows, pairs)
    assert result.exposed_pairs == 1
    assert result.reduction_without_exposed == pytest.approx(0.6)
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert "1 submission(s) had an earlier invalid attempt" in out
    assert "Reduction without them: 60 % over 1 submissions." in out


def test_when_every_pair_was_exposed_there_is_no_reduction_without_them(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        invalid("s001", "assisted", 2, 1.5),
        row("s001", "assisted", 2, 4, attempt=2, time="10:20:00"),
    ]
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert messages.TIMING_EXPOSURE_NONE_LEFT in out


def test_a_clean_sheet_has_no_exposure(tmp_path: Path) -> None:
    assert (
        messages.TIMING_NO_EXPOSURE in run([str(sheet(tmp_path, *balanced_lines()))])[1]
    )


def test_same_and_different_mentor_pairs_are_counted(tmp_path: Path) -> None:
    lines = [
        row("s000", "manual", 1, 10),
        row("s000", "assisted", 2, 4),
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4, mentor="mentor-02"),
    ]
    rows, _ = read_sheet(sheet(tmp_path, *lines))
    result = figures(rows, pair_rows(rows)[0])
    assert (result.same_mentor_pairs, result.different_mentor_pairs) == (1, 1)
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert (
        "same mentor did both modes for 1 submission(s); a different mentor for 1"
        in out
    )


def test_times_with_and_without_a_zone_for_one_submission_are_left_out(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4, zone="Z"),
        row("s002", "manual", 1, 10),
        row("s002", "assisted", 2, 4),
    ]
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert "s001 has times with a time zone and times without" in out
    assert "1 submissions with" in out


def test_the_same_start_in_both_modes_cannot_be_ordered(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 1, 4),
        row("s002", "manual", 1, 10),
        row("s002", "assisted", 2, 4),
    ]
    out = run([str(sheet(tmp_path, *lines))])[1]
    assert "s001 has the same start time in both modes" in out


def test_the_report_names_the_sheet_layout(tmp_path: Path) -> None:
    assert messages.TIMING_LAYOUT in run([str(sheet(tmp_path, *balanced_lines()))])[1]


def test_check_lists_every_problem_and_exits_one(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        "mentor-01,s002,x,1,1,valid,,,a,b,0,0,",
    ]
    code, out, err = run([str(sheet(tmp_path, *lines)), "--check"])
    assert code == 1 and out == "" and "Line 4" in err


def test_check_passes_on_a_clean_sheet_and_prints_no_figures(tmp_path: Path) -> None:
    code, out, err = run([str(sheet(tmp_path, *balanced_lines())), "--check"])
    assert (
        code == 0
        and err == ""
        and out.strip() == "ok: 8 rows, 4 submissions with both times."
    )


def test_dry_run_prints_the_report_and_writes_nothing(tmp_path: Path) -> None:
    target = tmp_path / "report.md"
    code, out, _ = run(
        [str(sheet(tmp_path, *balanced_lines())), "--dry-run", "--out", str(target)]
    )
    assert code == 0 and "reduction of 60 %" in out and "nothing was written" in out
    assert not target.exists()


def test_out_writes_the_report_and_never_overwrites(tmp_path: Path) -> None:
    path = sheet(tmp_path, *balanced_lines())
    target = tmp_path / "report.md"
    assert run([str(path), "--out", str(target)])[0] == 0
    assert "Grading time study" in target.read_text(encoding="utf-8")
    code, _, err = run([str(path), "--out", str(target)])
    assert code == 2 and "already exists" in err


def test_nothing_to_compare_is_a_problem(tmp_path: Path) -> None:
    code, _, err = run([str(sheet(tmp_path, row("s001", "manual", 1, 10)))])
    assert code == 1 and messages.TIMING_NO_PAIRS in err


def test_a_missing_column_or_file_is_exit_two_with_a_next_step(tmp_path: Path) -> None:
    broken = tmp_path / "broken.csv"
    broken.write_text("mentor,submission\nm,s\n", encoding="utf-8")
    code, _, err = run([str(broken)])
    assert code == 2 and "lacks the column(s)" in err and "protocol" in err
    code, _, err = run([str(tmp_path / "missing.csv")])
    assert code == 2 and "could not be read (FileNotFoundError)" in err


def test_the_older_nine_column_sheet_is_refused_with_a_next_step(
    tmp_path: Path,
) -> None:
    old = tmp_path / "old.csv"
    old.write_text(
        "mentor,submission,mode,session,start,end,idle_gaps,idle_seconds,machine_seconds\n"
        "mentor-01,s001,manual,1,2026-12-28T10:00:00,2026-12-28T10:10:00,0,0,\n",
        encoding="utf-8",
    )
    code, _, err = run([str(old)])
    assert (
        code == 2 and "older nine-column sheet" in err and "recording sheet v2" in err
    )


def test_a_header_with_no_rows_and_an_oversized_file_are_refused(
    tmp_path: Path,
) -> None:
    empty = tmp_path / "empty.csv"
    empty.write_text(HEADER + "\n", encoding="utf-8")
    with pytest.raises(SheetError, match="no rows"):
        read_sheet(empty)
    big = tmp_path / "big.csv"
    big.write_text(HEADER + "\n" + "x" * 1_000_001, encoding="utf-8")
    with pytest.raises(SheetError, match="larger than"):
        read_sheet(big)


def test_unknown_columns_are_ignored_and_reported(tmp_path: Path) -> None:
    path = tmp_path / "extra.csv"
    path.write_text(
        HEADER
        + ",notes\n"
        + row("s001", "manual", 1, 10)
        + ",secret comment\n"
        + row("s001", "assisted", 2, 4)
        + ",\n",
        encoding="utf-8",
    )
    code, out, _ = run([str(path)])
    assert (
        code == 0 and "unknown column(s): notes" in out and "secret comment" not in out
    )


def test_the_report_holds_numbers_and_ids_only(tmp_path: Path) -> None:
    code, out, _ = run([str(sheet(tmp_path, *balanced_lines()))])
    assert code == 0 and "mentor-01" not in out
