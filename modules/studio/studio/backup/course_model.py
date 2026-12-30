"""A course package read for building (FR-S-06; PRD B1, C1.5, C1.8).

`read_course` validates the package with the shared rules first, then turns it into plain
objects the writers can use: HTML for every body, numbers for every Moodle id, and a Unix time
for every start date. Anything the writer cannot build is refused here, by name, before a byte
is written (PRD C1.8: a refused build changes nothing).
"""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import yaml

from contracts import DirectorySource, ValidationConfig, validate_package
from contracts.source import FileState
from contracts.course_rules import check_points_total

from .. import messages
from ..page_html import render_page
from .xmlout import unwritable_character

# Moodle renumbers every id on restore, so these only have to be whole numbers that are unique
# and stable. Each kind of thing has its own range, to keep a dump easy to read.
COURSE_ID = 1
COURSE_CONTEXT_ID = 2
SECTION_ID_BASE = 10  # section 0 is 10, the next package section 11, and so on
CMID_BASE = 100
INSTANCE_BASE = 200
CONTEXT_BASE = 300
# The largest `.h5p` file one activity may carry. A practice item is a few kilobytes; the limit stops a
# wrong file (a video, say) from being packed into the backup. Not a setting: nothing needs to change it.
MAX_H5P_BYTES = 20 * 2**20


class BuildRefused(ValueError):
    """The package cannot be built. `reasons` say what to change, each naming its place."""

    def __init__(self, reasons: list[str]) -> None:
        self.reasons = tuple(reasons)
        super().__init__(messages.BUILD_NOT_BUILT.format(reasons=" ".join(reasons)))


@dataclass(frozen=True)
class Activity:
    kind: str  # "page", "assign" or "label": the name Moodle gives the module
    idnumber: str
    title: str
    html: str
    points: int | None
    submission: tuple[str, ...]
    complete_on_submit: bool
    cmid: int
    instance: int
    contextid: int
    # An `h5pactivity` carries its `.h5p` file: the bytes and the file's name (design 15.6).
    package: bytes | None = None
    package_name: str = ""


@dataclass(frozen=True)
class Section:
    id: int
    number: int
    title: str
    activities: tuple[Activity, ...]
    after_cmid: (
        int | None
    )  # the activity that must be complete before this section opens
    start_time: int | None  # Unix seconds


@dataclass(frozen=True)
class Course:
    shortname: str
    fullname: str
    total_points: int
    sections: tuple[Section, ...]
    # A `sections-only` course is written without section 0, to be merged into a template course;
    # `protected_section` is then the number of the section that template keeps for its own items.
    sections_only: bool = False
    protected_section: int | None = None


_KINDS = {
    "page": "page",
    "assignment": "assign",
    "label": "label",
    "h5p": "h5pactivity",
}


