"""FR-S-04: the marking table as HTML, and reading that HTML back (PRD B1.3)."""

from __future__ import annotations

from pathlib import Path

import pytest

from contracts import (
    Check,
    Criterion,
    MarkingTable,
    read_marking_table,
    read_marking_table_html,
    render_marking_table_html,
)

ROOT = Path(__file__).resolve().parents[3]
TASK_BODIES = sorted(
    [
        *(ROOT / "contracts" / "examples" / "course-package.v1").rglob("*-task.md"),
        *(ROOT / "testdata" / "b8-2-sample-course" / "package").rglob("*-task.md"),
    ]
)

HEADER = (
    "<tr><th>Criterion</th><th>Points</th><th>Full marks when</th><th>Check</th></tr>"
)
ROW = "<tr><td>Demo</td><td>4</td><td>It opens</td><td>http_ok:demo_url</td></tr>"
READ_ROW = Criterion("Demo", 4, "It opens", (Check("http_ok", "demo_url"),))


def markdown(*rows: str) -> str:
    return "\n".join(
        [
            "<!-- marking-table v1 -->",
            "| Criterion | Points | Full marks when | Check |",
            "|---|---|---|---|",
            *rows,
            "<!-- /marking-table -->",
        ]
    )


def html_table(*rows: str, attributes: str = 'data-marking-table="v1"') -> str:
    return f"<table {attributes}><tbody>{''.join(rows)}</tbody></table>"


def render(text: str, points: int) -> str:
    result = render_marking_table_html(read_marking_table(text), points)
    assert result.problem is None
    assert result.html is not None
    return result.html


def test_the_example_and_sample_course_bodies_are_found() -> None:
    assert len(TASK_BODIES) >= 6


@pytest.mark.parametrize(
    "path", TASK_BODIES, ids=lambda p: f"{p.parent.parent.name}-{p.name}"
)
def test_every_example_and_sample_table_reads_back_unchanged(path: Path) -> None:
    table = read_marking_table(path.read_text(encoding="utf-8"))
    assert table.kind == "table"
    assert table.points_total is not None
    result = render_marking_table_html(table, table.points_total)
    assert result.html is not None
    assert read_marking_table_html(result.html) == table


def test_the_html_keeps_the_attribute_and_the_marker_comments() -> None:
    html = render(markdown("| Demo | 4 | It opens | http_ok:demo_url |"), 4)
    lines = html.splitlines()
    assert lines[0] == "<!-- marking-table v1 -->"
    assert lines[-1] == "<!-- /marking-table -->"
    assert '<table data-marking-table="v1">' in lines
    assert HEADER in lines
    assert ROW in lines


def test_the_check_column_is_written_in_one_form() -> None:
    html = render(
        markdown(
            "| A | 1 | x |  repo_file:README.md ;command:setup |",
            "| B | 1 | y |  |",
        ),
        2,
    )
    assert "<td>repo_file:README.md; command:setup</td>" in html
    assert "<td>—</td>" in html


def test_cell_text_is_never_read_as_markup() -> None:
    text = markdown(
        '| <script>alert(1)</script> | 1 | a < b & "c" **d** | command:<x> |'
    )
    html = render(text, 1)
    assert "<script>" not in html
    assert "<x>" not in html
    assert read_marking_table_html(html) == read_marking_table(text)


def test_points_that_do_not_add_up_are_refused() -> None:
    table = read_marking_table(markdown("| Demo | 4 | It opens | — |"))
    result = render_marking_table_html(table, 10)
    assert result.html is None
    assert result.problem is not None
    assert result.problem.code == "points_mismatch"
    assert "4" in result.problem.message and "10" in result.problem.message
    assert result.problem.fix_hint


def test_a_body_without_a_table_is_refused() -> None:
    result = render_marking_table_html(read_marking_table("Just text."), 10)
    assert result.html is None
    assert result.problem is not None
    assert result.problem.code == "no_table"


def test_an_unreadable_table_keeps_its_own_problem() -> None:
    table = read_marking_table(markdown("| Demo | four | It opens | — |"))
    result = render_marking_table_html(table, 4)
    assert result.html is None
    assert result.problem == table.problem


