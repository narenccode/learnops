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

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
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
from . import archive
from .archive import Limits, ReverseRefused, read_backup, read_stored_files
from .reader import BackupActivity, BackupCourse, BackupSection, parse_backup

# The idnumbers of the items the course template owns (PRD B1.4). The schema holds the same two;
# a test keeps this copy from drifting.
DEFAULT_PROTECTED = ("final-project", "course-feedback")
_TYPES = {
    "page": "page",
    "assign": "assignment",
    "label": "label",
    "h5pactivity": "h5p",
}
H5P_FOLDER = (
    "practice"  # where an imported .h5p goes in the package, named by its idnumber
)
_SHA1 = re.compile(r"[0-9a-f]{40}")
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
    # The package's files that are not text (an `.h5p` of a practice item), by path in the package.
    # Empty for a backup with none; a caller that writes only `files` loses them, so write both.
    binary_files: dict[str, bytes] = field(default_factory=dict)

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
    binaries: dict[str, bytes]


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
    limits = limits or Limits()
    stored = _stored_packages(Path(path), course, limits)
    return _convert(course, zone, config or ValidationConfig(), name, stored, limits)


def _stored_packages(
    path: Path, course: BackupCourse, limits: Limits
) -> dict[str, bytes]:
    """The `.h5p` files of the practice items, read in a second pass, or nothing when there are none.

    Only a file the backup lists with a size an `.h5p` may have is asked for."""
    wanted = {
        _stored_name(activity.h5p_file.content_hash)
        for activity in course.activities.values()
        if activity.h5p_file is not None
        and activity.h5p_file.size <= archive.MAX_H5P_BYTES
        and _SHA1.fullmatch(activity.h5p_file.content_hash)
    }
    return read_stored_files(path, limits, wanted) if wanted else {}


def _check_package_size(
    binary_files: dict[str, bytes], limits: Limits, name: str
) -> None:
    """Refuse a package whose practice files together are larger than a backup may unpack to.

    One stored file can be named by many activities and each gets its own path in the package, so a
    small backup could otherwise be written out many times over (review of #726). The count is made
    here, before the result exists, so neither the command line nor the queue writes anything."""
    total = sum(len(data) for data in binary_files.values())
    if total > limits.max_unpacked_bytes:
        raise ReverseRefused(
            messages.REVERSE_PRACTICE_TOO_LARGE.format(
                name=name,
                total=_megabytes(total),
                limit=_megabytes(limits.max_unpacked_bytes),
            )
        )


def _megabytes(size: int) -> str:
    """`size` in megabytes with up to two decimals and no trailing zeros: 200, 1.53, 0.95."""
    return f"{size / (1024 * 1024):.2f}".rstrip("0").rstrip(".")


def _stored_name(content_hash: str) -> str:
    return f"files/{content_hash[:2]}/{content_hash}"


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ValueError, OSError, KeyError):
        raise ReverseRefused(
            messages.REVERSE_UNKNOWN_TIMEZONE.format(name=name)
        ) from None


def _convert(
    course: BackupCourse,
    zone: ZoneInfo,
    config: ValidationConfig,
    name: str,
    stored: dict[str, bytes],
    limits: Limits,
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
        binaries: dict[str, bytes] = {}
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
                stored,
            )
            if made is None:
                continue
            entry, body, binary = made
            entries.append(entry)
            if body is not None:
                bodies[entry["body"]] = body
            if binary is not None:
                binaries[binary[0]] = binary[1]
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
        staged.append(_Staged(section, title, entries, bodies, binaries))

    if not staged:
        raise ReverseRefused(messages.REVERSE_NOTHING.format(name=name))

    sections: list[dict[str, Any]] = []
    files: dict[str, str] = {}
    binary_files: dict[str, bytes] = {}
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
        binary_files.update(item.binaries)

    _check_package_size(binary_files, limits, name)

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
    _validate(document, package, binary_files, config, notes)
    return ImportResult(
        package,
        ImportReport(
            tuple(notes.items),
            sections=len(sections),
            activities=sum(len(item.entries) for item in staged),
        ),
        binary_files,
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
    stored: dict[str, bytes],
) -> tuple[dict[str, Any], str | None, tuple[str, bytes] | None] | None:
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

    if activity.kind == "h5pactivity":
        return _h5p_activity(activity, stored, notes, place)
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
    return entry, body, None


def _h5p_activity(
    activity: BackupActivity,
    stored: dict[str, bytes],
    notes: _Notes,
    place: str,
) -> tuple[dict[str, Any], str | None, tuple[str, bytes] | None] | None:
    """A practice item: an `h5p` entry that is never graded, and its file kept exactly as it is.

    The file is kept only when the backup names it, its size is one an `.h5p` may have, the bytes
    match the hash the backup lists, and it is a zip that holds `h5p.json`. The zip is only listed,
    never unpacked, and nothing in it is read. The path in the package is made from the idnumber
    (already checked against the B1 pattern), never from a name the backup holds."""
    idnumber = str(activity.idnumber)
    limit = f"{archive.MAX_H5P_BYTES / 2**20:g} MB"
    listed = activity.h5p_file
    if listed is None:
        notes.add(
            "not_imported", place, messages.REPORT_H5P_NO_FILE.format(idnumber=idnumber)
        )
        return None
    if listed.size > archive.MAX_H5P_BYTES:
        notes.add(
            "not_imported",
            place,
            messages.REPORT_H5P_TOO_BIG.format(idnumber=idnumber, limit=limit),
        )
        return None
    data = (
        stored.get(_stored_name(listed.content_hash))
        if _SHA1.fullmatch(listed.content_hash)
        else None
    )
    if data is None:
        notes.add(
            "not_imported",
            place,
            messages.REPORT_H5P_MISSING.format(idnumber=idnumber, limit=limit),
        )
        return None
    if (
        len(data) != listed.size
        or hashlib.sha1(data).hexdigest() != listed.content_hash
    ):
        notes.add(
            "not_imported", place, messages.REPORT_H5P_HASH.format(idnumber=idnumber)
        )
        return None
    if not _is_h5p_package(data):
        notes.add(
            "not_imported",
            place,
            messages.REPORT_H5P_NOT_PACKAGE.format(idnumber=idnumber),
        )
        return None
    path = f"{H5P_FOLDER}/{idnumber}.h5p"
    entry = {
        "type": "h5p",
        "idnumber": idnumber,
        "title": activity.title or idnumber,
        "graded": False,
        "file": path,
    }
    return entry, None, (path, data)


def _is_h5p_package(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            return "h5p.json" in package.namelist()
    except zipfile.BadZipFile:
        return False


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

    def __init__(self, files: dict[str, str], binaries: dict[str, bytes]) -> None:
        self._files = files
        self._binaries = binaries

    def file_state(self, rel: str) -> FileState:
        return (
            FileState.OK
            if rel in self._files or rel in self._binaries
            else FileState.MISSING
        )

    def read_text(self, rel: str) -> str:
        if rel not in self._files:
            raise FileNotFoundError(rel)
        return self._files[rel]


def _validate(
    document: dict[str, Any],
    package: dict[str, str],
    binaries: dict[str, bytes],
    config: ValidationConfig,
    notes: _Notes,
) -> None:
    report = validate_package(_Memory(package, binaries), config=config)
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
