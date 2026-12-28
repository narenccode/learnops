"""The second check of a `sections-only` build, made on the finished files (FR-S-07; design section 4).

The package is refused at validation if it names a protected item, but a file made for merging into
the template must also be right on its own: a mistake in the writer must not become a protected item,
a section 0, course completion criteria or a badge inside a template course. So the finished files are
read again, and the build is refused if any of those four is there (PRD B1.4, Studio module rule 2).
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from collections.abc import Collection

from .. import messages

# The two items the template owns (PRD B1.4). A site adds its own through STUDIO_PROTECTED_IDNUMBERS.
DEFAULT_PROTECTED = ("final-project", "course-feedback")


def protected_findings(
    files: dict[str, bytes], *, idnumbers: Collection[str], section: int
) -> list[str]:
    """What in `files` a `sections-only` build must not hold, as sentences; empty when it is clean.

    `files` is the backup as `course_files` makes it, keyed by path. `section` is the number of the
    section the template keeps for its protected items."""
    found: list[str] = []
    protected = set(idnumbers)
    for name in sorted(files):
        if "badge" in name.lower():
            found.append(messages.BUILD_FOUND_BADGE.format(place=name))
        elif name.endswith("/module.xml"):
            idnumber = ET.fromstring(files[name]).findtext("idnumber")
            if idnumber in protected:
                found.append(
                    messages.BUILD_FOUND_IDNUMBER.format(idnumber=idnumber, place=name)
                )
        elif name.startswith("sections/") and name.endswith("/section.xml"):
            number = ET.fromstring(files[name]).findtext("number")
            if number in ("0", str(section)):
                found.append(
                    messages.BUILD_FOUND_SECTION.format(number=number, place=name)
                )
    if "completion.xml" in files and len(ET.fromstring(files["completion.xml"])):
        found.append(messages.BUILD_FOUND_COMPLETION)
    if "moodle_backup.xml" in files and _badges_on(files["moodle_backup.xml"]):
        found.append(messages.BUILD_FOUND_BADGE.format(place="moodle_backup.xml"))
    return found


def _badges_on(index: bytes) -> bool:
    """True if the backup's own setting says badges are included."""
    return any(
        setting.findtext("name") == "badges" and setting.findtext("value") != "0"
        for setting in ET.fromstring(index).iter("setting")
    )
