"""Bulk approve (FR-G-05 "bulk approve for unchanged drafts", FR-G-07; design §6.1; PRD SEC-09, OPS-06).

    POST /api/courses/{course}/submissions/{v}/approve-all?draft_set=<id>   one version
    POST /api/courses/{course}/approve-unchanged                           every clean version

Both need course access and the CSRF check. A version is approved in bulk only when it is clean: not
stale and not already queued or written; its latest draft set is usable, has a draft for every
criterion of its table, every draft is `ok` (none flagged or unavailable: the guide's pilot rule, 26 Nov
2026), no criterion has a decision yet, and no similarity flag on the version waits for a mentor's
acknowledgement (decided by owner and peer, 21 Dec 2026: a flag is a prompt to look, so the mentor
looks before anything is approved in bulk). Then one `approve` event per criterion, based on no earlier
event, keeps the drafted score and feedback (before and after are the same), the version becomes
`approved`, and one audit entry is written, all in one transaction. The version row is locked first and
the approval table's unique index refuses a second first-decision, so two mentors at once approve a
version once. `approve-all` names the draft set the page showed, so a redraft in between is refused
(`draft_changed`). Anything not clean is left for the mentor to decide criterion by criterion.
"""

from __future__ import annotations

import json
import logging
import math
import re
import uuid
from dataclasses import dataclass
from typing import Any, Final, NoReturn, Protocol

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

# A version in one of these states is past review: its grade is queued, being written or written.
PAST_REVIEW: Final = ("write_queued", "written", "write_unknown", "conflict", "refused")
# Outcome -> (HTTP status, error code) for approve-all; "approved" is the success.
REFUSALS: Final = {
    "not_found": (404, "submission_not_found"),
    "stale": (409, "version_stale"),
    "past_review": (409, "not_reviewable"),
    "no_draft": (409, "no_usable_draft"),
    "draft_changed": (409, "draft_changed"),
    "incomplete": (409, "needs_review"),
    "flagged": (409, "needs_review"),
    "unavailable": (409, "needs_review"),
    "already_decided": (409, "already_decided"),
    "similar": (409, "similarity_not_acknowledged"),
}
_UUID: Final = re.compile(r"[0-9a-fA-F-]{36}")


class ApprovalsDown(Exception):
    """The database did not answer; nothing was saved. Its error text can hold the address."""


class Approvals(Protocol):
    def approve_all(
        self, access: CourseAccess, version: uuid.UUID, draft_set: uuid.UUID
    ) -> str: ...

    def approve_unchanged(self, access: CourseAccess) -> dict[str, Any]: ...


def approve_clean(
    conn: Any,
    access: CourseAccess,
    version_id: uuid.UUID,
    expected_set: uuid.UUID | None,
    action: str,
) -> str:
    """Approve one clean version in one transaction, or return why not (a key of REFUSALS)."""
    course, who = access.course, access.principal
    with conn.transaction():
        row = conn.execute(
            "SELECT v.state, s.parsed FROM grading.submission_version v "
            "JOIN grading.marking_table_snapshot s ON s.id = v.marking_table_snapshot_id "
            "WHERE v.id = %s AND v.site_id = %s AND v.moodle_course_id = %s FOR UPDATE OF v",
            (version_id, course.site_id, course.moodle_course_id),
        ).fetchone()
        if row is None:
            return "not_found"
        state, parsed = row
        if state == "stale":
            return "stale"
        if state in PAST_REVIEW:
            return "past_review"
        # The set the review view shows: the latest one that is not discarded.
        latest = conn.execute(
            "SELECT id, status FROM grading.draft_set WHERE version_id = %s "
            "AND status <> 'discarded' ORDER BY created_at DESC LIMIT 1",
            (version_id,),
        ).fetchone()
        if latest is None or latest[1] != "ok":
            return "no_draft"
        draft_set = latest[0]
        if expected_set is not None and draft_set != expected_set:
            return "draft_changed"
        drafts = conn.execute(
            "SELECT criterion_key, score, feedback, status FROM grading.draft "
            "WHERE draft_set_id = %s ORDER BY criterion_key::int",
            (draft_set,),
        ).fetchall()
        if [key for key, *_ in drafts] != [
            str(i) for i in range(1, len(parsed["criteria"]) + 1)
        ]:
            return "incomplete"
        statuses = {status for *_, status in drafts}
        if "unavailable" in statuses:
            return "unavailable"
        if "flagged" in statuses:
            return "flagged"
        if conn.execute(
            "SELECT 1 FROM grading.approval WHERE draft_set_id = %s LIMIT 1",
            (draft_set,),
        ).fetchone():
            return "already_decided"
        # Either side of a pair: a flag is stored once, with the smaller version id as version_a.
        if conn.execute(
            "SELECT 1 FROM grading.similarity_flag WHERE (version_a = %s OR version_b = %s) "
            "AND acknowledged_at IS NULL LIMIT 1",
            (version_id, version_id),
        ).fetchone():
            return "similar"
        for key, score, feedback, _ in drafts:
            kept = json.dumps({"score": float(score), "feedback": feedback})
            conn.execute(
                "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
                "approver_sub, before, after) VALUES (%s, %s, %s, 'approve', %s, %s::jsonb, %s::jsonb)",
                (version_id, draft_set, key, who.sub, kept, kept),
            )
        conn.execute(
            "UPDATE grading.submission_version SET state = 'approved' WHERE id = %s",
            (version_id,),
        )
        record(
            conn,
            AuditEntry(
                module="grading",
                actor=who.sub,
                action=action,
                iss=who.iss,
                lti_context_id=who.context_id,
                object_ids={
                    "version": str(version_id),
                    "draft_set": str(draft_set),
                    "criteria": len(drafts),
                    "site": course.site_id,
                    "course": course.moodle_course_id,
                },
            ),
        )
    return "approved"


