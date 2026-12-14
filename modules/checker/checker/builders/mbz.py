"""Build the B2 course model from a Moodle backup (FR-C-01; checker design §3.3, §9.2).

A `.mbz` is a gzip tar. Nothing is written to disk: only its XML files are read into memory,
within the size and count limits, and an unsafe member refuses the whole backup. A backup that
cannot be read builds no model; the caller then reports every rule as `not checked`.

Mapping (decision 0003): `assign` is `assignment` and `h5pactivity` is `h5p`, every other module
keeps its name (#6); a section has no idnumber (#14); an assignment graded None has no grade
item even though Moodle keeps a text item (#26); `total_points` is only what the caller
supplies (#17, #25); `source.timezone` is null (#11). Points are `Decimal`, never float.
"""

from __future__ import annotations

import json
import re
import tarfile
import xml.etree.ElementTree as ET
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath
from typing import Any

from contracts import extract_media_refs, read_marking_table_html, validate_course_model

from .. import messages

NULL = "$@NULL@$"
DEFAULT_MAX_UNPACKED_BYTES = 500 * 1024 * 1024  # CHECKER_MAX_UNPACKED_MB default
DEFAULT_MAX_ENTRIES = 20_000  # CHECKER_MAX_ARCHIVE_ENTRIES default
MAX_XML_BYTES = 20 * 1024 * 1024
# Moodle stores a grade maximum as decimal(10,5), so nothing this large comes from a real backup.
GRADE_LIMIT = Decimal("100000")
TYPE_NAMES = {"assign": "assignment", "h5pactivity": "h5p"}
TRACKING = {"0": "none", "1": "manual", "2": "automatic"}
VALUE_GRADE, SCALE_GRADE = "1", "2"  # Moodle grade types; 0 is none and 3 is text
ACTIVITY_CRITERION = "4"  # in completion.xml
COURSE_BADGE_CRITERION, ACTIVITY_BADGE_CRITERION = "4", "1"  # in badges.xml
_ACTIVITY = re.compile(r"activities/([a-z0-9_]+)_(\d+)/module\.xml")
_SECTION = re.compile(r"sections/section_\d+/section\.xml")


class BackupInvalid(Exception):
    """The backup cannot be read, so no model is built and every rule is `not checked`."""


@dataclass(frozen=True)
class BuiltBackup:
    model: dict[str, Any]
    # Activities graded with a scale. B2 has no grade type, so rules cannot tell them apart.
    scale_cmids: tuple[int, ...] = ()


def build_mbz_model(
    path: Path,
    total_points: Decimal | int | None = None,
    max_unpacked_bytes: int = DEFAULT_MAX_UNPACKED_BYTES,
    max_entries: int = DEFAULT_MAX_ENTRIES,
) -> BuiltBackup:
    """Raises BackupInvalid, and nothing else, for a backup that cannot be read."""
    files = _read_xml_files(Path(path), max_unpacked_bytes, max_entries)
    try:
        return _build(files, total_points)
    except (RecursionError, ValueError, ArithmeticError):
        # The readers below name the bad file where they can; this is for what they did not foresee.
        raise BackupInvalid(messages.BACKUP_BAD_MODEL) from None


def _build(
    files: Mapping[str, bytes], total_points: Decimal | int | None
) -> BuiltBackup:
    course = _parse(files, "course/course.xml")
    activities, scales = _activities(files)
    idnumbers = {cmid: data["idnumber"] for cmid, (_, data) in activities.items()}
    model = {
        "schema": "learnops.course-model/v1",
        "source": {"kind": "mbz", "mode": "full", "timezone": None},
        "course": {
            "shortname": _text(course, "shortname", "course/course.xml"),
            "fullname": _optional(course, "fullname") or "",
            "completion_enabled": _flag(course, "enablecompletion"),
            "total_points": total_points,
        },
        "sections": _sections(files, activities),
        "course_completion": _course_completion(files, idnumbers),
        "badges": _badges(files, idnumbers),
    }
    if not validate_course_model(model).ok:
        raise BackupInvalid(messages.BACKUP_BAD_MODEL)
    return BuiltBackup(model, tuple(sorted(scales)))


# -- the archive ---------------------------------------------------------------------------


