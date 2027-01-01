"""What every writer shares: library versions, the escaping rule and the zip layout.

An .h5p file written here holds no library folders: it uses the libraries installed on the
Moodle site (decision 0008).
"""

import html
import io
import json
import zipfile
from typing import Any

# B7 section 3 pins QuestionSet 1.21.14; a package names major.minor only. MultiChoice is what a
# question set embeds; B7 does not pin it. It is a Moodle site prerequisite (README).
QUESTION_SET = ("H5P.QuestionSet", 1, 21)
MULTI_CHOICE = ("H5P.MultiChoice", 1, 16)
# B7 section 3 pins DragQuestion 1.15.37. The others are what a DragQuestion lists as its own
# dependencies in a file made on the lab Moodle 5.3 (29 December 2026, FR-S-12 slice 5): the same
# versions are installed on the site when it lists DragQuestion. Major.minor only, as for the others.
DRAG_QUESTION = ("H5P.DragQuestion", 1, 15)
DRAG_QUESTION_DEPENDENCIES = [
    DRAG_QUESTION,
    ("H5P.AdvancedText", 1, 1),
    ("FontAwesome", 4, 5),
    ("H5P.JoubelUI", 1, 3),
    ("H5P.FontIcons", 1, 0),
    ("H5P.Transition", 1, 0),
    ("H5P.Components", 1, 0),
    ("jQuery.ui", 1, 10),
    ("H5P.Question", 1, 5),
]

_ZIP_DATE = (1980, 1, 1, 0, 0, 0)  # fixed, so the same input gives the same bytes


def library_name(library: tuple[str, int, int]) -> str:
    name, major, minor = library
    return f"{name} {major}.{minor}"


def as_html(text: str) -> str:
    """Model text for a field H5P renders as HTML: shown as written, never as markup."""
    return html.escape(text)


def as_title(text: str) -> str:
    """Titles are shown both as text and inside HTML, so markup characters are removed."""
    return text.replace("<", "").replace(">", "").strip()


def build_package(
    title: str, libraries: list[tuple[str, int, int]], content: dict[str, Any]
) -> bytes:
    """Zip ``h5p.json`` and ``content/content.json``. The first library is the main one."""
    manifest = {
        "title": as_title(title),
        "language": "und",
        "license": "U",
        "mainLibrary": libraries[0][0],
        "embedTypes": ["div"],
        "preloadedDependencies": [
            {"machineName": name, "majorVersion": major, "minorVersion": minor}
            for name, major, minor in libraries
        ],
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for path, document in (
            ("h5p.json", manifest),
            ("content/content.json", content),
        ):
            entry = zipfile.ZipInfo(path, date_time=_ZIP_DATE)
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, json.dumps(document, ensure_ascii=False, indent=1))
    return buffer.getvalue()
