"""The files of one activity: page, assignment and label (decision 0028; PRD C1.5).

The element names and their order come from a real Moodle 5.3 backup. Moodle reads
`module.xml` in that order, so it is kept as it is.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET

from .course_model import Activity, Section
from .xmlout import container, el, fields, to_bytes

MODULE_VERSION = (
    2026100500  # the module-version attribute of the 5.3 backup in decision 0028
)
GRADE_CATEGORY_ID = 1
GRADE_ITEM_BASE = 500
_PAGE_DISPLAY_OPTIONS = (
    'a:2:{s:10:"printintro";s:1:"0";s:17:"printlastmodified";s:1:"1";}'
)


def grade_item_id(activity: Activity) -> int:
    return GRADE_ITEM_BASE + activity.instance


def _roles() -> bytes:
    return to_bytes(
        el("roles", container("role_overrides"), container("role_assignments"))
    )


def _no_grades() -> bytes:
    return to_bytes(
        el(
            "activity_gradebook",
            container("grade_items"),
            container("grade_letters"),
            container("outcomes_modules"),
        )
    )


def _grade_history() -> bytes:
    return to_bytes(el("grade_history", container("grade_grades")))


def activity_files(activity: Activity, section: Section, now: int) -> dict[str, bytes]:
    """Every file of the activity, keyed by its path inside the backup."""
    base = f"activities/{activity.kind}_{activity.cmid}"
    is_assign = activity.kind == "assign"
    files = {
        f"{base}/module.xml": _module(activity, section, now),
        f"{base}/{activity.kind}.xml": _content(activity, now),
        f"{base}/roles.xml": _roles(),
        f"{base}/grade_history.xml": _grade_history(),
        f"{base}/inforef.xml": to_bytes(container("inforef")),
        f"{base}/grades.xml": _assign_grades(activity, now)
        if is_assign
        else _no_grades(),
    }
    if is_assign:
        files[f"{base}/grading.xml"] = _grading(activity)
    return files


def _module(activity: Activity, section: Section, now: int) -> bytes:
    automatic = activity.kind == "assign" and activity.complete_on_submit
    node = fields(
        "module",
        [
            ("modulename", activity.kind),
            ("sectionid", section.id),
            ("sectionnumber", section.number),
            ("idnumber", activity.idnumber),
            ("added", now),
            ("score", 0),
            ("indent", 0),
            ("visible", 1),
            ("visibleoncoursepage", 1),
            ("visibleold", 1),
            ("groupmode", 0),
            ("groupingid", 0),
            ("completion", 2 if automatic else 0),
            ("completiongradeitemnumber", None),
            ("completionpassgrade", 0),
            ("completionview", 0),
            ("completionexpected", 0),
            (
                "availability",
                None,
            ),  # the unlock rule is on the section, not on the activity
            ("showdescription", 0),
            ("downloadcontent", 1),
            ("lang", ""),
            ("enableaitools", None),
            ("enabledaiactions", None),
        ],
        id=activity.cmid,
        version=MODULE_VERSION,
    )
    node.append(container("tags"))
    return to_bytes(node)


def _content(activity: Activity, now: int) -> bytes:
    if activity.kind == "assign":
        return _assign(activity, now)
    if activity.kind == "page":
        inner = fields(
            "page",
            [
                ("name", activity.title),
                ("intro", ""),
                ("introformat", 1),
                ("content", activity.html),
                ("contentformat", 1),
                ("legacyfiles", 0),
                ("legacyfileslast", None),
                ("display", 5),
                ("displayoptions", _PAGE_DISPLAY_OPTIONS),
                ("revision", 1),
                ("timemodified", now),
            ],
            id=activity.instance,
        )
    else:
        inner = fields(
            "label",
            [
                ("name", activity.title),
                ("intro", activity.html),
                ("introformat", 1),
                ("timemodified", now),
            ],
            id=activity.instance,
        )
    return to_bytes(_wrap(activity, inner))


def _wrap(activity: Activity, inner: ET.Element) -> ET.Element:
    return el(
        "activity",
        inner,
        id=activity.instance,
        moduleid=activity.cmid,
        modulename=activity.kind,
        contextid=activity.contextid,
    )


def _assign(activity: Activity, now: int) -> bytes:
    assert (
        activity.points is not None
    )  # read_course refuses an assignment without points
    on_submit = 1 if activity.complete_on_submit else 0
    inner = fields(
        "assign",
        [
            ("name", activity.title),
            ("intro", activity.html),
            ("introformat", 1),
            ("alwaysshowdescription", 1),
            ("submissiondrafts", 0),
            ("sendnotifications", 0),
            ("sendlatenotifications", 0),
            ("sendstudentnotifications", 1),
            ("duedate", 0),
            ("cutoffdate", 0),
            ("gradingduedate", 0),
            ("allowsubmissionsfromdate", 0),
            ("grade", activity.points),
            ("timemodified", now),
            ("completionsubmit", on_submit),
            ("requiresubmissionstatement", 0),
            ("teamsubmission", 0),
            ("requireallteammemberssubmit", 0),
            ("teamsubmissiongroupingid", 0),
            ("blindmarking", 0),
            ("hidegrader", 0),
            ("revealidentities", 0),
            ("attemptreopenmethod", "untilpass"),
            ("maxattempts", 1),
            # Marks stay hidden until a mentor releases them (B4).
            ("markingworkflow", 1),
            ("markingallocation", 0),
            ("markercount", 2),
            ("optionalmarkercount", 0),
            ("multimarkmethod", "manual"),
            ("markinganonymous", 0),
            ("preventsubmissionnotingroup", 0),
            ("activity", ""),
            ("activityformat", 1),
            ("timelimit", 0),
            ("submissionattachments", 0),
            ("gradepenalty", 0),
        ],
        id=activity.instance,
    )
    for name in ("userflags", "allocatedmarkers", "submissions", "grades", "marks"):
        inner.append(container(name))
    inner.append(_plugin_configs(activity))
    inner.append(container("overrides"))
    return to_bytes(_wrap(activity, inner))


def _plugin_configs(activity: Activity) -> ET.Element:
    rows = [
        (
            "onlinetext",
            "assignsubmission",
            "enabled",
            int("onlinetext" in activity.submission),
        ),
        ("file", "assignsubmission", "enabled", int("file" in activity.submission)),
        ("file", "assignsubmission", "maxfilesubmissions", 20),
        ("file", "assignsubmission", "maxsubmissionsizebytes", 0),
        ("file", "assignsubmission", "filetypeslist", ""),
        ("comments", "assignsubmission", "enabled", 1),
        ("comments", "assignfeedback", "enabled", 1),
        ("comments", "assignfeedback", "commentinline", 0),
        ("editpdf", "assignfeedback", "enabled", 0),
        ("offline", "assignfeedback", "enabled", 0),
        ("file", "assignfeedback", "enabled", 0),
    ]
    base = 1000 + activity.instance * 100
    return container(
        "plugin_configs",
        *(
            fields(
                "plugin_config",
                [
                    ("plugin", plugin),
                    ("subtype", subtype),
                    ("name", name),
                    ("value", value),
                ],
                id=base + number,
            )
            for number, (plugin, subtype, name, value) in enumerate(rows)
        ),
    )


def _assign_grades(activity: Activity, now: int) -> bytes:
    assert activity.points is not None
    item = fields(
        "grade_item",
        [
            ("categoryid", GRADE_CATEGORY_ID),
            ("itemname", activity.title),
            ("itemtype", "mod"),
            ("itemmodule", "assign"),
            ("iteminstance", activity.instance),
            ("itemnumber", 0),
            ("iteminfo", None),
            ("idnumber", activity.idnumber),
            ("calculation", None),
            ("gradetype", 1),
            ("grademax", f"{activity.points:.5f}"),
            ("grademin", "0.00000"),
            ("scaleid", None),
            ("outcomeid", None),
            ("gradepass", "0.00000"),
            ("multfactor", "1.00000"),
            ("plusfactor", "0.00000"),
            ("aggregationcoef", "0.00000"),
            ("aggregationcoef2", "1.00000"),
            ("weightoverride", 0),
            ("sortorder", 2),
            ("display", 0),
            ("decimals", None),
            ("hidden", 0),
            ("locked", 0),
            ("locktime", 0),
            ("needsupdate", 0),
            ("timecreated", now),
            ("timemodified", now),
        ],
        id=grade_item_id(activity),
    )
    item.append(container("grade_grades"))
    return to_bytes(
        el(
            "activity_gradebook",
            container("grade_items", item),
            container("grade_letters"),
            container("outcomes_modules"),
        )
    )


def _grading(activity: Activity) -> bytes:
    area = fields(
        "area",
        [("areaname", "submissions"), ("activemethod", None)],
        id=activity.instance,
    )
    area.append(container("definitions"))
    return to_bytes(container("areas", area))
