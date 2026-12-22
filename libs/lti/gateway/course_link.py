"""Write shared.course_link when a mentor or administrator launches from a course.

B3 ADR §13 says the first successful launch records the link; §14.2 says the course comes from
Moodle (B4). Decision 0015 item 5 records that the gateway is the one writer. Video, Grading and
Studio only read the table.

What it does, in order, and what it never does:
- It runs after the launch is verified and the role is allowed. A learner never reaches it.
- A link that is already there is kept as it is: no Moodle call, no update, `created_at` stays.
- The course id is the LTI context id (B3 §3.1). Moodle is asked for that course; if it does not
  show it, or does not answer, nothing is written.
- It never raises. A launch must not fail because a lookup or the database did.

Off unless LTI_COURSE_LINK_WRITER=true. A half-set writer stops the gateway at start.
"""

from __future__ import annotations

import html
import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from lti.gateway.config import GatewayConfigError
from lti.gateway.verifier import LaunchResult

# A launch waits for the whole write no longer than this (the gateway), and each part has a shorter
# limit of its own, so a slow Moodle or database holds a launch for seconds, not minutes.
WAIT_SECONDS = 4.0
MOODLE_TIMEOUT_SECONDS = 3.0
DATABASE_TIMEOUT_SECONDS = 3

_log = logging.getLogger(__name__)

FLAG_VARIABLE = "LTI_COURSE_LINK_WRITER"
SITE_VARIABLE = "LTI_COURSE_LINK_SITE_ID"
DATABASE_VARIABLE = "LTI_COURSE_LINK_DATABASE_URL"

# A learner is refused before a session exists (EXT-07); this is the second guard.
WRITING_ROLES = frozenset({"mentor", "administrator"})

Outcome = Literal[
    "written",
    "exists",
    "conflict",
    "skipped_role",
    "skipped_context",
    "course_not_found",
    "lookup_failed",
    "store_failed",
]


@dataclass(frozen=True)
class CourseLink:
    iss: str
    site_id: str
    moodle_course_id: int
    course_shortname: str | None

    @property
    def lti_context_id(self) -> str:
        """The table checks that this equals the course id as text (decision 0015)."""
        return str(self.moodle_course_id)


class CourseLinkRecorder(Protocol):
    def record(self, launched: LaunchResult) -> str: ...


class FoundCourse(Protocol):
    @property
    def id(self) -> int: ...

    @property
    def shortname(self) -> str: ...


class LinkStore(Protocol):
    def exists(self, iss: str, lti_context_id: str) -> bool: ...

    def insert(self, link: CourseLink) -> str:
        """ "inserted", "exists" (this issuer and context already had a row) or "conflict" (another
        issuer already holds this site's course). Never overwrites."""
        ...


class CourseLinkWriter:
    def __init__(
        self,
        site_id: str,
        lookup: Callable[[int], FoundCourse | None],
        store: LinkStore,
    ) -> None:
        self._site_id = site_id
        self._lookup = lookup
        self._store = store

    def record(self, launched: LaunchResult) -> Outcome:
        if launched.role not in WRITING_ROLES:
            return "skipped_role"
        course_id = _course_id(launched.context.id)
        if course_id is None:
            return "skipped_context"
        try:
            if self._store.exists(launched.iss, launched.context.id):
                return "exists"
        except Exception as error:
            _log.warning("course_link exists-check failed: %s", type(error).__name__)
            return "store_failed"
        try:
            course = self._lookup(course_id)
        except Exception as error:
            _log.warning("course_link lookup failed: %s", type(error).__name__)
            return "lookup_failed"
        if course is None:
            return "course_not_found"
        link = CourseLink(
            iss=launched.iss,
            site_id=self._site_id,
            moodle_course_id=course_id,
            course_shortname=html.unescape(course.shortname).strip() or None,
        )
        try:
            inserted = self._store.insert(link)
        except Exception as error:
            _log.warning("course_link insert failed: %s", type(error).__name__)
            return "store_failed"
        if inserted == "inserted":
            return "written"
        return "conflict" if inserted == "conflict" else "exists"


