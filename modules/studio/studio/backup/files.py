"""The course-level files of the backup: the index, the course, its sections and the gradebook.

Shapes and element order are from the Moodle 5.3 backup read in decision 0028. Everything that
holds user data (users, enrolments, grades, logs, badges) is written empty: a build contains the
course structure only.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from datetime import UTC, datetime

from .activities import GRADE_CATEGORY_ID, activity_files, package_entries
from .course_model import COURSE_CONTEXT_ID, COURSE_ID, SECTION_ID_BASE, Course, Section
from .xmlout import container, el, empty, fields, to_bytes

BACKUP_VERSION = "2026100500"  # the 5.3 backup version recorded in decision 0028
BACKUP_RELEASE = "5.3"
# The address of the site that made the backup. A build has no site, and the lab's address must
# not be written here (root CLAUDE.md rule 3 and the data map), so this is a placeholder.
ORIGINAL_WWWROOT = "http://localhost"
_COURSE_GRADE_ITEM_ID = 1

# Root settings of the 5.3 backup. `userinfo` is always 0: no user data is written.
_ROOT_SETTINGS = [
    ("users", 0),
    ("anonymize", 0),
    ("role_assignments", 0),
    ("activities", 1),
    ("blocks", 0),
    ("files", 1),
    ("filters", 0),
    ("comments", 0),
    ("badges", 0),
    ("calendarevents", 0),
    ("userscompletion", 0),
    ("logs", 0),
    ("grade_histories", 0),
    ("groups", 0),
    ("competencies", 0),
    ("customfield", 1),
    ("contentbankcontent", 1),
    ("xapistate", 0),
    ("legacyfiles", 0),
]
# The three enrolment methods of a new Moodle course, as the 5.3 backup lists them.
_ENROLS: list[tuple[str, int, str, int, dict[str, object]]] = [
    (
        "manual",
        0,
        "86400",
        5,
        {"password": None, "customint1": 1},
    ),
    ("guest", 1, "0", 0, {"password": ""}),
    (
        "self",
        1,
        "86400",
        5,
        {
            "password": None,
            "customint1": 0,
            "customint2": 0,
            "customint3": 0,
            "customint4": 1,
            "customint5": 0,
            "customint6": 1,
        },
    ),
]


def course_files(course: Course, now: int) -> dict[str, bytes]:
    """Every file of the backup except the `.ARCHIVE_INDEX`, keyed by path."""
    files: dict[str, bytes] = {
        "moodle_backup.xml": _moodle_backup(course, now),
        "completion.xml": to_bytes(container("course_completion")),
        "files.xml": _files_xml(course, now),
        "grade_history.xml": to_bytes(el("grade_history", container("grade_grades"))),
        "gradebook.xml": _gradebook(course, now),
        "groups.xml": to_bytes(
            el(
                "groups",
                container("groupcustomfields"),
                el("groupings", container("groupingcustomfields")),
            )
        ),
        "outcomes.xml": to_bytes(container("outcomes_definition")),
        "questions.xml": to_bytes(container("question_categories")),
        "roles.xml": _roles_definition(),
        "scales.xml": to_bytes(container("scales_definition")),
        "course/course.xml": _course(course, now),
        "course/enrolments.xml": _enrolments(now),
        "course/roles.xml": _no_overrides(),
        "course/inforef.xml": to_bytes(
            el("inforef", container("roleref", el("role", el("id", text=5))))
        ),
        "course/completiondefaults.xml": to_bytes(
            container("course_completion_defaults")
        ),
        "course/contentbank.xml": to_bytes(container("contents")),
    }
    for section in _written_sections(course):
        folder = f"sections/section_{section.id}"
        files[f"{folder}/section.xml"] = _section(section, now)
        files[f"{folder}/inforef.xml"] = to_bytes(container("inforef"))
    for section in course.sections:
        for activity in section.activities:
            files.update(activity_files(activity, section, now))
    return files


def _files_xml(course: Course, now: int) -> bytes:
    """Every stored file of the course: today only the `.h5p` packages of `h5pactivity` items."""
    entries = [
        entry
        for section in course.sections
        for activity in section.activities
        if activity.package is not None
        for entry in package_entries(activity, now)
    ]
    return to_bytes(container("files", *entries))


def _written_sections(course: Course) -> list[Section]:
    """Section 0 and the package's sections; only the package's for `sections-only`, which is merged
    into a course that has its own section 0 (PRD B1.4)."""
    if course.sections_only:
        return list(course.sections)
    return [_section_zero(), *course.sections]


def _section_zero() -> Section:
    return Section(
        id=SECTION_ID_BASE,
        number=0,
        title="",
        activities=(),
        after_cmid=None,
        start_time=None,
    )


def _no_overrides() -> bytes:
    return to_bytes(
        el("roles", container("role_overrides"), container("role_assignments"))
    )


def _roles_definition() -> bytes:
    return to_bytes(
        el(
            "roles_definition",
            fields(
                "role",
                [
                    ("name", ""),
                    ("shortname", "student"),
                    ("nameincourse", None),
                    ("description", ""),
                    ("sortorder", 5),
                    ("archetype", "student"),
                ],
                id=5,
            ),
        )
    )


def _course(course: Course, now: int) -> bytes:
    node = fields(
        "course",
        [
            ("shortname", course.shortname),
            ("fullname", course.fullname),
            ("idnumber", ""),
            ("summary", ""),
            ("summaryformat", 1),
            ("format", "topics"),
            ("showgrades", 1),
            ("newsitems", 5),
            ("startdate", 0),
            ("enddate", 0),
            ("marker", 0),
            ("maxbytes", 0),
            ("legacyfiles", 0),
            ("showreports", 0),
            ("visible", 1),
            ("groupmode", 0),
            ("groupmodeforce", 0),
            ("defaultgroupingid", 0),
            ("lang", ""),
            ("theme", ""),
            ("timecreated", now),
            ("timemodified", now),
            ("requested", 0),
            ("showactivitydates", 1),
            ("showcompletionconditions", 1),
            ("pdfexportfont", None),
            # An unlock rule needs completion tracking (B1.2 rule 5).
            ("enablecompletion", 1),
            ("completionnotify", 0),
            ("enableaitools", None),
        ],
        id=COURSE_ID,
        contextid=COURSE_CONTEXT_ID,
    )
    node.append(
        el(
            "category",
            el("name", text="Miscellaneous"),
            el("description", text=None),
            id=1,
        )
    )
    node.append(container("tags"))
    node.append(container("customfields"))
    node.append(
        container(
            "courseformatoptions",
            *(
                _format_option(name, value)
                for name, value in (("hiddensections", 1), ("coursedisplay", 0))
            ),
        )
    )
    return to_bytes(node)


def _format_option(name: str, value: int) -> ET.Element:
    return fields(
        "courseformatoption",
        [("format", "topics"), ("sectionid", 0), ("name", name), ("value", value)],
    )


def _enrolments(now: int) -> bytes:
    enrols = []
    for number, (method, status, threshold, role, extra) in enumerate(_ENROLS):
        pairs: list[tuple[str, object]] = [
            ("enrol", method),
            ("status", status),
            ("name", None),
            ("enrolperiod", 0),
            ("enrolstartdate", 0),
            ("enrolenddate", 0),
            ("expirynotify", 0),
            ("expirythreshold", threshold),
            ("notifyall", 0),
            ("password", extra.get("password")),
            ("cost", None),
            ("currency", None),
            ("roleid", role),
        ]
        pairs += [(f"customint{i}", extra.get(f"customint{i}")) for i in range(1, 9)]
        pairs += [(f"customchar{i}", None) for i in range(1, 4)]
        pairs += [(f"customdec{i}", None) for i in range(1, 3)]
        pairs += [(f"customtext{i}", None) for i in range(1, 5)]
        pairs += [("timecreated", now), ("timemodified", now)]
        node = fields("enrol", pairs, id=97 + number)
        node.append(container("user_enrolments"))
        enrols.append(node)
    return to_bytes(el("enrolments", container("enrols", *enrols)))


def _section(section: Section, now: int) -> bytes:
    return to_bytes(
        fields(
            "section",
            [
                ("number", section.number),
                ("name", section.title or None),
                ("summary", ""),
                ("summaryformat", 1),
                ("sequence", ",".join(str(a.cmid) for a in section.activities)),
                ("visible", 1),
                ("availabilityjson", _availability(section)),
                ("component", None),
                ("itemid", None),
                ("timemodified", now),
            ],
            id=section.id,
        )
    )


def _availability(section: Section) -> str | None:
    """Moodle's availability JSON for a section: complete the earlier task, and/or a start date.

    Whether Moodle needs a `nodeUID` in each condition is not known from the backup in decision
    0028; the harness restore will show it (design row 16).
    """
    conditions: list[dict[str, object]] = []
    if section.after_cmid is not None:
        conditions.append({"type": "completion", "cm": section.after_cmid, "e": 1})
    if section.start_time is not None:
        conditions.append({"type": "date", "d": ">=", "t": section.start_time})
    if not conditions:
        return None
    return json.dumps(
        {"op": "&", "c": conditions, "showc": [True] * len(conditions)},
        separators=(",", ":"),
    )


def _gradebook(course: Course, now: int) -> bytes:
    def item(pairs: list[tuple[str, object]]) -> ET.Element:
        node = fields("grade_item", pairs, id=_COURSE_GRADE_ITEM_ID)
        node.append(container("grade_grades"))
        return node

    category = fields(
        "grade_category",
        [
            ("parent", None),
            ("depth", 1),
            ("path", f"/{GRADE_CATEGORY_ID}/"),
            ("fullname", "?"),
            ("aggregation", 13),
            ("keephigh", 0),
            ("droplow", 0),
            ("aggregateonlygraded", 1),
            ("aggregateoutcomes", 0),
            ("timecreated", now),
            ("timemodified", now),
            ("hidden", 0),
        ],
        id=GRADE_CATEGORY_ID,
    )
    course_item = item(
        [
            ("categoryid", None),
            ("itemname", None),
            ("itemtype", "course"),
            ("itemmodule", None),
            ("iteminstance", GRADE_CATEGORY_ID),
            ("itemnumber", None),
            ("iteminfo", None),
            ("idnumber", None),
            ("calculation", None),
            ("gradetype", 1),
            ("grademax", f"{course.total_points:.5f}"),
            ("grademin", "0.00000"),
            ("scaleid", None),
            ("outcomeid", None),
            ("gradepass", "0.00000"),
            ("multfactor", "1.00000"),
            ("plusfactor", "0.00000"),
            ("aggregationcoef", "0.00000"),
            ("aggregationcoef2", "0.00000"),
            ("weightoverride", 0),
            ("sortorder", 1),
            ("display", 0),
            ("decimals", None),
            ("hidden", 0),
            ("locked", 0),
            ("locktime", 0),
            ("needsupdate", 0),
            ("timecreated", now),
            ("timemodified", now),
        ]
    )
    setting = fields("grade_setting", [("name", "minmaxtouse"), ("value", 1)], id="")
    return to_bytes(
        el(
            "gradebook",
            container("attributes"),
            container("grade_categories", category),
            container("grade_items", course_item),
            container("grade_letters"),
            container("grade_settings", setting),
        )
    )


def _file_name(course: Course, now: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", course.shortname.lower()).strip("-") or "course"
    stamp = datetime.fromtimestamp(now, UTC).strftime("%Y%m%d-%H%M")
    return f"backup-moodle2-course-{COURSE_ID}-{slug}-{stamp}-nu.mbz"


def _moodle_backup(course: Course, now: int) -> bytes:
    name = _file_name(course, now)
    sections = _written_sections(course)
    activities = [(s, a) for s in course.sections for a in s.activities]
    backup_id = hashlib.md5(f"{course.shortname}:{now}".encode()).hexdigest()  # noqa: S324
    site_hash = hashlib.md5(b"learnops-studio").hexdigest()  # noqa: S324 - a label, not security

    information = fields(
        "information",
        [
            ("name", name),
            ("moodle_version", f"{BACKUP_VERSION}.00"),
            ("moodle_release", BACKUP_RELEASE),
            ("backup_version", BACKUP_VERSION),
            ("backup_release", BACKUP_RELEASE),
            ("backup_date", now),
            ("mnet_remoteusers", 0),
            ("include_files", 1),
            ("include_file_references_to_external_content", 0),
            ("original_wwwroot", ORIGINAL_WWWROOT),
            ("original_site_identifier_hash", site_hash),
            ("original_course_id", COURSE_ID),
            ("original_course_format", "topics"),
            ("original_course_fullname", course.fullname),
            ("original_course_shortname", course.shortname),
            ("original_course_startdate", 0),
            ("original_course_enddate", 0),
            ("original_course_contextid", COURSE_CONTEXT_ID),
            ("original_system_contextid", 1),
        ],
    )
    information.append(
        container(
            "details",
            el(
                "detail",
                el("type", text="course"),
                el("format", text="moodle2"),
                el("interactive", text=1),
                el("mode", text=70),
                el("execution", text=2),
                el("executiontime", text=0),
                backup_id=backup_id,
            ),
        )
    )
    information.append(
        el(
            "contents",
            container(
                "activities",
                *(
                    el(
                        "activity",
                        el("moduleid", text=a.cmid),
                        el("sectionid", text=s.id),
                        el("modulename", text=a.kind),
                        el("title", text=a.title),
                        el("directory", text=f"activities/{a.kind}_{a.cmid}"),
                        empty("insubsection"),
                    )
                    for s, a in activities
                ),
            ),
            container(
                "sections",
                *(
                    el(
                        "section",
                        el("sectionid", text=s.id),
                        el("title", text=s.title or s.number),
                        el("directory", text=f"sections/section_{s.id}"),
                        empty("parentcmid"),
                        empty("modname"),
                    )
                    for s in sections
                ),
            ),
            el(
                "course",
                el("courseid", text=COURSE_ID),
                el("title", text=course.shortname),
                el("directory", text="course"),
            ),
        )
    )
    settings = [_setting("root", None, "filename", name)]
    settings += [_setting("root", None, key, value) for key, value in _ROOT_SETTINGS]
    for s in sections:
        key = f"section_{s.id}"
        settings += [
            _setting("section", ("section", key), f"{key}_included", 1),
            _setting("section", ("section", key), f"{key}_userinfo", 0),
        ]
    for _, a in activities:
        key = f"{a.kind}_{a.cmid}"
        settings += [
            _setting("activity", ("activity", key), f"{key}_included", 1),
            _setting("activity", ("activity", key), f"{key}_userinfo", 0),
        ]
    information.append(container("settings", *settings))
    return to_bytes(el("moodle_backup", information))


def _setting(
    level: str, owner: tuple[str, str] | None, name: str, value: object
) -> ET.Element:
    children = [el("level", text=level)]
    if owner is not None:
        children.append(el(owner[0], text=owner[1]))
    children += [el("name", text=name), el("value", text=value)]
    return el("setting", *children)