def read_course(
    root: Path,
    *,
    timezone: str,
    config: ValidationConfig | None = None,
    mode: str | None = None,
    protected_section: int | None = None,
    practice_enabled: bool = False,
) -> Course:
    """The course in the package folder `root`, or `BuildRefused` naming every problem found.

    `mode` is the mode the build was asked for; when it is given it must be the mode course.yaml
    names. `protected_section` matters only to `sections-only` (PRD B1.4). `practice_enabled` says
    whether an `h5p` entry may be built; while it is false such an entry is refused by name."""
    zone = _zone(timezone)
    source = DirectorySource(root)
    report = validate_package(source, config=config)
    if not report.ok:
        raise BuildRefused(
            [
                messages.BUILD_REASON.format(message=issue.message, hint=issue.fix_hint)
                for issue in report.errors
            ]
        )
    document = yaml.safe_load(source.read_text("course.yaml"))
    course = document["course"]
    if mode is not None and mode != course["mode"]:
        raise BuildRefused(
            [messages.BUILD_MODE_MISMATCH.format(asked=mode, package=course["mode"])]
        )
    sections_only = course["mode"] == "sections-only"

    # B1.2 rule 3. The shared validator does not run it (it lists it as not checked), but the
    # gradebook below writes the course maximum and each assignment's maximum, so they must agree.
    # It joins the other problems found below, so one refusal names them all.
    refused: list[str] = [
        messages.BUILD_REASON.format(message=i.message, hint=i.fix_hint)
        for i in check_points_total(document)
    ]
    _check_text(course["shortname"], "The course short name", refused)
    _check_text(course["fullname"], "The course full name", refused)
    if sections_only:
        # A merge must not write over the section the template keeps for its protected items
        # (B1.4). Nothing is guessed: a site that has not said which section it is gets no build.
        if protected_section is None:
            refused.append(messages.BUILD_PROTECTED_SECTION_NOT_SET)
        else:
            refused += [
                messages.BUILD_PROTECTED_SECTION_TAKEN.format(number=raw["number"])
                for raw in document["sections"]
                if raw["number"] == protected_section
            ]
    cmids: dict[str, int] = {}
    sections: list[Section] = []
    count = 0
    for index, raw in enumerate(document["sections"]):
        activities: list[Activity] = []
        number = raw["number"]
        _check_text(raw["title"], f"The title of section {number}", refused)
        for item in raw["activities"]:
            activity = _activity(item, source, root, count, refused, practice_enabled)
            if activity is None:
                continue
            activities.append(activity)
            cmids[activity.idnumber] = activity.cmid
            count += 1
        unlock = raw.get("unlock") or {}
        # In sections-only mode `after` may name a task of the template course (B1.2 rule 2). A
        # backup cannot carry that: Moodle matches an availability rule to an activity of the file,
        # so the section is written without the rule (`unlocks_outside_package` lists them, for the
        # build to tell the administrator to set them after the merge).
        after = _after(unlock.get("after"), cmids)
        sections.append(
            Section(
                id=SECTION_ID_BASE + 1 + index,
                number=number,
                title=raw["title"],
                activities=tuple(activities),
                after_cmid=after,
                start_time=_start(unlock.get("start_date"), number, zone, refused),
            )
        )
    if refused:
        raise BuildRefused(refused)
    return Course(
        shortname=course["shortname"],
        fullname=course["fullname"],
        total_points=course.get("total_points", 100),
        sections=tuple(sections),
        sections_only=sections_only,
        protected_section=protected_section if sections_only else None,
    )


def unlocks_outside_package(root: Path) -> list[str]:
    """One sentence for each section of a `sections-only` package that waits for an activity that is
    not in the package (B1.2 rule 2 allows a template activity). The build cannot write that rule, so
    the administrator sets it in Moodle after the merge; the checker's CK-04 then confirms it.

    Empty for a `full` package. It reads `course.yaml` only, so call it on a package that has been
    validated."""
    document = yaml.safe_load((root / "course.yaml").read_text(encoding="utf-8"))
    if document["course"]["mode"] != "sections-only":
        return []
    own = {a["idnumber"] for s in document["sections"] for a in s["activities"]}
    return [
        messages.BUILD_NOTE_UNLOCK_OUTSIDE_PACKAGE.format(
            number=section["number"], after=after
        )
        for section in document["sections"]
        if (after := (section.get("unlock") or {}).get("after")) is not None
        and after not in own
    ]


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ValueError, OSError, KeyError):
        # ZoneInfoNotFoundError is a KeyError; a bad key is a ValueError.
        raise BuildRefused(
            [messages.BUILD_UNKNOWN_TIMEZONE.format(name=name)]
        ) from None


def _check_text(text: str, place: str, refused: list[str]) -> None:
    code = unwritable_character(text)
    if code is not None:
        refused.append(messages.BUILD_BAD_CHARACTER.format(place=place, code=code))


