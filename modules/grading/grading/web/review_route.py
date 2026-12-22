"""The review view's read routes (FR-G-05; design §6.1; PRD C3.4, SEC-02, OPS-06).

    GET /api/courses/{course}/submissions?page=N   the course's current versions, 50 a page
    GET /api/courses/{course}/submissions/{v}      one version: criteria, drafts, checks, decisions,
                                                   similarity flags, the latest write attempt and
                                                   the preview of what would be written

Both have course access, so a mentor or administrator sees only the course they launched from; the
site and course come from `shared.course_link`, never from the request, and another course's
version is 404. A similarity flag shows the other learner of the pair, who is of the same course and
assignment, and whether a mentor acknowledged it; never who did. Learners are shown by their Moodle user id: LearnOps stores no names. Evidence
quotes and feedback are learner-originated or model-written text: they are returned as JSON data,
and the page escapes them (§9.5). The preview is built by the write worker's own text function, so the
mentor sees exactly what is written (§9.5, §10.1 step 6). Opening a submission is audited as `submission.view`, an access
event the timing metric needs (§6.4). A failure is logged by its class name only.
"""

from __future__ import annotations

import logging
import math
import re
import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Final, NoReturn, Protocol

from fastapi import Depends, FastAPI
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from audit_log import AuditEntry, record

from ..jobs.write_job import Criterion, comment_text
from .course_access import CourseAccess, refused
from .retry_route import CONFIRM_INSTEAD, RETRYABLE

log = logging.getLogger("grading.web")

PAGE_SIZE: Final = 50
_PAGE: Final = re.compile(r"[1-9][0-9]{0,5}")


class ReviewsDown(Exception):
    """The database did not answer; its error text can hold the address."""


class Reviews(Protocol):
    def page(self, access: CourseAccess, number: int) -> dict[str, Any]: ...

    def submission(
        self, access: CourseAccess, version_id: uuid.UUID
    ) -> dict[str, Any] | None: ...


