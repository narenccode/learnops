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


def usable_base(raw: str) -> str:
    """`MEDIA_BASE_URL` as the address to put in front of a relative path, or "" if it cannot be used.

    Only a plain https address: no user name or password, no query and no fragment, no space or control
    character, and a host and port that parse. A value that cannot be read gives "" and never raises, so a
    wrong setting cannot stop the service from starting. It is read from the environment each time and
    never stored (C-08).
    """
    base = raw.strip().rstrip("/")
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in base):
        return ""
    try:
        parts = urllib.parse.urlsplit(base)
        parts.port  # noqa: B018 - raises ValueError for a port that is not a number or out of range
    except ValueError:  # for example "https://[": an unclosed bracket
        return ""
    if parts.scheme != "https" or not parts.hostname or parts.query or parts.fragment:
        return ""  # no host name (for example "https://:443") is not an address
    if "@" in parts.netloc:  # a user name or password would end up in a page
        return ""
    return base


def build(folder: str, base_url: str) -> Snippet:
    base = usable_base(base_url)
    if not base:
        raise SnippetRefused(messages.NO_BASE)
    at = html.escape(f"{base}/{folder}", quote=True)
    return Snippet(
        folder,
        '<video controls preload="metadata" crossorigin="anonymous" width="720" '
        'style="max-width:100%" '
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