@pytest.mark.parametrize(
    "html",
    [
        pytest.param(html_table(HEADER, ROW), id="plain"),
        pytest.param(
            "<div><p>Intro</p>" + html_table(HEADER, ROW) + "</div>", id="inside-text"
        ),
        pytest.param(
            html_table(
                HEADER,
                ROW,
                attributes='class="table" style="width:100%" data-marking-table="v1"',
            ),
            id="extra-attributes",
        ),
        pytest.param(
            html_table(
                HEADER,
                "<tr>\n  <td><p><strong>Demo</strong></p></td>\n  <td>4&nbsp;</td>\n"
                "  <td>It\n  opens<br></td>\n  <td> http_ok:demo_url </td>\n</tr>",
            ),
            id="editor-markup",
        ),
        pytest.param(
            '<table data-marking-table="v1"><caption>Marks</caption><thead>'
            + HEADER
            + "</thead><tbody>"
            + ROW
            + "</tbody></table>",
            id="caption-and-thead",
        ),
        pytest.param(
            '<table data-marking-table="v1"><tr><th>Criterion<th>Points<th>Full marks when'
            "<th>Check<tr><td>Demo<td>4<td>It opens<td>http_ok:demo_url</table>",
            id="no-closing-tags",
        ),
    ],
)
def test_html_as_an_editor_may_store_it_still_reads(html: str) -> None:
    assert read_marking_table_html(html) == MarkingTable("table", (READ_ROW,), 4)


@pytest.mark.parametrize(
    "html",
    [
        "",
        "<p>No table here.</p>",
        "<table><tr><td>layout</td></tr></table>",
        "<!-- " + html_table(HEADER, ROW) + " -->",
    ],
)
def test_html_without_a_marked_table_has_none(html: str) -> None:
    assert read_marking_table_html(html) == MarkingTable("none")


@pytest.mark.parametrize(
    ("html", "code", "row"),
    [
        (html_table(HEADER, ROW) * 2, "several_tables", None),
        (
            html_table(HEADER, ROW, attributes='data-marking-table="v2"'),
            "unknown_version",
            None,
        ),
        (
            "<!-- marking-table v1 --><table><tr><td>x</td></tr></table>",
            "attribute_missing",
            None,
        ),
        ('<table data-marking-table="v1">' + HEADER + ROW, "table_not_closed", None),
        (html_table(), "no_header", None),
        (html_table(ROW), "bad_header", None),
        (html_table(HEADER), "no_criteria", None),
        (html_table(HEADER, "<tr><td>a</td><td>1</td></tr>"), "wrong_cell_count", 1),
        (html_table(HEADER, ROW, "<tr></tr>"), "wrong_cell_count", 2),
        (html_table(HEADER, '<tr><td colspan="4">a</td></tr>'), "merged_cells", 1),
        (html_table(HEADER, "loose words", ROW), "unexpected_text", None),
        (html_table(HEADER, "<tr><td><table></table></td></tr>"), "nested_table", None),
        (
            html_table(HEADER, "<tr><td> </td><td>1</td><td>x</td><td></td></tr>"),
            "empty_criterion",
            1,
        ),
        (
            html_table(HEADER, "<tr><td>a</td><td>1.5</td><td>x</td><td></td></tr>"),
            "bad_points",
            1,
        ),
        (
            html_table(HEADER, "<tr><td>a</td><td>1</td><td>x</td><td>nope</td></tr>"),
            "invalid_check",
            1,
        ),
    ],
)
def test_a_changed_table_is_refused_not_repaired(
    html: str, code: str, row: int | None
) -> None:
    result = read_marking_table_html(html)
    assert result.kind == "unreadable"
    assert result.points_total is None
    assert result.criteria == ()
    assert result.problem is not None
    assert (result.problem.code, result.problem.row) == (code, row)
    assert result.problem.message and result.problem.fix_hint
    assert "{" not in result.problem.message + result.problem.fix_hint


@pytest.mark.parametrize(
    "html", ["<![x", "<![x[ y ]]>", "<table data-marking-table=v1"]
)
def test_broken_html_is_an_answer_not_a_crash(html: str) -> None:
    assert read_marking_table_html(html).kind in ("none", "unreadable")


@pytest.mark.parametrize(
    "footer",
    [
        "<tfoot><tr><td>Total</td><td>4</td><td></td><td></td></tr></tfoot>",
        "<tfoot><td>Total</td></tfoot>",
    ],
)
def test_a_row_in_the_table_footer_is_refused_not_counted(footer: str) -> None:
    result = read_marking_table_html(
        f'<table data-marking-table="v1"><tbody>{HEADER}{ROW}</tbody>{footer}</table>'
    )
    assert result.kind == "unreadable"
    assert result.points_total is None
    assert result.problem is not None
    assert result.problem.code == "footer_row"
    assert result.problem.message and result.problem.fix_hint


def test_an_empty_table_footer_changes_nothing() -> None:
    html = html_table(HEADER, ROW).replace("</table>", "<tfoot> </tfoot></table>")
    assert read_marking_table_html(html) == MarkingTable("table", (READ_ROW,), 4)


@pytest.mark.parametrize("tag", ["script", "style"])
def test_script_and_style_text_is_not_cell_text(tag: str) -> None:
    hidden = f"<{tag}>alert(1)</{tag}>"
    row = ROW.replace("Demo", f"Demo{hidden}").replace("</tr>", f"{hidden}</tr>")
    assert read_marking_table_html(html_table(HEADER, row)) == MarkingTable(
        "table", (READ_ROW,), 4
    )