# A discarded draft set leaves the review view (design §6.2): the latest other set is shown, or none.
# The latest draft set of each current version, its total when every criterion has a score, and
# how many criteria are flagged or unavailable.
LIST: Final = """
SELECT v.id, v.assignment_idnumber, v.learner_ref, v.state, ds.status,
       CASE WHEN ds.status = 'ok' AND NOT EXISTS (
                SELECT 1 FROM grading.draft d WHERE d.draft_set_id = ds.id AND d.score IS NULL)
            THEN (SELECT sum(d.score) FROM grading.draft d WHERE d.draft_set_id = ds.id) END,
       (SELECT count(*) FROM grading.draft d WHERE d.draft_set_id = ds.id AND d.status = 'flagged'),
       (SELECT count(*) FROM grading.draft d WHERE d.draft_set_id = ds.id
            AND d.status = 'unavailable'),
       (SELECT count(*) FROM grading.similarity_flag f
            WHERE (f.version_a = v.id OR f.version_b = v.id) AND f.acknowledged_at IS NULL)
FROM grading.submission_version v
LEFT JOIN LATERAL (
    SELECT s.id, s.status FROM grading.draft_set s
    WHERE s.version_id = v.id AND s.status <> 'discarded'
    ORDER BY s.created_at DESC LIMIT 1) ds ON true
WHERE v.site_id = %s AND v.moodle_course_id = %s AND v.state <> 'stale'
ORDER BY v.assignment_idnumber, v.learner_ref, v.id
LIMIT %s OFFSET %s
"""
# Counted on its own, so a page past the last one still reports the course's total (review of #503).
COUNT: Final = (
    "SELECT count(*) FROM grading.submission_version "
    "WHERE site_id = %s AND moodle_course_id = %s AND state <> 'stale'"
)
VERSION: Final = (
    "SELECT v.id, v.assignment_idnumber, v.learner_ref, v.state, s.parsed "
    "FROM grading.submission_version v "
    "JOIN grading.marking_table_snapshot s ON s.id = v.marking_table_snapshot_id "
    "WHERE v.id = %s AND v.site_id = %s AND v.moodle_course_id = %s"
)
DRAFT_SET: Final = (
    "SELECT id, check_run_id, status, reason_code, prompt_version, created_at "
    "FROM grading.draft_set WHERE version_id = %s AND status <> 'discarded' "
    "ORDER BY created_at DESC LIMIT 1"
)
DRAFTS: Final = (
    "SELECT criterion_key, score, status, flags, evidence, feedback FROM grading.draft "
    "WHERE draft_set_id = %s"
)
CHECKS: Final = (
    "SELECT check_key, check_name, check_arg, result, reason_code, evidence, learner_originated "
    "FROM grading.submission_check WHERE check_run_id = %s ORDER BY check_key"
)
# The version's similarity flags from either side of the pair, with the other learner (§3.1). Flags
# are indicators for the mentor, never a decision (PRD C3.11).
SIMILAR: Final = (
    "SELECT f.id, f.kind, f.score, f.threshold, o.id, o.learner_ref, o.state, f.acknowledged_at "
    "FROM grading.similarity_flag f JOIN grading.submission_version o "
    "ON o.id = CASE WHEN f.version_a = %(v)s THEN f.version_b ELSE f.version_a END "
    "WHERE f.version_a = %(v)s OR f.version_b = %(v)s ORDER BY f.score DESC, f.id"
)
# The version's latest write attempt: what Moodle did with the last write, and whether the mentor may ask
# for it to be sent again (design §10.1; the retry route decides again when it is asked).
WRITE_ATTEMPT: Final = (
    "SELECT id, status, error_code, coalesce(finished_at, created_at) FROM grading.write_attempt "
    "WHERE version_id = %s ORDER BY created_at DESC, id DESC LIMIT 1"
)
# Only these version states can start a retry: a retry already queued (`write_queued`) cannot be asked
# for again, and `written`, `conflict` and a stale version never are.
RETRY_STATES: Final = frozenset({"refused", "write_unknown"})
# Per criterion, the event no later event is based on (design §5.3).
HEADS: Final = (
    "SELECT a.criterion_key, a.id, a.action, a.after, a.created_at FROM grading.approval a "
    "WHERE a.draft_set_id = %s AND NOT EXISTS (SELECT 1 FROM grading.approval b "
    "WHERE b.based_on_event_id = a.id)"
)


def _number(value: Any) -> float | int | None:
    if value is None:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


@dataclass(frozen=True)
class PostgresReviews:
    """One short connection per request: read-only for the list, and for a submission one that may
    write only its access entry."""

    url: str
    timeout_seconds: float

    def _connect(self, *, read_only: bool) -> Any:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self.timeout_seconds * 1000))
        options = f"-c statement_timeout={ms}"
        if read_only:
            options = f"-c default_transaction_read_only=on {options}"
        return psycopg.connect(
            self.url,
            autocommit=True,
            connect_timeout=max(1, math.ceil(self.timeout_seconds)),
            options=options,
        )

    def page(self, access: CourseAccess, number: int) -> dict[str, Any]:
        course = access.course
        try:
            # One transaction, so the total and the page see the same versions.
            with self._connect(read_only=True) as conn, conn.transaction():
                rows = conn.execute(
                    LIST,
                    (
                        course.site_id,
                        course.moodle_course_id,
                        PAGE_SIZE,
                        (number - 1) * PAGE_SIZE,
                    ),
                ).fetchall()
                (total_count,) = conn.execute(
                    COUNT, (course.site_id, course.moodle_course_id)
                ).fetchone()
        except Exception as error:  # noqa: BLE001 - driver text can contain the DB address
            _down("review.list", error)
        return {
            "page": number,
            "page_size": PAGE_SIZE,
            "total": int(total_count),
            "submissions": [
                {
                    "version": str(v_id),
                    "assignment": idnumber,
                    "learner": int(learner),
                    "state": state,
                    "draft": draft_status,
                    "draft_total": _number(total),
                    "flagged": int(flagged),
                    "unavailable": int(unavailable),
                    # Similarity flags not yet acknowledged by a mentor (FR-G-04).
                    "similar": int(similar),
                }
                for (
                    v_id,
                    idnumber,
                    learner,
                    state,
                    draft_status,
                    total,
                    flagged,
                    unavailable,
                    similar,
                ) in rows
            ],
        }

    def submission(
        self, access: CourseAccess, version_id: uuid.UUID
    ) -> dict[str, Any] | None:
        course, who = access.course, access.principal
        try:
            with self._connect(read_only=False) as conn:
                row = conn.execute(
                    VERSION, (version_id, course.site_id, course.moodle_course_id)
                ).fetchone()
                if row is None:
                    return None
                body = _detail(conn, row)
                record(
                    conn,
                    AuditEntry(
                        module="grading",
                        actor=who.sub,
                        action="submission.view",
                        iss=who.iss,
                        lti_context_id=who.context_id,
                        object_ids={
                            "version": str(version_id),
                            "site": course.site_id,
                            "course": course.moodle_course_id,
                        },
                    ),
                )
        except Exception as error:  # noqa: BLE001 - driver and audit text can hold sensitive data
            _down("review.detail", error)
        return body


