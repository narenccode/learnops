"""FR-G-01, the submission-content part: PRD B1.5 rules 1 to 7.

Every case of the shared vectors (contracts/test-vectors/submission.v1.json) must give its expected
parts (PRD B1.5: "Every module that reads submissions must give these results"). The other tests
use fictional text shaped like the answers seen on the Moodle 5.3 lab on 7 December 2026. What B1.5
leaves "not defined in v1" is refused with a reason, never given a guessed result.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from grading.submission_content import (
    NotDefinedInV1,
    Part,
    ReportPart,
    SubmissionContent,
    read_submission_content,
)

ROOT = Path(__file__).resolve().parents[3]
VECTORS = json.loads(
    (ROOT / "contracts" / "test-vectors" / "submission.v1.json").read_text(
        encoding="utf-8"
    )
)
NBSP = " "


def as_vector(content: SubmissionContent) -> dict[str, Any]:
    """The result in the vectors' form: a value or an error; the report also has source and words."""

    def part(item: Part) -> dict[str, Any]:
        if item.error is not None:
            return {"error": item.error}
        found: dict[str, Any] = {"value": item.value}
        if isinstance(item, ReportPart):
            found |= {"source": item.source, "words": item.words}
        return found

    return {
        "repository": part(content.repository),
        "demo": part(content.demo),
        "report": part(content.report),
    }


def read(case_input: dict[str, Any]) -> SubmissionContent:
    files = {item["name"]: item["text"] for item in case_input["files"]}
    return read_submission_content(
        case_input["onlinetext"], case_input["onlinetext_format"], files
    )


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda case: case["id"])
def test_every_shared_vector_gives_its_expected_parts(case: dict[str, Any]) -> None:
    assert as_vector(read(case["input"])) == case["expected"]


def test_all_twenty_vectors_are_run() -> None:
    assert len(VECTORS["cases"]) == 20


# --- shapes seen on the Moodle 5.3 lab (fictional text) ----------------------------------------


def test_a_paragraph_with_attributes_and_line_breaks() -> None:
    html = (
        '<p dir="ltr" style="text-align: left;">Repository: https://example.org/l1/repo'
        f"<br />Demo: https://example.org/l1/demo{NBSP}<br />"
        f"Report: Second test, line break after each line. {NBSP} {NBSP}</p>"
    )
    content = read_submission_content(html, "html", {})
    assert content.repository.value == "https://example.org/l1/repo"
    assert content.demo.value == "https://example.org/l1/demo"
    assert content.report.value == "Second test, line break after each line."
    assert content.report.words == 7


def test_one_pasted_paragraph_is_not_repaired() -> None:
    html = (
        f"<p>Repository: https://example.org/l2/repo{NBSP} {NBSP} "
        f"Demo: https://example.org/l2/demo{NBSP} {NBSP} Report: A short note.{NBSP}</p>"
    )
    content = read_submission_content(html, "html", {})
    assert content.repository.value is not None
    assert content.repository.value.startswith("https://example.org/l2/repo")
    assert "Demo:" in content.repository.value
    assert content.demo.error == "field_missing"
    assert content.report.error == "field_missing"


def test_capital_p_and_br_are_allowed() -> None:
    html = "<P>Repository: https://example.org/r</P><P>Demo: https://example.org/d<BR>Report: ok</P>"
    content = read_submission_content(html, "html", {})
    assert (content.repository.value, content.demo.value, content.report.value) == (
        "https://example.org/r",
        "https://example.org/d",
        "ok",
    )


# --- the report file --------------------------------------------------------------------------


def test_a_report_section_wins_over_a_report_file() -> None:
    text = "Repository: r\nDemo: d\nReport: In the text."
    content = read_submission_content(text, "plain", {"report.md": "In the file."})
    assert (content.report.value, content.report.source) == (
        "In the text.",
        "onlinetext",
    )


def test_other_files_are_ignored_and_names_are_exact() -> None:
    files = {"Report.md": "wrong case", "notes.md": "other", "report.pdf": "binary"}
    content = read_submission_content("Repository: r\nDemo: d", "plain", files)
    assert content.report.error == "field_missing"


def test_empty_online_text_misses_every_part() -> None:
    content = read_submission_content("", "plain", {})
    assert as_vector(content) == {
        "repository": {"error": "field_missing"},
        "demo": {"error": "field_missing"},
        "report": {"error": "field_missing"},
    }


# --- what B1.5 v1 does not define is refused, never guessed -------------------------------------


@pytest.mark.parametrize(
    ("html", "reason"),
    [
        ("<p>Report: R&amp;D notes</p>", "character_reference"),
        ("<p>Report: one&nbsp;two</p>", "character_reference"),
        ("<p>Report: &#38; and &#x26;</p>", "character_reference"),
        ('<p>Demo: <a href="https://example.org/d">link</a></p>', "html_element"),
        ("<div>Repository: https://example.org/r</div>", "html_element"),
        ("<DIV>Repository: https://example.org/r</DIV>", "html_element"),
        ("<p>Report: <strong>bold</strong></p>", "html_element"),
    ],
)
def test_undefined_html_is_refused_with_a_reason(html: str, reason: str) -> None:
    with pytest.raises(NotDefinedInV1) as raised:
        read_submission_content(html, "html", {})
    assert raised.value.reason == reason
    assert "example.org" not in str(raised.value)  # learner text is never repeated


def test_a_no_break_space_in_a_report_file_is_refused() -> None:
    with pytest.raises(NotDefinedInV1) as raised:
        read_submission_content(
            "Repository: r\nDemo: d", "plain", {"report.txt": f"a{NBSP}b"}
        )
    assert raised.value.reason == "report_file_no_break_space"


def test_an_ampersand_in_plain_text_is_just_text() -> None:
    content = read_submission_content("Report: R&amp;D", "plain", {})
    assert content.report.value == "R&amp;D"


def test_an_unknown_format_is_refused() -> None:
    with pytest.raises(ValueError):
        read_submission_content("Report: x", "markdown", {})  # type: ignore[arg-type]


# --- size ---------------------------------------------------------------------------------------


def test_a_large_submission_is_read() -> None:
    report = "word " * 200_000
    content = read_submission_content(
        "<p>Repository: r</p><p>Demo: d</p><p>Report: " + report + "</p>", "html", {}
    )
    assert content.report.words == 200_000


# --- review on #317: look-alike letters, slow scans ---------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "Repoſitory: https://example.org/x",  # long s matches s without re.ASCII
        "Reposİtory: https://example.org/x",  # dotted capital I matches i
        "Reporṫ: x",  # a combining dot after the t
        "KDemo: https://example.org/x",  # Kelvin sign before a label
    ],
)
def test_a_look_alike_label_is_not_a_label_and_does_not_crash(line: str) -> None:
    content = read_submission_content(line, "plain", {})
    assert content.repository.error == "field_missing"
    assert content.demo.error == "field_missing"
    assert content.report.error == "field_missing"


def test_many_unclosed_angle_brackets_are_read_quickly() -> None:
    import time

    started = time.perf_counter()
    content = read_submission_content("<p>Report: " + "<" * 50_000 + "</p>", "html", {})
    assert time.perf_counter() - started < 0.5
    assert content.report.words == 1