def _course_id(context_id: str) -> int | None:
    """B3 §3.1: ASCII digits, no leading zero, positive."""
    if not (context_id.isascii() and context_id.isdigit()) or context_id[0] == "0":
        return None
    return int(context_id)


class PostgresCourseLinkStore:
    """One short connection per call, in autocommit: a launch is rare and must never wait on a
    pool. The role needs INSERT and SELECT on shared.course_link and nothing else."""

    def __init__(self, url: str) -> None:
        self._url = url

    def _connect(self) -> Any:
        import psycopg  # present: writer_from_env checked it at start

        return psycopg.connect(
            self._url,
            autocommit=True,
            connect_timeout=DATABASE_TIMEOUT_SECONDS,
            options=f"-c statement_timeout={DATABASE_TIMEOUT_SECONDS * 1000}",
        )

    def exists(self, iss: str, lti_context_id: str) -> bool:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT 1 FROM shared.course_link WHERE iss = %s AND lti_context_id = %s",
                (iss, lti_context_id),
            ).fetchone()
        return row is not None

    def insert(self, link: CourseLink) -> str:
        with self._connect() as connection:
            row = connection.execute(
                "INSERT INTO shared.course_link "
                "(iss, lti_context_id, site_id, moodle_course_id, course_shortname) "
                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT DO NOTHING RETURNING id",
                (
                    link.iss,
                    link.lti_context_id,
                    link.site_id,
                    link.moodle_course_id,
                    link.course_shortname,
                ),
            ).fetchone()
            if row is not None:
                return "inserted"
            same = connection.execute(
                "SELECT 1 FROM shared.course_link WHERE iss = %s AND lti_context_id = %s",
                (link.iss, link.lti_context_id),
            ).fetchone()
        return "exists" if same is not None else "conflict"


def writer_from_env(env: Mapping[str, str]) -> CourseLinkWriter | None:
    """None when the flag is off. Otherwise every setting must be there, or the gateway stops."""
    if env.get(FLAG_VARIABLE, "").strip().lower() != "true":
        return None
    site_id = env.get(SITE_VARIABLE, "").strip()
    database = env.get(DATABASE_VARIABLE, "").strip()
    if not site_id:
        raise GatewayConfigError(
            f"{SITE_VARIABLE} is not set. Set it to the Moodle site this gateway serves, "
            "for example moodle53."
        )
    if not database:
        raise GatewayConfigError(
            f"{DATABASE_VARIABLE} is not set. Set it to the address of the restricted "
            "course-link database account."
        )
    if not database.startswith(("postgresql://", "postgres://")):
        raise GatewayConfigError(
            f"{DATABASE_VARIABLE} must be a postgresql:// address."
        )
    # Imported here so a gateway with the writer off needs neither library.
    from moodle_ws import (
        HttpTransport,
        MoodleClient,
        Site,
        TransportLimits,
        find_course,
        load_site,
    )
    from moodle_ws.errors import MoodleConfigError

    try:
        import psycopg  # noqa: F401  # a missing library stops the gateway now, not at a launch
    except ImportError as error:
        raise GatewayConfigError(
            f"{FLAG_VARIABLE} is on but the psycopg library is not installed. Install "
            "psycopg and psycopg-binary in the gateway image, or turn the writer off."
        ) from error

    if site_id not in {site.value for site in Site}:
        raise GatewayConfigError(
            f"{SITE_VARIABLE} must be one of: "
            + ", ".join(site.value for site in Site)
            + "."
        )
    try:
        settings = load_site(site_id, env)
    except (
        MoodleConfigError
    ) as error:  # its messages never carry the token (libs/moodle_ws)
        raise GatewayConfigError(str(error)) from error
    limits = TransportLimits(
        timeout_s=MOODLE_TIMEOUT_SECONDS, deadline_s=WAIT_SECONDS
    )  # fixed here: MOODLE_WS_TIMEOUT_S and MOODLE_WS_DEADLINE_S do not apply to the gateway
    client = MoodleClient(settings, HttpTransport(limits=limits))

    def lookup(course_id: int) -> FoundCourse | None:
        return find_course(client, course_id=course_id)

    return CourseLinkWriter(site_id, lookup, PostgresCourseLinkStore(database))