def _read_xml_files(path: Path, max_bytes: int, max_entries: int) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    seen: set[str] = set()
    total = 0
    try:
        with tarfile.open(path, "r:gz") as archive:
            for member in archive:  # streamed, so a bomb is stopped at the limit
                name = member.name.removeprefix("./")
                parts = PurePosixPath(name).parts
                if (
                    not (member.isfile() or member.isdir())
                    or name.startswith("/")
                    or ".." in parts
                    or (member.isfile() and name in seen)
                ):
                    raise BackupInvalid(messages.BACKUP_UNSAFE)
                seen.add(name)
                total += member.size
                if len(seen) > max_entries:
                    raise BackupInvalid(
                        messages.BACKUP_ENTRIES.format(limit=max_entries)
                    )
                if total > max_bytes:
                    raise BackupInvalid(
                        messages.BACKUP_TOO_LARGE.format(limit=max_bytes)
                    )
                if member.isfile() and name.endswith(".xml"):
                    if member.size > MAX_XML_BYTES:
                        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name))
                    handle = archive.extractfile(member)
                    files[name] = handle.read() if handle is not None else b""
    # A damaged archive: tarfile and gzip raise far more than their own error types. Our own
    # BackupInvalid is none of these, so it passes through with its message.
    except (
        OSError,
        tarfile.TarError,
        EOFError,
        zlib.error,
        ValueError,
        ArithmeticError,
        LookupError,
        RecursionError,
    ):
        raise BackupInvalid(messages.BACKUP_UNREADABLE) from None
    if "moodle_backup.xml" not in files:
        raise BackupInvalid(messages.BACKUP_UNREADABLE)
    return files


class _NoDoctype(ET.TreeBuilder):
    """Refuses a document type. The parser reports it whatever the file's encoding, so searching
    the bytes for "<!DOCTYPE" is not enough: a UTF-16 file would pass."""

    def doctype(self, name: str, pubid: str | None, system: str | None) -> None:
        raise ValueError("document type")


def _parse(files: Mapping[str, bytes], name: str) -> ET.Element:
    data = files.get(name)
    # Moodle writes no document type; refusing one rules out entity expansion.
    if data is None:
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name))
    try:
        parser = ET.XMLParser(target=_NoDoctype())
        parser.feed(data)
        root: ET.Element = parser.close()
        return root
    except (ET.ParseError, ValueError, LookupError):
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name)) from None


def _optional(node: ET.Element, tag: str) -> str | None:
    value = node.findtext(tag)
    return None if value is None or value == NULL else value


def _text(node: ET.Element, tag: str, name: str) -> str:
    value = _optional(node, tag)
    if value is None:
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name))
    return value


def _number(value: str | None, name: str) -> int:
    try:
        return int(value or "")
    except ValueError:
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name)) from None


def _flag(node: ET.Element, tag: str) -> bool | None:
    value = _optional(node, tag)
    return None if value is None else value == "1"


def _availability(value: str | None, name: str) -> Any:
    if value is None or not value.strip():
        return None
    try:
        return json.loads(value, parse_float=Decimal)
    except (ValueError, RecursionError):  # nested thousands deep
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name)) from None


# -- activities ----------------------------------------------------------------------------

Activities = dict[int, tuple[str, dict[str, Any]]]  # cmid -> (section id, B2 activity)


def _activities(files: Mapping[str, bytes]) -> tuple[Activities, list[int]]:
    found: Activities = {}
    scales: list[int] = []
    for name in files:
        match = _ACTIVITY.fullmatch(name)
        if match is None:
            continue
        mod, cmid = match.group(1), _number(match.group(2), name)
        if cmid in found:  # the second would silently replace the first
            raise BackupInvalid(messages.BACKUP_REPEATED.format(name=name))
        folder = name.rsplit("/", 1)[0]
        module = _parse(files, name)
        settings_name = f"{folder}/{mod}.xml"
        settings = _parse(files, settings_name).find(mod)
        if settings is None:
            raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=settings_name))
        grade, scale = _grade(files, f"{folder}/grades.xml")
        if scale:
            scales.append(cmid)
        body = (_optional(settings, "intro") or "") + (
            _optional(settings, "content") or ""
        )
        kind = TYPE_NAMES.get(mod, mod)
        data: dict[str, Any] = {
            "type": kind,
            "idnumber": _optional(module, "idnumber") or None,
            "cmid": cmid,
            "title": _optional(settings, "name"),
            "visible": _flag(module, "visible"),
            "availability": _availability(_optional(module, "availability"), name),
            "completion": _completion(module, settings, name),
            "grade_item": grade,
            "media_refs": extract_media_refs(body, "html"),
        }
        if kind == "assignment":
            table = read_marking_table_html(_optional(settings, "intro") or "")
            data["marking_workflow"] = _flag(settings, "markingworkflow")
            data["marking_table"] = {
                "present": table.present,
                "points_total": table.points_total,
            }
        found[cmid] = (_text(module, "sectionid", name), data)
    return found, scales


