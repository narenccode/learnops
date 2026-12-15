"""Course access: the one check every course route makes (design §6.1; PRD SEC-02, A5; Q35).

The course is the URL's `{course}`: the Moodle course id, which B3 section 3.1 makes equal to the
launch's context id. A mentor and an administrator alike reach only the course they launched from
(Q35: an administrator reaches any course "through its own launch"), so any other course is 404,
as the design says for a mismatch. The course's site comes from `shared.course_link`, found by
issuer plus context id, never by the context id alone: two Moodle sites can use the same course
number. Grading only reads that table.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any, Final, Protocol

from gateway_session import AccessRefused, Principal

from .. import messages

# B3 section 3.1: ASCII digits, no leading zero; 19 digits at most, so it fits a bigint.
_COURSE_ID: Final = re.compile(r"[1-9][0-9]{0,18}")
FIND_LINK: Final = (
    "SELECT site_id, moodle_course_id, course_shortname FROM shared.course_link "
    "WHERE iss = %s AND lti_context_id = %s"
)


class LinksDown(Exception):
    """The database did not answer. Its error text is not kept: it can hold the address."""


@dataclass(frozen=True)
class CourseLink:
    """What grading keys its rows by: the site and the Moodle course id (design §5.1)."""

    site_id: str
    moodle_course_id: int
    shortname: str | None


@dataclass(frozen=True)
class CourseAccess:
    """A checked request: who asks, and the course they may work on."""

    principal: Principal
    course: CourseLink


class CourseLinks(Protocol):
    def find(self, iss: str, context_id: str) -> CourseLink | None:
        """The `shared.course_link` row of this issuer and context id, if there is one; raises
        `LinksDown` when the database does not answer."""


def refused(status: int, code: str) -> AccessRefused:
    return AccessRefused(status, code, messages.ERRORS[code][0])


def check_course(principal: Principal, course: str, links: CourseLinks) -> CourseLink:
    """The course link a principal may use for the URL's course, or raise `AccessRefused`."""
    if principal.role not in ("mentor", "administrator"):
        # The session client refused it first (EXT-07); this is the second check.
        raise refused(403, "not_allowed")
    if not _COURSE_ID.fullmatch(course) or course != principal.context_id:
        raise refused(404, "course_not_found")
    try:
        link = links.find(principal.iss, principal.context_id)
    except LinksDown:
        raise refused(503, "database_unavailable") from None
    if link is None:
        raise refused(403, "course_not_linked")
    # The table's check rules this out; this is a second check.
    if str(link.moodle_course_id) != course:
        raise refused(404, "course_not_found")
    return link


class PostgresCourseLinks:
    """One short read-only connection per check, like /health's heartbeat count."""

    def __init__(self, url: str, timeout_seconds: float) -> None:
        self._url, self._timeout = url, timeout_seconds

    def find(self, iss: str, context_id: str) -> CourseLink | None:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self._timeout * 1000))
        try:
            with psycopg.connect(
                self._url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self._timeout)),
                options=f"-c default_transaction_read_only=on -c statement_timeout={ms}",
            ) as conn:
                row: Any = conn.execute(FIND_LINK, (iss, context_id)).fetchone()
        except (psycopg.Error, OSError):
            raise LinksDown() from None
        if row is None:
            return None
        return CourseLink(str(row[0]), int(row[1]), row[2])