def _approve_once(
    conn: Any,
    access: CourseAccess,
    version_id: uuid.UUID,
    expected: uuid.UUID | None,
    action: str,
) -> str:
    """`approve_clean`, with a first decision someone else just saved counted as already decided."""
    import psycopg

    try:
        return approve_clean(conn, access, version_id, expected, action)
    except psycopg.errors.UniqueViolation:
        return "already_decided"


@dataclass(frozen=True)
class PostgresApprovals:
    url: str
    timeout_seconds: float

    def _connect(self) -> Any:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self.timeout_seconds * 1000))
        return psycopg.connect(
            self.url,
            autocommit=True,
            connect_timeout=max(1, math.ceil(self.timeout_seconds)),
            options=f"-c statement_timeout={ms}",
        )

    def approve_all(
        self, access: CourseAccess, version: uuid.UUID, draft_set: uuid.UUID
    ) -> str:
        try:
            with self._connect() as conn:
                return _approve_once(
                    conn, access, version, draft_set, "approval.approve_all"
                )
        except Exception as error:  # noqa: BLE001 - driver and audit text can hold sensitive data
            _down("approval.approve_all", error)

    def approve_unchanged(self, access: CourseAccess) -> dict[str, Any]:
        course = access.course
        approved: list[str] = []
        skipped: dict[str, int] = {}
        try:
            with self._connect() as conn:
                versions = conn.execute(
                    "SELECT id FROM grading.submission_version WHERE site_id = %s AND "
                    "moodle_course_id = %s AND state <> 'stale' AND state <> ALL(%s) ORDER BY id",
                    (course.site_id, course.moodle_course_id, list(PAST_REVIEW)),
                ).fetchall()
                for (version,) in versions:
                    outcome = _approve_once(
                        conn, access, version, None, "approval.approve_unchanged"
                    )
                    if outcome == "approved":
                        approved.append(str(version))
                    else:
                        skipped[outcome] = skipped.get(outcome, 0) + 1
        except Exception as error:  # noqa: BLE001 - driver and audit text can hold sensitive data
            _down("approval.approve_unchanged", error)
        return {"approved": len(approved), "versions": approved, "skipped": skipped}


def _down(action: str, error: Exception) -> NoReturn:
    log.warning(
        "approval unavailable",
        extra={"action": action, "error_type": type(error).__name__},
    )
    raise ApprovalsDown() from None


def add_approve_routes(app: FastAPI, approvals: Approvals | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    def store() -> Approvals:
        if approvals is None:
            raise refused(503, "database_not_configured")
        return approvals

    @app.post(
        "/api/courses/{course}/submissions/{version}/approve-all",
        dependencies=[Depends(csrf)],
    )
    def approve_all(
        version: str, draft_set: str = "", checked: CourseAccess = Depends(access)
    ) -> Any:
        try:
            version_id = uuid.UUID(version)
        except ValueError:
            raise refused(404, "submission_not_found") from None
        # Checked here, not by FastAPI: its 422 answer repeats what was sent.
        if not _UUID.fullmatch(draft_set):
            raise refused(400, "bad_draft_set")
        try:
            expected = uuid.UUID(draft_set)
        except ValueError:
            raise refused(400, "bad_draft_set") from None
        try:
            outcome = store().approve_all(checked, version_id, expected)
        except ApprovalsDown:
            raise refused(503, "database_unavailable") from None
        if outcome != "approved":
            status, code = REFUSALS[outcome]
            raise refused(status, code)
        return JSONResponse(
            {"version": str(version_id), "state": "approved"},
            headers={"Cache-Control": "no-store"},
        )

    @app.post("/api/courses/{course}/approve-unchanged", dependencies=[Depends(csrf)])
    def approve_unchanged(checked: CourseAccess = Depends(access)) -> Any:
        try:
            body = store().approve_unchanged(checked)
        except ApprovalsDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(body, headers={"Cache-Control": "no-store"})
