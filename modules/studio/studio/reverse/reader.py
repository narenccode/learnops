"""The course in a Moodle backup, read from its XML files (FR-S-08; PRD C1.7; decision 0028).

Only the files that describe the course are read: the backup's table of contents, the course, each
section, and each activity's `module.xml` with the content file of the kinds Studio makes (page,
assignment, label and, for a practice item, `h5pactivity`). For an `h5pactivity` the files listing
(`files.xml`) is read for the one entry that is its package: name, hash and size, nothing else. Learner
data (`users.xml`, enrolments, grades of people) is never opened.
Moodle writes the text `$@NULL@$` for an empty value; it is read as "none".
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Mapping
from dataclasses import dataclass

from .. import messages
from .archive import ReverseRefused

NULL = "$@NULL@$"
KINDS = (
    "page",
    "assign",
    "label",
    "h5pactivity",
)  # the modules Studio makes and reads back


@dataclass(frozen=True)
class BackupSection:
    number: int
    title: str
    visible: bool
    availability: str | None  # Moodle's availability JSON, as written
    sequence: tuple[str, ...]  # the cmids of its activities, in order


@dataclass(frozen=True)
class StoredFile:
    """The `.h5p` package of a practice item, as the backup lists it. The bytes are read in a second
    pass (`archive.read_stored_files`) and only when the file passes the checks of the importer."""

    name: str
    content_hash: str  # the sha1 Moodle names a stored file by
    size: int  # as listed, which the importer checks before it reads anything


@dataclass(frozen=True)
class BackupActivity:
    cmid: str
    kind: str  # Moodle's module name: page, assign, label, quiz, ...
    title: str
    idnumber: str | None
    visible: bool
    availability: str | None  # an access rule on the activity itself
    html: str | None  # page content, label text or assignment description
    grade: str | None  # an assignment's maximum grade, as written
    completes_on_submit: bool
    submission: tuple[str, ...]  # "onlinetext" and "file", the ones switched on
    h5p_file: StoredFile | None = (
        None  # an h5pactivity's package, when the listing names one
    )


@dataclass(frozen=True)
class BackupCourse:
    shortname: str
    fullname: str
    total_points: str | None  # the course's maximum grade in the gradebook, as written
    sections: tuple[BackupSection, ...]
    activities: dict[str, BackupActivity]  # by cmid


class _Files:
    def __init__(self, files: Mapping[str, bytes], name: str) -> None:
        self._files = files
        self._name = name
        self._listing: ET.Element | None = None

    def xml(self, entry: str) -> ET.Element:
        if entry not in self._files:
            raise ReverseRefused(
                messages.REVERSE_MISSING_FILE.format(name=self._name, entry=entry)
            )
        try:
            return ET.fromstring(self._files[entry])
        except (ET.ParseError, RecursionError, ValueError) as error:
            reason = (
                "nested too deeply" if isinstance(error, RecursionError) else str(error)
            )
            raise ReverseRefused(
                messages.REVERSE_BAD_XML.format(
                    name=self._name, entry=entry, reason=reason
                )
            ) from None

    def has(self, entry: str) -> bool:
        return entry in self._files

    def listing(self) -> ET.Element | None:
        """`files.xml`, read once, or None when the backup has none."""
        if self._listing is None and self.has("files.xml"):
            self._listing = self.xml("files.xml")
        return self._listing

    def need(self, root: ET.Element, path: str, entry: str) -> str:
        """A value that must be there and not blank, or the backup is refused naming it."""
        value = text(root, path)
        if value is None or not value.strip():
            raise ReverseRefused(
                messages.REVERSE_MISSING_FIELD.format(
                    name=self._name, entry=entry, field=path.rsplit("/", 1)[-1]
                )
            )
        return value


def text(root: ET.Element, path: str) -> str | None:
    """The text at `path`, or None when it is not there or Moodle wrote its empty marker."""
    found = root.findtext(path)
    return None if found is None or found == NULL else found


def parse_backup(files: Mapping[str, bytes], name: str) -> BackupCourse:
    """The course described by the backup's files. Raises `ReverseRefused` naming the file it cannot use."""
    reader = _Files(files, name)
    index = reader.xml("moodle_backup.xml")
    course_xml = reader.xml("course/course.xml")
    shortname = reader.need(course_xml, "shortname", "course/course.xml")
    fullname = reader.need(course_xml, "fullname", "course/course.xml")

    sections = tuple(
        _section(reader, entry, name)
        for entry in index.findall("information/contents/sections/section")
    )
    activities = {
        cmid: activity
        for entry in index.findall("information/contents/activities/activity")
        for cmid, activity in [_activity(reader, entry)]
    }
    return BackupCourse(
        shortname=shortname,
        fullname=fullname,
        total_points=_course_total(reader),
        sections=sections,
        activities=activities,
    )