def _activity(
    item: dict[str, Any],
    source: DirectorySource,
    root: Path,
    count: int,
    refused: list[str],
    practice_enabled: bool,
) -> Activity | None:
    idnumber, kind = item["idnumber"], item["type"]
    if kind == "h5p":
        return _h5p_activity(item, source, root, count, refused, practice_enabled)
    if kind == "url":
        refused.append(messages.BUILD_URL.format(idnumber=idnumber))
        return None
    points = item.get(
        "points"
    )  # B1 requires points on an assignment, so the validator has run
    body = source.read_text(item["body"]) if item.get("body") else ""
    rendered = render_page(
        body, assignment_points=points if kind == "assignment" else None
    )
    if rendered.problems:
        for problem in rendered.problems:
            refused.append(
                messages.BUILD_TABLE_PROBLEM.format(
                    idnumber=idnumber, message=problem.message, hint=problem.fix_hint
                )
            )
        return None
    _check_text(item["title"], f"The title of `{idnumber}`", refused)
    _check_text(rendered.html, f"The text of `{idnumber}`", refused)
    return Activity(
        kind=_KINDS[kind],
        idnumber=idnumber,
        title=item["title"],
        html=rendered.html,
        points=points,
        submission=tuple(item.get("submission", ())),
        complete_on_submit=item.get("completion") == "submit",
        cmid=CMID_BASE + count,
        instance=INSTANCE_BASE + count,
        contextid=CONTEXT_BASE + count,
    )


def _h5p_activity(
    item: dict[str, Any],
    source: DirectorySource,
    root: Path,
    count: int,
    refused: list[str],
    practice_enabled: bool,
) -> Activity | None:
    """An `h5p` entry (B1, B7): the practice item's `.h5p` file goes into the backup as it is.

    Practice is never graded (the validator has checked `graded: false`), so there is no points
    value and no completion rule. The file is read only after the shared validator has said it
    is a file inside the package folder."""
    idnumber, rel = item["idnumber"], item["file"]
    if not practice_enabled:
        refused.append(messages.BUILD_H5P.format(idnumber=idnumber))
        return None
    _check_text(item["title"], f"The title of `{idnumber}`", refused)
    data = _read_h5p(source, root, rel, idnumber, refused)
    if data is None:
        return None
    return Activity(
        kind=_KINDS["h5p"],
        idnumber=idnumber,
        title=item["title"],
        html="",
        points=None,
        submission=(),
        complete_on_submit=False,
        cmid=CMID_BASE + count,
        instance=INSTANCE_BASE + count,
        contextid=CONTEXT_BASE + count,
        package=data,
        package_name=rel.rsplit("/", 1)[-1],
    )


def _read_h5p(
    source: DirectorySource, root: Path, rel: str, idnumber: str, refused: list[str]
) -> bytes | None:
    """The bytes of the `.h5p` file, or None after saying why not. The size is checked before the
    file is read, and the zip is only listed, never unpacked."""
    if (
        source.file_state(rel) is not FileState.OK
    ):  # the validator checked; this keeps the read safe
        refused.append(
            messages.BUILD_H5P_NOT_A_PACKAGE.format(idnumber=idnumber, file=rel)
        )
        return None
    path = (root / rel).resolve()
    if path.stat().st_size > MAX_H5P_BYTES:
        refused.append(
            messages.BUILD_H5P_TOO_BIG.format(
                idnumber=idnumber, file=rel, limit=f"{MAX_H5P_BYTES / 2**20:g} MB"
            )
        )
        return None
    data = path.read_bytes()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = archive.namelist()
    except zipfile.BadZipFile:
        names = []
    if "h5p.json" not in names:
        refused.append(
            messages.BUILD_H5P_NOT_A_PACKAGE.format(idnumber=idnumber, file=rel)
        )
        return None
    return data


def _after(after: object, cmids: dict[str, int]) -> int | None:
    """The cmid of the task a section waits for. The validator has checked that it is the
    previous week's task, so a missing id means that task was itself refused above, and the
    build is refused anyway."""
    return None if after is None else cmids.get(str(after))


def _start(
    value: object, number: int, zone: ZoneInfo, refused: list[str]
) -> int | None:
    if value is None:
        return None
    try:
        day = datetime.strptime(str(value), "%Y-%m-%d").replace(tzinfo=zone)
    except ValueError:
        refused.append(messages.BUILD_BAD_DATE.format(number=number, value=value))
        return None
    return int(day.timestamp())
