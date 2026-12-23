"""PRD G-4, acceptance A2 (design §11.2, Q46): the timed study's recording sheet and figures."""

from __future__ import annotations

import io
from pathlib import Path

import pytest

from grading import messages
from grading.timing import cli
from grading.timing.sheet import SheetError, read_sheet
from grading.timing.stats import figures, pair_rows

HEADER = (
    "mentor,submission,mode,session,start,end,idle_gaps,idle_seconds,machine_seconds"
)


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
) -> str:
    total = int(minutes * 60 + idle_seconds)
    end = (
        f"2026-12-28T{10 + total // 3600:02d}:{total % 3600 // 60:02d}:{total % 60:02d}"
    )
    return (
        f"{mentor},{submission},{mode},{session},2026-12-28T10:00:00,{end},"
        f"{idle_gaps},{idle_seconds},{machine}"
    )


def sheet(tmp_path: Path, *lines: str, name: str = "times.csv") -> Path:
    path = tmp_path / name
    path.write_text("\n".join([HEADER, *lines]) + "\n", encoding="utf-8")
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
        lines.append(row(f"s{index}", "manual", 1 + index % 2, manual))
        lines.append(row(f"s{index}", "assisted", 2 - index % 2, 4))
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
        lines.append(row(f"s{index}", "manual", 1, 10))
        lines.append(row(f"s{index}", "assisted", 2, 4))
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "Not counterbalanced" in out


def test_unpaired_duplicate_and_same_session_rows_are_left_out_and_said(
    tmp_path: Path,
) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        row("s002", "manual", 1, 10),  # no assisted time
        row("s003", "manual", 1, 10),
        row("s003", "assisted", 1, 4),  # same session
        row("s001", "manual", 2, 99),  # duplicate
    ]
    code, out, _ = run([str(sheet(tmp_path, *lines))])
    assert code == 0 and "1 submissions with" in out
    assert "s002 has only a manual time" in out
    assert "s003 has its manual and assisted times in the same session" in out
    assert "was already recorded on line 2" in out


def test_the_interval_is_the_same_every_time(tmp_path: Path) -> None:
    path = sheet(tmp_path, *balanced_lines())
    first = run([str(path)])[1]
    second = run([str(path)])[1]
    assert first == second and "95 % interval" in first


def test_one_submission_has_no_interval(tmp_path: Path) -> None:
    lines = [row("s001", "manual", 1, 10), row("s001", "assisted", 2, 4)]
    assert messages.TIMING_NO_INTERVAL in run([str(sheet(tmp_path, *lines))])[1]


@pytest.mark.parametrize(
    ("bad_line", "why"),
    [
        (
            "mentor-01,s1,manual,3,2026-12-28T10:00:00,2026-12-28T10:05:00,0,0,",
            "session must be 1 or 2",
        ),
        (
            "mentor-01,s1,both,1,2026-12-28T10:00:00,2026-12-28T10:05:00,0,0,",
            "mode must be",
        ),
        ("mentor-01,s1,manual,1,10:00,10:05,0,0,", "ISO 8601"),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:05:00,2026-12-28T10:00:00,0,0,",
            "end must be after start",
        ),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00,2,100,",
            "must add up to at least 180",
        ),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00,1,300,",
            "nothing was worked",
        ),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00,x,0,",
            "idle_gaps must be",
        ),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00,0,0,-4",
            "machine_seconds",
        ),
        (
            ",s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00,0,0,",
            "must not be empty",
        ),
        (
            "mentor-01,s1,manual,1,2026-12-28T10:00:00,2026-12-28T10:05:00Z,0,0,",
            "time zone",
        ),
    ],
)
def test_each_bad_row_is_named_by_line_and_left_out(
    tmp_path: Path, bad_line: str, why: str
) -> None:
    path = sheet(
        tmp_path, row("s9", "manual", 1, 10), row("s9", "assisted", 2, 4), bad_line
    )
    rows, problems = read_sheet(path)
    assert len(rows) == 2
    assert (
        len(problems) == 1 and problems[0].startswith("Line 4:") and why in problems[0]
    )


def test_check_lists_every_problem_and_exits_one(tmp_path: Path) -> None:
    lines = [
        row("s001", "manual", 1, 10),
        row("s001", "assisted", 2, 4),
        "mentor-01,s2,x,1,a,b,0,0,",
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