def _down(action: str, error: Exception) -> NoReturn:
    log.warning(
        "review data unavailable",
        extra={"action": action, "error_type": type(error).__name__},
    )
    raise ReviewsDown() from None


def _write(row: tuple[Any, ...] | None, state: str) -> dict[str, Any] | None:
    """The latest write attempt and `retryable`: it ended refused, or unknown but not because Moodle
    already holds the grade (the mentor confirms that one), and no retry is queued."""
    if row is None:
        return None
    attempt, status, error_code, at = row
    return {
        "attempt": str(attempt),
        "status": status,
        "error_code": error_code,
        "at": at,
        "retryable": state in RETRY_STATES
        and status in RETRYABLE
        and error_code != CONFIRM_INSTEAD,
    }


def _detail(conn: Any, row: tuple[Any, ...]) -> dict[str, Any]:
    version_id, idnumber, learner, state, parsed = row
    draft_set = conn.execute(DRAFT_SET, (version_id,)).fetchone()
    drafts: dict[str, tuple[Any, ...]] = {}
    checks: dict[str, list[dict[str, Any]]] = {}
    heads: dict[str, tuple[Any, ...]] = {}
    conflicts: set[str] = set()
    if draft_set is not None:
        drafts = {r[0]: r for r in conn.execute(DRAFTS, (draft_set[0],)).fetchall()}
        for r in conn.execute(HEADS, (draft_set[0],)).fetchall():
            # Two heads for one criterion: the write worker refuses that too.
            if r[0] in heads:
                conflicts.add(r[0])
            heads[r[0]] = r
        if draft_set[1] is not None:
            for key, name, arg, result, reason, evidence, learner_text in conn.execute(
                CHECKS, (draft_set[1],)
            ).fetchall():
                checks.setdefault(key.split(".")[0], []).append(
                    {
                        "key": key,
                        "name": name,
                        "arg": arg,
                        "result": result,
                        "reason": reason,
                        "evidence": evidence,
                        "learner_originated": learner_text,
                    }
                )
    criteria = []
    for i, criterion in enumerate(parsed["criteria"], 1):
        key = str(i)
        draft = drafts.get(key)
        head = heads.get(key)
        criteria.append(
            {
                "key": key,
                "name": criterion["name"],
                "points": criterion["points"],
                "full_marks_when": criterion["full_marks_when"],
                "judgement_only": not criterion["checks"],
                "draft": None
                if draft is None
                else {
                    "score": _number(draft[1]),
                    "status": draft[2],
                    "flags": draft[3],
                    "evidence": draft[4],
                    "feedback": draft[5],
                },
                "checks": checks.get(key, []),
                # The page sends this id back as based_on_event_id; none before the first decision.
                "decision": None
                if head is None
                else {
                    "event": str(head[1]),
                    "action": head[2],
                    "score": _number(head[3].get("score")),
                    "feedback": head[3].get("feedback"),
                    "at": head[4],
                },
            }
        )
    return {
        "version": str(version_id),
        "write": _write(conn.execute(WRITE_ATTEMPT, (version_id,)).fetchone(), state),
        "preview": _preview(parsed, draft_set, drafts, heads, conflicts),
        "assignment": idnumber,
        "learner": int(learner),
        "state": state,
        "points_total": parsed.get("points_total"),
        "draft_set": None
        if draft_set is None
        else {
            "id": str(draft_set[0]),
            "status": draft_set[2],
            "reason": draft_set[3],
            "prompt_version": draft_set[4],
            "created_at": draft_set[5],
        },
        "criteria": criteria,
        "similarity": [
            {
                "flag": str(flag),
                "kind": kind,
                "score": score,
                "threshold": threshold,
                "other_version": str(other),
                "other_learner": int(other_learner),
                "other_state": other_state,
                "acknowledged_at": acknowledged_at,
            }
            for flag, kind, score, threshold, other, other_learner, other_state, acknowledged_at in (
                conn.execute(SIMILAR, {"v": version_id}).fetchall()
            )
        ],
    }


