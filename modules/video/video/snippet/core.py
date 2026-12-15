"""The relative path and the HTML to paste into a Moodle Page.

The tool stores no URL (C-08): the address is put together from `MEDIA_BASE_URL` each time the mentor
asks. The media server must allow the Moodle site to read the files (CORS), or captions do not load.
NOT VERIFIED on Moodle 5.3, which may remove parts of pasted HTML.
"""

from __future__ import annotations

import html
import urllib.parse
from dataclasses import dataclass
from typing import Any

from media_paths import require_slug, validate_relative_path

from video.snippet import messages

_FIND = (
    "SELECT course_slug, lesson_id, state, review_state FROM video.lesson "
    "WHERE id = %s AND iss = %s AND lti_context_id = %s AND removed_at IS NULL"
)


class SnippetRefused(Exception):
    """The text says why and what to do."""


@dataclass(frozen=True)
class Snippet:
    path: str  # the lesson folder, relative (C-08)
    html: str


def build(folder: str, base_url: str) -> Snippet:
    base = base_url.strip().rstrip("/")
    parts = urllib.parse.urlsplit(base)
    if parts.scheme != "https" or not parts.netloc or parts.query or parts.fragment:
        raise SnippetRefused(messages.NO_BASE)
    if "@" in parts.netloc:  # a user name or password would be pasted into the Page
        raise SnippetRefused(messages.NO_BASE)
    at = html.escape(f"{base}/{folder}", quote=True)
    return Snippet(
        folder,
        '<video controls preload="metadata" crossorigin="anonymous" width="100%" '
        f'poster="{at}/poster.jpg">\n'
        f'  <source src="{at}/720p.mp4" type="video/mp4">\n'
        f'  <track kind="captions" src="{at}/captions.en.vtt" srclang="en" label="English" default>\n'
        "</video>",
    )


def snippet_for(
    db: Any, lesson: str, *, iss: str, context_id: str, base_url: str
) -> Snippet:
    """`iss` and `context_id` must come from a checked LTI session, never from the request."""
    row = db.execute(_FIND, (lesson, iss, context_id)).fetchone()
    if row is None:
        raise SnippetRefused(messages.NOT_FOUND)
    course, lesson_id, state, review = row
    if state != "ready":
        raise SnippetRefused(messages.NOT_READY)
    if review != "approved":
        raise SnippetRefused(messages.NOT_APPROVED)
    require_slug(course, "course_slug")
    if not validate_relative_path(lesson_id):
        raise SnippetRefused(messages.NOT_FOUND)
    return build(f"courses/{course}/{lesson_id}", base_url)
