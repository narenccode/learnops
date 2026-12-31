"""The files of one activity: page, assignment and label (decision 0028; PRD C1.5).

The element names and their order come from a real Moodle 5.3 backup. Moodle reads
`module.xml` in that order, so it is kept as it is.
"""

from __future__ import annotations

import hashlib
import xml.etree.ElementTree as ET

from .course_model import Activity, Section
from .xmlout import container, el, fields, to_bytes

MODULE_VERSION = (
    2026100500  # the module-version attribute of the 5.3 backup in decision 0028
)
GRADE_CATEGORY_ID = 1
FILE_ID_BASE = (
    7000  # file ids of `h5pactivity` packages; Moodle renumbers them on restore
)
H5P_MIMETYPE = "application/zip.h5p"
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
    if activity.package is not None:
        files[f"{base}/inforef.xml"] = _package_inforef(activity)
        files[stored_path(activity)] = activity.package
    return files


def file_ids(activity: Activity) -> tuple[int, int]:
    """The ids of an `h5pactivity`'s two files: the package and the folder entry that holds it."""
    first = FILE_ID_BASE + 2 * activity.instance
    return first, first + 1


def content_hash(activity: Activity) -> str:
    assert activity.package is not None
    return hashlib.sha1(
        activity.package
    ).hexdigest()  # Moodle's own name for a stored file


def stored_path(activity: Activity) -> str:
    """Where the package is kept inside the backup: `files/<first two characters>/<hash>`."""
    digest = content_hash(activity)
    return f"files/{digest[:2]}/{digest}"


def _package_inforef(activity: Activity) -> bytes:
    return to_bytes(
        el(
            "inforef",
            container(
                "fileref", *(el("file", el("id", text=i)) for i in file_ids(activity))
            ),
        )
    )


def package_entries(activity: Activity, now: int) -> list[ET.Element]:
    """The two `files.xml` entries of an `h5pactivity`: its `.h5p` file and the folder it sits in.

    A real backup lists the folder (a file named `.`, empty) before it lists the file, so both are
    written. No user is named: `userid` and `author` are Moodle's NULL marker."""
    assert activity.package is not None
    package_id, folder_id = file_ids(activity)

    def entry(
        file_id: int,
        digest: str,
        name: str,
        size: int,
        mimetype: object,
        source: object,
    ) -> ET.Element:
        return fields(
            "file",
            [
                ("contenthash", digest),
                ("contextid", activity.contextid),
                ("component", "mod_h5pactivity"),
                ("filearea", "package"),
                ("itemid", 0),
                ("filepath", "/"),
                ("filename", name),
                ("userid", None),
                ("filesize", size),
                ("mimetype", mimetype),
                ("status", 0),
                ("timecreated", now),
                ("timemodified", now),
                ("source", source),
                ("author", None),
                ("license", None),
                ("sortorder", 0),
                ("repositorytype", None),
                ("repositoryid", None),
                ("reference", None),
            ],
            id=file_id,
        )

    return [
        entry(folder_id, hashlib.sha1(b"").hexdigest(), ".", 0, None, None),
        entry(
            package_id,
            content_hash(activity),
            activity.package_name,
            len(activity.package),
            H5P_MIMETYPE,
            activity.package_name,
        ),
    ]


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
    if activity.kind == "h5pactivity":
        return _h5pactivity(activity, now)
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


def _h5pactivity(activity: Activity, now: int) -> bytes:
    """The activity itself: no grade (practice is never graded, B7), attempts kept for the mentor."""
    inner = fields(
        "h5pactivity",
        [
            ("name", activity.title),
            ("timecreated", now),
            ("timemodified", now),
            ("intro", ""),
            ("introformat", 1),
            ("grade", 0),
            ("displayoptions", 15),
            ("enabletracking", 1),
            ("grademethod", 1),
            ("reviewmode", 1),
        ],
        id=activity.instance,
    )
    inner.append(container("attempts"))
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
