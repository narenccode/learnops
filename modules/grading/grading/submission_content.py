"""Find the repository link, the demo link and the report in a submission (PRD B1.5, FR-G-01).

Rules 1 to 7 of B1.5, for plain online text and for editor HTML as Moodle 5.3 sends it (rule 5:
each paragraph and each line break ends a line; a no-break space in online text counts as a space).
The shared vectors in contracts/test-vectors/submission.v1.json are the reference.

What B1.5 calls "not defined in v1" is refused with NotDefinedInV1, never given a guessed result:
any HTML element other than <p> and <br>, any character reference (such as &amp;), and a no-break
space in a report file. This follows the stand-in reader of the B8.4 tests, which was checked
against the same vectors. Points that stay open and follow that reader as it is: a carriage return,
an empty label value, trailing white space, and a raw newline inside an HTML paragraph, which ends a
line here although the editor would show it inside one (B1.5 leaves line endings open).

Pure function: it reads no file and calls nothing. Downloading the report file is not done here.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from . import messages

NBSP: Final = " "
BYTE_ORDER_MARK: Final = "﻿"
REPORT_FILES: Final = ("report.md", "report.txt")  # rule 4, in this order

_ONLINE_SPACES: Final = " " + NBSP
_LABEL_LINE: Final = re.compile(
    # re.ASCII: without it, IGNORECASE also matches look-alike letters (the long s, a dotted
    # capital I), which are not labels (rule 6) and crashed the lookup (review on #317).
    rf"^[{_ONLINE_SPACES}]*(repository|demo|report):(.*)$",
    re.IGNORECASE | re.ASCII,
)
_LINE_END_TAG: Final = re.compile(r"</p\s*>|<br\s*/?>", re.IGNORECASE | re.ASCII)
# [^<>] and not [^>]: a run of "<" without ">" would otherwise be rescanned from every "<".
_P_OPEN_TAG: Final = re.compile(r"<p(\s[^<>]*)?>", re.IGNORECASE | re.ASCII)
_ANY_TAG: Final = re.compile(r"<[^<>]*>")
_CHARACTER_REFERENCE: Final = re.compile(
    r"&(#\d+|#x[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);"
)

ErrorCode = Literal["field_missing", "field_repeated"]
Reason = Literal["html_element", "character_reference", "report_file_no_break_space"]
Source = Literal["onlinetext", "report.md", "report.txt"]

_MESSAGES: Final[Mapping[Reason, str]] = {
    "html_element": messages.NOT_DEFINED_HTML_ELEMENT,
    "character_reference": messages.NOT_DEFINED_CHARACTER_REFERENCE,
    "report_file_no_break_space": messages.NOT_DEFINED_REPORT_FILE_SPACE,
}


class NotDefinedInV1(ValueError):
    """The submission holds something B1.5 v1 does not define. `reason` names what; the message
    never repeats the learner's text."""

    def __init__(self, reason: Reason) -> None:
        super().__init__(_MESSAGES[reason])
        self.reason: Reason = reason


@dataclass(frozen=True)
class Part:
    """Exactly one of `value` and `error` is set (rule 7)."""

    value: str | None = None
    error: ErrorCode | None = None


@dataclass(frozen=True)
class ReportPart(Part):
    source: Source | None = None
    words: int | None = None  # every piece between white space (B1.3 word_count)


@dataclass(frozen=True)
class SubmissionContent:
    repository: Part
    demo: Part
    report: ReportPart


def read_submission_content(
    onlinetext: str,
    onlinetext_format: Literal["plain", "html"],
    files: Mapping[str, str],
) -> SubmissionContent:
    """The three parts of one submission. `files` maps an uploaded file's name to its text, read as
    UTF-8; only report.md and report.txt are used (rule 4)."""
    if onlinetext_format == "html":
        onlinetext = _html_to_lines(onlinetext)
    elif onlinetext_format != "plain":
        raise ValueError(messages.UNKNOWN_ONLINETEXT_FORMAT)

    lines = onlinetext.split("\n")
    found: dict[str, list[str]] = {"repository": [], "demo": []}
    for index, line in enumerate(lines):
        match = _LABEL_LINE.match(line)
        if match is None:
            continue
        label = match.group(1).lower()
        if label == "report":  # rule 3: everything from here on is the report
            text = "\n".join(
                [match.group(2).lstrip(_ONLINE_SPACES), *lines[index + 1 :]]
            )
            report = _report(text.strip(), "onlinetext")
            break
        found[label].append(match.group(2).strip())  # rule 2; strip() includes NBSP
    else:
        report = _report_from_files(files)
    return SubmissionContent(
        repository=_part(found["repository"]), demo=_part(found["demo"]), report=report
    )


def _html_to_lines(html: str) -> str:
    """Rule 5: remove the markup; each paragraph and each line break ends a line."""
    text = _P_OPEN_TAG.sub("", _LINE_END_TAG.sub("\n", html))
    if _ANY_TAG.search(text):
        raise NotDefinedInV1("html_element")
    if _CHARACTER_REFERENCE.search(text):
        raise NotDefinedInV1("character_reference")
    return text


def _part(values: list[str]) -> Part:
    """Rule 7: missing or repeated before the report is an error; the first does not win."""
    if not values:
        return Part(error="field_missing")
    if len(values) > 1:
        return Part(error="field_repeated")
    return Part(value=values[0])


def _report(text: str, source: Source) -> ReportPart:
    return ReportPart(value=text, source=source, words=len(text.split()))


def _report_from_files(files: Mapping[str, str]) -> ReportPart:
    """Rule 4: report.md, else report.txt, read with a leading byte-order mark removed."""
    for name in REPORT_FILES:
        if name in files:
            text = files[name].removeprefix(BYTE_ORDER_MARK)
            if NBSP in text:  # B1.3: the NBSP rule is for online text only
                raise NotDefinedInV1("report_file_no_break_space")
            return _report(text, "report.md" if name == "report.md" else "report.txt")
    return ReportPart(error="field_missing")
