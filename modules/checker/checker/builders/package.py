"""Build the B2 course model from a Course Studio package (FR-C-01; checker design §3.3).

The package is validated against B1 first. A package that fails B1 builds no model (guide, issue
#112, 23 November 2026): the caller then reports every rule as `not checked`. Mapping, from
decision 0003: B1 names are B2 names; `cmid` is synthetic, numbered from 1 in document order
(#4); `visible` and `completion_enabled` are null, never false (#7); an unlock date is 00:00 in
the site time zone as a Unix timestamp (#8); `completion: submit` becomes automatic completion
with `submit` (#19); an assignment's `grade_item` is its points, any other activity has none;
`marking_workflow` stays null for a package (#16).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time
from typing import Any
from zoneinfo import ZoneInfo

import yaml
from contracts import (
    Issue,
    PackageSource,
    ValidationConfig,
    ValidationReport,
    extract_media_refs,
    is_known_timezone,
    read_marking_table,
    validate_course_model,
    validate_package,
)

from .. import messages

COURSE_YAML = "course.yaml"
DEFAULT_TOTAL_POINTS = 100  # B1: used when the package omits `total_points`
COMPLETE = 1  # Moodle's COMPLETION_COMPLETE: the activity must be complete


class PackageInvalid(Exception):
    """The package fails B1, so no model is built and every rule is `not checked`."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("; ".join(issue.message for issue in report.errors))
        self.report = report


@dataclass(frozen=True)
class BuiltModel:
    model: dict[str, Any]
    # `unlock.after` idnumbers that name no activity of the package (a sections-only package may
    # name one in the template course). No condition is invented for them: the model has no cmid.
    unresolved: tuple[str, ...] = ()


def build_package_model(
    source: PackageSource,
    timezone: str,
    config: ValidationConfig | None = None,
) -> BuiltModel:
    if not is_known_timezone(timezone):
        raise ValueError(messages.BUILD_TIMEZONE.format(value=timezone))
    report = validate_package(source, config=config)
    if not report.ok:
        raise PackageInvalid(report)
    doc = yaml.safe_load(source.read_text(COURSE_YAML))
    cmids = _cmids(doc)
    bodies = _bodies(doc, source)
    unresolved: list[str] = []
    sections = [
        _section(section, bodies, cmids, timezone, unresolved)
        for section in doc["sections"]
    ]
    course = doc["course"]
    model = {
        "schema": "learnops.course-model/v1",
        "source": {"kind": "package", "mode": course["mode"], "timezone": timezone},
        "course": {
            "shortname": course["shortname"],
            "fullname": course["fullname"],
            "completion_enabled": None,
            # B1 says integer, which YAML may still hand over as 100.0: a float would leave
            # the points rules `not checked`.
            "total_points": int(course.get("total_points", DEFAULT_TOTAL_POINTS)),
        },
        "sections": sections,
        "course_completion": None,
        "badges": None,
    }
    if not validate_course_model(
        model
    ).ok:  # a defect of this builder, never of the package
        raise ValueError(messages.BUILD_BAD_MODEL)
    return BuiltModel(model, tuple(unresolved))


def _cmids(doc: dict[str, Any]) -> dict[str, int]:
    activities = [a for s in doc["sections"] for a in s["activities"]]
    return {a["idnumber"]: number for number, a in enumerate(activities, start=1)}


def _bodies(doc: dict[str, Any], source: PackageSource) -> dict[str, str]:
    """The body text of each activity that has one, by idnumber. B1 only checks that the file
    exists, so one that is not UTF-8 text is refused here."""
    bodies: dict[str, str] = {}
    problems: list[Issue] = []
    for activity in (a for s in doc["sections"] for a in s["activities"]):
        if "body" not in activity:
            continue
        try:
            text = source.read_text(activity["body"])
        except UnicodeDecodeError:
            text = None
        # UTF-16 without a byte order mark decodes, but is full of null characters.
        if text is None or "\0" in text:
            problems.append(
                Issue(
                    code="body_not_utf8",
                    rule="B1.1",
                    message=messages.BUILD_BODY_NOT_UTF8.format(path=activity["body"]),
                    fix_hint=messages.BUILD_BODY_NOT_UTF8_FIX,
                    idnumber=activity["idnumber"],
                )
            )
        else:
            # A byte order mark would hide a marking table that starts on the first line.
            bodies[activity["idnumber"]] = text.removeprefix("\ufeff")
    if problems:
        raise PackageInvalid(ValidationReport(errors=tuple(problems)))
    return bodies


def _section(
    section: dict[str, Any],
    bodies: dict[str, str],
    cmids: dict[str, int],
    timezone: str,
    unresolved: list[str],
) -> dict[str, Any]:
    return {
        "number": int(section["number"]),
        "idnumber": section.get("idnumber"),
        "title": section["title"],
        "visible": None,
        "availability": _availability(
            section.get("unlock"), cmids, timezone, unresolved
        ),
        "activities": [_activity(a, bodies, cmids) for a in section["activities"]],
    }


def _availability(
    unlock: dict[str, Any] | None,
    cmids: dict[str, int],
    timezone: str,
    unresolved: list[str],
) -> dict[str, Any] | None:
    conditions: list[dict[str, Any]] = []
    after = (unlock or {}).get("after")
    if after is not None:
        if after in cmids:
            conditions.append({"type": "completion", "cm": cmids[after], "e": COMPLETE})
        else:
            unresolved.append(after)
    start = (unlock or {}).get("start_date")
    if start is not None:
        conditions.append({"type": "date", "d": ">=", "t": _midnight(start, timezone)})
    if not conditions:
        return None
    return {"op": "&", "c": conditions, "showc": [True] * len(conditions)}


def _midnight(day: str, timezone: str) -> int:
    start = datetime.combine(date.fromisoformat(day), time.min, ZoneInfo(timezone))
    return int(start.timestamp())


def _activity(
    data: dict[str, Any], bodies: dict[str, str], cmids: dict[str, int]
) -> dict[str, Any]:
    kind = data["type"]
    body = bodies.get(data["idnumber"])
    activity: dict[str, Any] = {
        "type": kind,
        "idnumber": data["idnumber"],
        "cmid": cmids[data["idnumber"]],
        "title": data["title"],
        "visible": None,
        "availability": None,
        "completion": _completion(data),
        "grade_item": {"max_grade": int(data["points"])}
        if kind == "assignment"
        else None,
        "media_refs": extract_media_refs(body, "markdown") if body is not None else [],
    }
    if kind == "assignment":
        table = read_marking_table(body or "")
        activity["marking_workflow"] = None
        activity["marking_table"] = {
            "present": table.present,
            "points_total": table.points_total,
        }
    return activity


def _completion(data: dict[str, Any]) -> dict[str, Any]:
    if data.get("completion") == "submit":
        return {"tracking": "automatic", "submit": True}
    return {"tracking": "none"}