def _section(reader: _Files, entry: ET.Element, name: str) -> BackupSection:
    directory = reader.need(entry, "directory", "moodle_backup.xml")
    path = f"{directory}/section.xml"
    root = reader.xml(path)
    number = reader.need(root, "number", path)
    try:
        parsed = int(number)
    except ValueError:
        raise ReverseRefused(
            messages.REVERSE_MISSING_FIELD.format(name=name, entry=path, field="number")
        ) from None
    sequence = (text(root, "sequence") or "").split(",")
    return BackupSection(
        number=parsed,
        title=(text(root, "name") or "").strip(),
        visible=text(root, "visible") != "0",
        availability=text(root, "availabilityjson"),
        sequence=tuple(part.strip() for part in sequence if part.strip()),
    )


def _activity(reader: _Files, entry: ET.Element) -> tuple[str, BackupActivity]:
    cmid = reader.need(entry, "moduleid", "moodle_backup.xml")
    kind = reader.need(entry, "modulename", "moodle_backup.xml")
    directory = reader.need(entry, "directory", "moodle_backup.xml")
    module = reader.xml(f"{directory}/module.xml")
    title = text(entry, "title") or ""
    html: str | None = None
    grade: str | None = None
    on_submit = False
    submission: tuple[str, ...] = ()
    package: StoredFile | None = None
    if kind in KINDS:
        path = f"{directory}/{kind}.xml"
        content = reader.xml(path)
        title = text(content, f"{kind}/name") or title
        if kind == "h5pactivity":
            package = _package_file(reader, directory)
        elif kind == "page":
            html = text(content, "page/content") or ""
        elif kind == "label":
            html = text(content, "label/intro") or ""
        else:
            html = text(content, "assign/intro") or ""
            grade = text(content, "assign/grade")
            on_submit = text(content, "assign/completionsubmit") == "1"
            submission = _submission(content)
    return cmid, BackupActivity(
        cmid=cmid,
        kind=kind,
        title=title.strip(),
        idnumber=_idnumber(text(module, "idnumber")),
        visible=text(module, "visible") != "0",
        availability=text(module, "availability"),
        html=html,
        grade=grade,
        completes_on_submit=on_submit,
        submission=submission,
        h5p_file=package,
    )


def _package_file(reader: _Files, directory: str) -> StoredFile | None:
    """The `.h5p` package an `h5pactivity` lists in its `inforef.xml`, found in `files.xml`.

    The listing holds the course's other files too (and a folder entry named `.`); only the entry
    that belongs to this activity, is in the package area of the H5P module and has a name counts."""
    listing = reader.listing()
    if listing is None or not reader.has(f"{directory}/inforef.xml"):
        return None
    ids = {
        found.findtext("id")
        for found in reader.xml(f"{directory}/inforef.xml").iter("file")
    }
    for item in listing.findall("file"):
        name = item.findtext("filename")
        if (
            item.get("id") in ids
            and item.findtext("component") == "mod_h5pactivity"
            and item.findtext("filearea") == "package"
            and name
            and name != "."
        ):
            digest = text(item, "contenthash")
            size = text(item, "filesize")
            if digest and size and size.isdigit():
                return StoredFile(
                    name=name, content_hash=digest.lower(), size=int(size)
                )
    return None


def _idnumber(value: str | None) -> str | None:
    return value if value else None  # Moodle writes an empty string for "none"


def _submission(content: ET.Element) -> tuple[str, ...]:
    switched_on = {
        row.findtext("plugin")
        for row in content.iter("plugin_config")
        if row.findtext("subtype") == "assignsubmission"
        and row.findtext("name") == "enabled"
        and row.findtext("value") == "1"
    }
    return tuple(kind for kind in ("onlinetext", "file") if kind in switched_on)


def _course_total(reader: _Files) -> str | None:
    if not reader.has("gradebook.xml"):
        return None
    root = reader.xml("gradebook.xml")
    for item in root.iter("grade_item"):
        if item.findtext("itemtype") == "course":
            return text(item, "grademax")
    return None
