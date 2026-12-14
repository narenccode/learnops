"""A page or assignment body as safe HTML (FR-S-05; PRD SEC-05, C-08; Studio design §9)."""

from pathlib import Path

import pytest

from contracts import (
    extract_media_refs,
    read_marking_table,
    read_marking_table_html,
)
from studio.page_html import render_page

WEEKS = (
    Path(__file__).resolve().parents[3]
    / "testdata"
    / "b8-2-sample-course"
    / "package"
    / "weeks"
)

TABLE = """<!-- marking-table v1 -->
| Criterion | Points | Full marks when | Check |
|---|---|---|---|
| Demo | 10 | The link opens | http_ok:demo_url |
| Reflection | 5 | 150+ words | word_count:150 |
<!-- /marking-table -->"""


def test_markdown_becomes_html() -> None:
    page = render_page(
        "# Week 1\n\nRead [the guide](https://example.invalid/g).\n\n"
        "1. One\n2. Two\n\n```text\n<script> is shown as text\n```\n\n"
        "| A | B |\n|:--|--:|\n| 1 | 2 |\n"
    )
    assert "<h1>Week 1</h1>" in page.html
    assert 'href="https://example.invalid/g"' in page.html
    assert 'rel="noopener noreferrer"' in page.html
    assert "<ol>" in page.html and "<li>Two</li>" in page.html
    assert 'class="language-text"' in page.html
    assert "&lt;script&gt; is shown as text" in page.html
    assert 'style="text-align:right"' in page.html
    assert page.problems == () and page.removed == ()


@pytest.mark.parametrize("path", sorted(WEEKS.glob("*.md")), ids=lambda p: p.name)
def test_every_sample_body_renders(path: Path) -> None:
    body = path.read_text(encoding="utf-8")
    table = read_marking_table(body)
    page = render_page(body, assignment_points=table.points_total)
    assert "<h1>" in page.html
    assert page.problems == () and page.removed == ()
    if table.present:
        assert read_marking_table_html(page.html).criteria == table.criteria


@pytest.mark.parametrize(
    ("source", "gone", "reported"),
    [
        ("<script>alert(1)</script>", "alert", "<script>"),
        ("<style>p {color: red}</style>", "color", "<style>"),
        ('<iframe src="https://example.invalid/v"></iframe>', "iframe", "<iframe>"),
        ('<img src="a.png" onerror="alert(1)">', "onerror", "onerror attribute"),
        ('<p style="position:fixed">x</p>', "position", "style attribute"),
        ('<a href="javascript:alert(1)">x</a>', "javascript", "javascript: address"),
        ('<a href=" JaVa\tScRiPt:alert(1)">x</a>', "alert", "javascript: address"),
        ('<a href="data:text/html,x">x</a>', "data:", "data: address"),
        (
            '<video poster="javascript:alert(1)"></video>',
            "alert",
            "javascript: address",
        ),
        ("<form><input name=q></form>", "<input", "<form>"),
        (
            '<table data-marking-table="v1"></table>',
            "data-marking",
            "data-marking-table attribute",
        ),
    ],
)
def test_unsafe_content_is_removed_and_listed(
    source: str, gone: str, reported: str
) -> None:
    page = render_page(f"Before\n\n{source}\n\nAfter\n")
    assert gone not in page.html
    assert reported in page.removed
    assert "Before" in page.html and "After" in page.html


def test_a_removed_thing_is_listed_once() -> None:
    page = render_page("<iframe></iframe>\n\n<iframe></iframe>\n")
    assert page.removed == ("<iframe>",)


def test_media_references_stay_as_written() -> None:
    body = (
        "![A diagram](media/week-01/diagram.png)\n\n"
        '<video controls poster="media/poster.jpg">'
        '<source src="media/clip.mp4" type="video/mp4">'
        '<track src="media/clip.vtt" kind="captions"></video>\n\n'
        '<img src="data:image/png;base64,AAAA" alt="dot">\n'
    )
    page = render_page(body)
    assert extract_media_refs(page.html, "html") == extract_media_refs(body, "markdown")
    assert page.removed == ()


def test_the_marking_table_keeps_its_attribute_and_comments() -> None:
    page = render_page(f"# Task\n\n{TABLE}\n\nAfter the table.\n", assignment_points=15)
    assert 'data-marking-table="v1"' in page.html
    assert "<!-- marking-table v1 -->" in page.html
    assert "<!-- /marking-table -->" in page.html
    assert page.html.index("<h1>") < page.html.index("<table")
    assert page.html.index("</table>") < page.html.index("After the table.")
    assert read_marking_table_html(page.html).points_total == 15
    assert page.problems == ()


def test_a_link_defined_after_the_table_still_works() -> None:
    body = f"See [the notes][n].\n\n{TABLE}\n\n[n]: https://example.invalid/notes\n"
    page = render_page(body, assignment_points=15)
    assert 'href="https://example.invalid/notes"' in page.html


@pytest.mark.parametrize(
    ("body", "code"),
    [
        (TABLE, "points_mismatch"),
        ("# Task\n\nNo table here.\n", "no_table"),
        ("<!-- marking-table v1 -->\n", "table_not_closed"),
    ],
)
def test_a_wrong_or_missing_table_is_reported_not_repaired(
    body: str, code: str
) -> None:
    page = render_page(body, assignment_points=99)
    assert [p.code for p in page.problems] == [code]
    assert "data-marking-table" not in page.html


def test_a_table_swallowed_by_unclosed_html_is_reported() -> None:
    page = render_page(f"<script>\n\n{TABLE}\n", assignment_points=15)
    assert [p.code for p in page.problems] == ["table_hidden"]
    assert "data-marking-table" not in page.html


def test_a_page_without_points_needs_no_table() -> None:
    assert render_page("Just text.\n").problems == ()