def _preview(
    parsed: dict[str, Any],
    draft_set: tuple[Any, ...] | None,
    drafts: dict[str, tuple[Any, ...]],
    heads: dict[str, tuple[Any, ...]],
    conflicts: set[str],
) -> dict[str, Any] | None:
    """What the write would send: each criterion's decision (approve or edit), or its draft before
    one. None while any criterion has no score or is rejected, and for a draft set the write worker
    would not use (it writes only from an `ok` set), and while any criterion has two current
    decisions (the write worker refuses those as approval_conflict, so none is shown)."""
    if draft_set is None or draft_set[2] != "ok" or conflicts:
        return None
    criteria = [
        Criterion(str(i), str(c["name"]), int(c["points"]))
        for i, c in enumerate(parsed["criteria"], 1)
    ]
    scores: dict[str, Decimal] = {}
    feedback: dict[str, str] = {}
    for c in criteria:
        head, draft = heads.get(c.key), drafts.get(c.key)
        if head is not None:
            if head[2] not in ("approve", "edit"):
                return None
            value, text = head[3].get("score"), head[3].get("feedback")
        elif draft is not None:
            value, text = draft[1], draft[5]
        else:
            return None
        try:
            score = Decimal(str(value))
        except InvalidOperation:
            return None
        if value is None or not score.is_finite() or not 0 <= score <= c.points:
            return None
        scores[c.key], feedback[c.key] = score, str(text or "")
    return {
        "total": _number(sum(scores.values(), Decimal(0))),
        "points_total": sum(c.points for c in criteria),
        "text": comment_text(criteria, scores, feedback),
    }


def add_review_read_routes(app: FastAPI, reviews: Reviews | None) -> None:
    access = app.state.require_course_access

    def store() -> Reviews:
        if reviews is None:
            raise refused(503, "database_not_configured")
        return reviews

    @app.get("/api/courses/{course}/submissions")
    def submissions(page: str = "1", checked: CourseAccess = Depends(access)) -> Any:
        # Checked here, not by FastAPI: its 422 answer repeats what was sent.
        if not _PAGE.fullmatch(page):
            raise refused(400, "bad_page")
        try:
            body = store().page(checked, int(page))
        except ReviewsDown:
            raise refused(503, "database_unavailable") from None
        return JSONResponse(
            jsonable_encoder(body), headers={"Cache-Control": "no-store"}
        )

    @app.get("/api/courses/{course}/submissions/{version}")
    def submission(version: str, checked: CourseAccess = Depends(access)) -> Any:
        try:
            version_id = uuid.UUID(version)
        except ValueError:
            raise refused(404, "submission_not_found") from None
        try:
            body = store().submission(checked, version_id)
        except ReviewsDown:
            raise refused(503, "database_unavailable") from None
        if body is None:
            raise refused(404, "submission_not_found")
        return JSONResponse(
            jsonable_encoder(body), headers={"Cache-Control": "no-store"}
        )
