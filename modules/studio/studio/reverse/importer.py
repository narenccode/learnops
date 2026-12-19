"""A Moodle backup turned back into a course package (FR-S-08; PRD C1.7, B1, B1.4; design section 8).

`import_mbz` reads the backup and returns the files of a B1 package (`course.yaml` and one Markdown
body per page, assignment and label) with a report. The report is the other half of the result:
nothing is dropped silently. An item Studio does not make is listed and left out; a protected
item (B1.4) is left out and named; an unlock rule or an access rule a package cannot say is listed;
and whatever the shared validator finds in the result is part of it, so a package that would not
build says why before it is written anywhere.

A body keeps the HTML of the page as it is. Studio bodies are Markdown that may hold HTML, cleaned
when the course is built, so the text is not converted: it is checked by reading it back the way a
build reads it, and listed when it does not come out the same. The marking table is the exception:
the HTML table becomes the Markdown table of B1.3, read back to be sure it says the same.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from contracts import (
    FileState,
    ValidationConfig,
    read_marking_table,
    read_marking_table_html,
    validate_package,
)
from contracts.course_rules import check_points_total
from contracts.marking_table import END_MARKER, NO_CHECK, START_MARKER, HEADER_CELLS
from contracts.schema import identifier_pattern

from .. import messages
from ..page_html import render_page
from .archive import Limits, ReverseRefused, read_backup
from .reader import BackupActivity, BackupCourse, BackupSection, parse_backup

# The idnumbers of the items the course template owns (PRD B1.4). The schema holds the same two;
# a test keeps this copy from drifting.
DEFAULT_PROTECTED = ("final-project", "course-feedback")
_TYPES = {"page": "page", "assign": "assignment", "label": "label"}
_SPAN = re.compile(re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER), re.DOTALL)
_TABLE = re.compile(
    r"<table\b[^>]*\bdata-marking-table\s*=\s*[\"']v1[\"'][^>]*>.*?</table>",
    re.DOTALL | re.IGNORECASE,
)
_SPACES = re.compile(r"\s+")
_BETWEEN_TAGS = re.compile(r">\s+<")
MAX_RULE_SHOWN = 200  # how much of an unlock rule the report repeats


@dataclass(frozen=True)
class ReportItem:
    """`kind` is `not_imported`, `protected`, `warning` or `problem`; `place` says where."""

    kind: str
    place: str
    message: str


@dataclass(frozen=True)
class ImportReport:
    items: tuple[ReportItem, ...]
    sections: int  # how many sections the package has
    activities: int  # how many activities the package has

    def of(self, kind: str) -> list[ReportItem]:
        return [item for item in self.items if item.kind == kind]


@dataclass(frozen=True)
class ImportResult:
    """The package as `{path: text}` (`course.yaml` first) and what the import found."""

    files: dict[str, str]
    report: ImportReport

    @property
    def ok(self) -> bool:
        """True when the package passes the shared validator and every table could be read."""
        return not self.report.of("problem")


class _Notes:
    def __init__(self) -> None:
        self.items: list[ReportItem] = []

    def add(self, kind: str, place: str, message: str) -> None:
        self.items.append(ReportItem(kind, place, message))


@dataclass
class _Staged:
    section: BackupSection
    title: str
    entries: list[dict[str, Any]]
    bodies: dict[str, str]


def import_mbz(
    path: Path,
    *,
    timezone: str = "UTC",
    config: ValidationConfig | None = None,
    limits: Limits | None = None,
) -> ImportResult:
    """The package in the backup at `path`. Raises `ReverseRefused` for a backup that cannot be read.

    `timezone` turns a start time into the date a package keeps; `config` adds the idnumbers a
    site protects to the two defaults."""
    zone = _zone(timezone)
    name = Path(path).name
    files = read_backup(Path(path), limits or Limits())
    course = parse_backup(files, name)
    return _convert(course, zone, config or ValidationConfig(), name)


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ValueError, OSError, KeyError):
        raise ReverseRefused(
            messages.REVERSE_UNKNOWN_TIMEZONE.format(name=name)
        ) from None


def _convert(
    course: BackupCourse, zone: ZoneInfo, config: ValidationConfig, name: str
) -> ImportResult:
    notes = _Notes()
    protected = set(DEFAULT_PROTECTED) | set(config.protected_idnumbers)
    taken: set[str] = set()
    kept: dict[str, str] = {}  # cmid -> idnumber of what was brought in
    staged: list[_Staged] = []

    for section in sorted(course.sections, key=lambda item: item.number):
        place = f"section {section.number}"
        if section.number == 0:
            for cmid in section.sequence:
                activity = course.activities.get(cmid)
                if activity is not None:
                    notes.add(
                        "not_imported",
                        f"{place}, {_label(activity)}",
                        messages.REPORT_GENERAL_SECTION,
                    )
            continue
        title = section.title
        entries: list[dict[str, Any]] = []
        bodies: dict[str, str] = {}
        for cmid in section.sequence:
            activity = course.activities.get(cmid)
            if activity is None:
                continue
            made = _activity(
                activity,
                section,
                protected,
                taken,
                notes,
                f"{place}, {_label(activity)}",
            )
            if made is None:
                continue
            entry, body = made
            entries.append(entry)
            bodies[entry["body"]] = body
            kept[cmid] = entry["idnumber"]
            taken.add(entry["idnumber"])
        if not entries:
            why = (
                messages.REPORT_SECTION_EMPTY
                if section.sequence
                else messages.REPORT_SECTION_BLANK
            )
            notes.add("not_imported", place, why)
            continue
        if not title:
            title = f"Section {section.number}"
            notes.add(
                "warning",
                place,
                messages.REPORT_SECTION_TITLE.format(number=section.number),
            )
        if not section.visible:
            notes.add("warning", place, messages.REPORT_HIDDEN)
        staged.append(_Staged(section, title, entries, bodies))

    if not staged:
        raise ReverseRefused(messages.REVERSE_NOTHING.format(name=name))

    sections: list[dict[str, Any]] = []
    files: dict[str, str] = {}
    for item in staged:
        unlock = _unlock(
            item.section, kept, zone, f"section {item.section.number}", notes
        )
        sections.append(
            {
                "number": item.section.number,
                "title": item.title,
                "unlock": unlock,
                "activities": item.entries,
            }
        )
        files.update(item.bodies)

    slug = re.sub(r"[^a-z0-9]+", "-", course.shortname.lower()).strip("-") or "course"
    notes.add("warning", "course", messages.REPORT_SLUG.format(slug=slug))
    points = sum(entry.get("points", 0) for item in staged for entry in item.entries)
    total = _whole(course.total_points, points)
    # The gradebook total of a real course counts the protected assignments, which the package does
    # not hold. Only when they explain the whole difference is the total that of the package.
    left_out = sum(
        _points(activity.grade) or 0
        for activity in course.activities.values()
        if activity.kind == "assign" and activity.idnumber in protected
    )
    if total == points + left_out:
        total = points
    document = {
        "schema": "learnops.course/v1",
        "course": {
            "shortname": course.shortname,
            "fullname": course.fullname,
            "slug": slug,
            "total_points": total,
            "mode": "full",
        },
        "sections": sections,
    }
    text = yaml.safe_dump(document, allow_unicode=True, sort_keys=False, width=1000)
    package = {"course.yaml": text, **files}
    _validate(document, package, config, notes)
    return ImportResult(
        package,
        ImportReport(
            tuple(notes.items),
            sections=len(sections),
            activities=sum(len(item.entries) for item in staged),
        ),
    )


def _label(activity: BackupActivity) -> str:
    if activity.idnumber:
        return f"`{activity.idnumber}` ('{activity.title}')"
    return f"'{activity.title}'"


def _whole(value: str | None, fallback: int) -> int:
    """A whole number of points from Moodle's text, or `fallback`."""
    parsed = _points(value)
    return fallback if parsed is None else parsed