def _grade(files: Mapping[str, bytes], name: str) -> tuple[dict[str, Any] | None, bool]:
    """The points of the activity's own grade items, and whether one of them is a scale."""
    if name not in files:
        return None, False
    total: Decimal | None = None
    scale = False
    for item in _parse(files, name).iter("grade_item"):
        kind = _optional(item, "gradetype")
        if kind not in (VALUE_GRADE, SCALE_GRADE):
            continue
        try:
            points = Decimal(_text(item, "grademax", name))
        except InvalidOperation:
            raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name)) from None
        # copy_abs and the comparison cannot overflow, whatever the exponent.
        if not points.is_finite() or points.copy_abs() >= GRADE_LIMIT:
            raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name))
        total = points if total is None else total + points
        scale = scale or kind == SCALE_GRADE
    return (None if total is None else {"max_grade": total}), scale


def _completion(module: ET.Element, settings: ET.Element, name: str) -> dict[str, Any]:
    tracking = TRACKING.get(_text(module, "completion", name))
    if tracking is None:
        raise BackupInvalid(messages.BACKUP_BAD_FILE.format(name=name))
    if tracking != "automatic":
        return {"tracking": tracking}
    return {
        "tracking": tracking,
        "view": _optional(module, "completionview") == "1",
        "submit": _optional(settings, "completionsubmit") == "1",
        "use_grade": _optional(module, "completiongradeitemnumber") is not None,
        "pass_grade": _optional(module, "completionpassgrade") == "1",
    }


# -- sections, completion, badges ----------------------------------------------------------


def _sections(
    files: Mapping[str, bytes], activities: Activities
) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    placed: set[int] = set()
    numbers: set[int] = set()
    for name in files:
        if not _SECTION.fullmatch(name):
            continue
        node = _parse(files, name)
        own = {
            c: data for c, (sid, data) in activities.items() if sid == node.get("id")
        }
        order = [
            _number(part, name)
            for part in (_optional(node, "sequence") or "").split(",")
            if part.strip()
        ]
        ordered = [c for c in order if c in own] + sorted(set(own) - set(order))
        placed.update(ordered)
        number = _number(_optional(node, "number"), name)
        if number in numbers:
            raise BackupInvalid(messages.BACKUP_REPEATED.format(name=name))
        numbers.add(number)
        sections.append(
            {
                "number": number,
                "idnumber": None,
                "title": _optional(node, "name") or None,
                "visible": _flag(node, "visible"),
                "availability": _availability(
                    _optional(node, "availabilityjson"), name
                ),
                "activities": [own[c] for c in ordered],
            }
        )
    if placed != set(activities):  # an activity whose section is missing would vanish
        raise BackupInvalid(messages.BACKUP_NO_SECTION)
    return sorted(sections, key=lambda section: section["number"])


def _criterion(
    kind: str, cmid: int | None, idnumbers: Mapping[int, Any]
) -> dict[str, Any]:
    return {
        "type": kind,
        "cmid": cmid,
        "idnumber": None if cmid is None else idnumbers.get(cmid),
    }


def _course_completion(
    files: Mapping[str, bytes], idnumbers: Mapping[int, Any]
) -> dict[str, Any] | None:
    name = "completion.xml"
    if name not in files:
        return None
    criteria = []
    for node in _parse(files, name).iter("course_completion_criteria"):
        kind = _text(node, "criteriatype", name)
        if kind == ACTIVITY_CRITERION:
            cmid = _number(_optional(node, "moduleinstance"), name)
            criteria.append(_criterion("activity", cmid, idnumbers))
        else:
            criteria.append(
                _criterion(f"completion-criteriatype-{kind}", None, idnumbers)
            )
    return {"criteria": criteria}


def _badges(
    files: Mapping[str, bytes], idnumbers: Mapping[int, Any]
) -> list[dict[str, Any]] | None:
    name = "badges.xml"
    if name not in files:
        return None
    badges = []
    for badge in _parse(files, name).iter("badge"):
        criteria = []
        for node in badge.iter("criterion"):
            kind = _text(node, "criteriatype", name)
            targets = [
                _number(match.group(1), name)
                for parameter in node.iter("parameter")
                if (
                    match := re.fullmatch(
                        r"module_(\d+)", parameter.findtext("name") or ""
                    )
                )
            ]
            if kind == ACTIVITY_BADGE_CRITERION and targets:
                criteria += [_criterion("activity", c, idnumbers) for c in targets]
            elif kind == COURSE_BADGE_CRITERION:
                criteria.append(_criterion("course", None, idnumbers))
            else:
                criteria.append(
                    _criterion(f"badge-criteriatype-{kind}", None, idnumbers)
                )
        badges.append({"name": _optional(badge, "name") or "", "criteria": criteria})
    return badges