def _points(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        number = Decimal(value)
    except InvalidOperation:
        return None
    if not number.is_finite() or number < 0 or number != number.to_integral_value():
        return None
    return int(number)


def _activity(
    activity: BackupActivity,
    section: BackupSection,
    protected: set[str],
    taken: set[str],
    notes: _Notes,
    place: str,
) -> tuple[dict[str, Any], str] | None:
    idnumber = activity.idnumber
    if idnumber in protected:
        notes.add(
            "protected", place, messages.REPORT_PROTECTED.format(idnumber=idnumber)
        )
        return None
    if activity.kind not in _TYPES:
        message = (
            messages.REPORT_WEB_LINK
            if activity.kind == "url"
            else messages.REPORT_KIND.format(kind=activity.kind)
        )
        notes.add("not_imported", place, message)
        return None
    if idnumber is None or not identifier_pattern().match(idnumber):
        notes.add("not_imported", place, messages.REPORT_NO_IDNUMBER)
        return None
    if idnumber in taken:
        notes.add(
            "not_imported", place, messages.REPORT_DUPLICATE.format(idnumber=idnumber)
        )
        return None
    if not activity.visible:
        notes.add("warning", place, messages.REPORT_HIDDEN)
    if activity.availability and not _no_rule(activity.availability):
        notes.add(
            "warning",
            place,
            messages.REPORT_ACTIVITY_RULE.format(
                rule=activity.availability[:MAX_RULE_SHOWN]
            ),
        )

    html = activity.html or ""
    if "@@PLUGINFILE@@" in html:
        notes.add("warning", place, messages.REPORT_MEDIA)
    is_assignment = activity.kind == "assign"
    entry: dict[str, Any] = {
        "type": _TYPES[activity.kind],
        "idnumber": idnumber,
        "title": activity.title or idnumber,
    }
    path = f"weeks/{section.number:02d}-{idnumber}.md"
    entry["body"] = path
    points: int | None = None
    table_ok = True
    if is_assignment:
        points = _points(activity.grade)
        if points is None:
            notes.add(
                "problem", place, messages.REPORT_POINTS.format(grade=activity.grade)
            )
        else:
            entry["points"] = points
        entry["submission"] = list(activity.submission)
        entry["completion"] = "submit"
        if not activity.completes_on_submit:
            notes.add("warning", place, messages.REPORT_COMPLETION)
        html, problem = _table_to_markdown(html)
        if problem is not None:
            table_ok = False
            notes.add("problem", place, problem)
    body = html.strip() + "\n"
    _check_reading(
        body, activity.html or "", points if table_ok else None, place, notes
    )
    return entry, body


def _check_reading(
    body: str, original: str, points: int | None, place: str, notes: _Notes
) -> None:
    """Read the body the way a build does and say what differs from what Moodle held."""
    rendered = render_page(body, assignment_points=points)
    for problem in rendered.problems:
        notes.add(
            "problem",
            place,
            messages.REPORT_TABLE_UNREADABLE.format(
                message=problem.message, hint=problem.fix_hint
            ),
        )
    if rendered.removed:
        notes.add(
            "warning",
            place,
            messages.REPORT_REMOVED.format(removed=", ".join(rendered.removed)),
        )
    elif not rendered.problems and _squeeze(rendered.html) != _squeeze(original):
        notes.add("warning", place, messages.REPORT_CHANGED)


def _squeeze(html: str) -> str:
    # Moodle writes a non-breaking space as the character, the renderer as `&nbsp;`: the same text.
    html = html.replace("&nbsp;", "\xa0")
    return _SPACES.sub(" ", _BETWEEN_TAGS.sub("><", html)).strip()


# --- the marking table ----------------------------------------------------------------------------


def _table_to_markdown(html: str) -> tuple[str, str | None]:
    """The description with its HTML marking table written as the Markdown table of B1.3.

    Returns the text and, when the table is missing, unreadable or cannot be written in the
    Markdown form, why. The text is then left as it was."""
    found = _SPAN.search(html) or _TABLE.search(html)
    if found is None:
        return html, messages.REPORT_TABLE_MISSING
    table = read_marking_table_html(found.group(0))
    if table.kind != "table" or table.problem is not None:
        problem = table.problem
        if problem is None:
            return html, messages.REPORT_TABLE_MISSING
        return html, messages.REPORT_TABLE_UNREADABLE.format(
            message=problem.message, hint=problem.fix_hint
        )
    rows = [
        (c.name, str(c.points), c.full_marks_when, _check_cell(c))
        for c in table.criteria
    ]
    if any(
        ("|" in cell or "\n" in cell or "\r" in cell) for row in rows for cell in row
    ):
        return html, messages.REPORT_TABLE_CELL
    block = "\n".join(
        [
            START_MARKER,
            "| " + " | ".join(HEADER_CELLS) + " |",
            "|---|---|---|---|",
            *("| " + " | ".join(row) + " |" for row in rows),
            END_MARKER,
        ]
    )
    if read_marking_table(block).criteria != table.criteria:
        return html, messages.REPORT_TABLE_CELL  # a cell the reader would change
    return f"{html[: found.start()]}\n\n{block}\n\n{html[found.end() :]}", None


def _check_cell(criterion: Any) -> str:
    checks = [
        check.name if check.argument is None else f"{check.name}:{check.argument}"
        for check in criterion.checks
    ]
    return "; ".join(checks) or NO_CHECK


# --- the unlock rule --------------------------------------------------------------------------------


def _unlock(
    section: BackupSection,
    kept: dict[str, str],
    zone: ZoneInfo,
    place: str,
    notes: _Notes,
) -> dict[str, Any]:
    """`unlock` of a package from Moodle's availability JSON of a section.

    A package can say two things: complete the earlier task, and start from a date. A rule made of
    anything else is not guessed at: the section is imported open and the rule is listed."""
    unlock: dict[str, Any] = {"after": None}
    if not section.availability or _no_rule(section.availability):
        return unlock
    conditions = _understood(section.availability)
    if conditions is None:
        shown = section.availability[:MAX_RULE_SHOWN]
        notes.add("warning", place, messages.REPORT_UNLOCK.format(rule=shown))
        return unlock
    for condition in conditions:
        if condition["type"] == "completion":
            idnumber = kept.get(str(condition["cm"]))
            if idnumber is None:
                notes.add("warning", place, messages.REPORT_UNLOCK_LEFT_OUT)
            else:
                unlock["after"] = idnumber
        else:
            moment = datetime.fromtimestamp(condition["t"], zone)
            unlock["start_date"] = moment.strftime("%Y-%m-%d")
            if (moment.hour, moment.minute, moment.second) != (0, 0, 0):
                notes.add(
                    "warning",
                    place,
                    messages.REPORT_TIME_OF_DAY.format(
                        time=moment.strftime("%Y-%m-%d %H:%M"),
                        date=unlock["start_date"],
                    ),
                )
    return unlock


def _no_rule(availability: str) -> bool:
    """True for a restriction tree with no conditions: Moodle keeps one after a rule is removed."""
    try:
        rule = json.loads(availability)
    except ValueError:
        return False
    return isinstance(rule, dict) and rule.get("c") == []


def _understood(availability: str) -> list[dict[str, Any]] | None:
    """The conditions of a rule of the two kinds a package can say, or None if it holds anything else."""
    try:
        rule = json.loads(availability)
    except ValueError:
        return None
    if not isinstance(rule, dict) or rule.get("op") != "&":
        return None
    conditions = rule.get("c")
    if not isinstance(conditions, list) or not conditions:
        return None
    seen: set[str] = set()
    for condition in conditions:
        if not isinstance(condition, dict):
            return None
        kind = condition.get("type")
        if kind in seen:  # two of a kind is more than a package can say
            return None
        if (
            kind == "completion"
            and condition.get("e") == 1
            and _is_int(condition.get("cm"))
        ):
            seen.add(kind)
        elif (
            kind == "date"
            and condition.get("d") == ">="
            and _is_int(condition.get("t"))
        ):
            seen.add(kind)
        else:
            return None
    return conditions


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


# --- what the shared validator says -------------------------------------------------------------------


def _place_of(
    document: dict[str, Any], idnumber: str | None, location: tuple[Any, ...]
) -> str:
    """Where a validator finding is, in words a mentor can use: the item, the section or the course.

    The validator gives a path inside course.yaml; `sections[i].activities[j]` is turned into the
    idnumber of that item and `sections[i]` into its section number."""
    if idnumber:
        return f"`{idnumber}`"
    try:
        if (
            len(location) >= 4
            and location[0] == "sections"
            and location[2] == "activities"
        ):
            section = document["sections"][location[1]]
            return f"`{section['activities'][location[3]]['idnumber']}`"
        if len(location) >= 2 and location[0] == "sections":
            return f"section {document['sections'][location[1]]['number']}"
    except (IndexError, KeyError, TypeError):
        pass
    return "course.yaml"


class _Memory:
    """A package held in memory, for the shared validator (`PackageSource`)."""

    def __init__(self, files: dict[str, str]) -> None:
        self._files = files

    def file_state(self, rel: str) -> FileState:
        return FileState.OK if rel in self._files else FileState.MISSING

    def read_text(self, rel: str) -> str:
        if rel not in self._files:
            raise FileNotFoundError(rel)
        return self._files[rel]


def _validate(
    document: dict[str, Any],
    package: dict[str, str],
    config: ValidationConfig,
    notes: _Notes,
) -> None:
    report = validate_package(_Memory(package), config=config)
    issues = [*report.errors, *check_points_total(document)]
    for issue in issues:
        place = _place_of(document, issue.idnumber, tuple(issue.location or ()))
        notes.add(
            "problem",
            place,
            messages.REPORT_PACKAGE_PROBLEM.format(
                message=issue.message, hint=issue.fix_hint
            ),
        )
