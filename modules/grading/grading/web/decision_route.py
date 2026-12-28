"""Decisions on one criterion (FR-G-05 approve / edit / reject, FR-G-07; design §5.3, §6.1; SEC-09, OPS-06).

    POST /api/courses/{course}/submissions/{v}/criteria/{key}/approve   {based_on_event_id}
    POST /api/courses/{course}/submissions/{v}/criteria/{key}/edit      {based_on_event_id, score, feedback}
    POST /api/courses/{course}/submissions/{v}/criteria/{key}/reject    {based_on_event_id}
    POST /api/courses/{course}/submissions/{v}/criteria/{key}/revoke    {based_on_event_id}

All need course access and the CSRF check. Each decision is one new, append-only approval event that
names the event it replaces (`based_on_event_id`, null before the first): if that is not the
criterion's latest event, someone else decided meanwhile, and the answer is 409 `edit_conflict` with
nothing saved, so a mentor never overwrites a decision they did not see (design §5.3). The version row
is locked and the approval table's unique index refuses a second event on the same prior one, so two
mentors at once cannot both succeed. The event stores the score and feedback before and after (what
changed from the draft, FR-G-07). The version becomes `approved` when every criterion's latest event
is an approval (approve or edit) and goes back to `drafted` when one is not. Each decision is audited
as `approval.<action>` with ids only. Nothing reaches Moodle here: the write is a separate, explicit
step (FR-G-06). Undo: events are never deleted; `revoke` withdraws an approval, `reject` sets one aside.

A body may name the draft set the page showed (`draft_set`); after a redraft it is refused with
`draft_changed`. Unknown body fields are ignored (design §A9: readers ignore unknown fields).
"""

from __future__ import annotations

import json
import logging
import math
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Final, NoReturn, Protocol

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from audit_log import AuditEntry, record

from .approve_route import PAST_REVIEW
from .course_access import CourseAccess, refused

log = logging.getLogger("grading.web")

ACTIONS: Final = ("approve", "edit", "reject", "revoke")
APPROVED: Final = ("approve", "edit")  # the events the write counts as an approval
FEEDBACK_MAX_CHARS: Final = 10000
BODY_MAX_BYTES: Final = 64 * 1024
# Outcome -> (HTTP status, error code); "saved" is the success.
REFUSALS: Final = {
    "not_found": (404, "submission_not_found"),
    "no_criterion": (404, "criterion_not_found"),
    "stale": (409, "version_stale"),
    "past_review": (409, "not_reviewable"),
    "no_draft": (409, "no_usable_draft"),
    "draft_changed": (409, "draft_changed"),
    "conflict": (409, "edit_conflict"),
    "bad_score": (400, "bad_score"),
    "no_score": (409, "no_score"),
    "unchanged": (409, "decision_unchanged"),
    "nothing_to_revoke": (409, "nothing_to_revoke"),
}


@dataclass(frozen=True)
class Decision:
    """What the mentor sent, already checked for shape."""

    action: str
    based_on: uuid.UUID | None
    draft_set: uuid.UUID | None = None
    score: Decimal | None = None  # edit only
    feedback: str | None = None  # edit only


class DecisionsDown(Exception):
    """The database did not answer; nothing was saved. Its error text can hold the address."""


class Decisions(Protocol):
    def decide(
        self, access: CourseAccess, version: uuid.UUID, key: str, decision: Decision
    ) -> tuple[str, dict[str, Any]]: ...


def _values(score: Any, feedback: Any) -> dict[str, Any]:
    return {
        "score": None if score is None else float(score),
        "feedback": "" if feedback is None else str(feedback),
    }


def decide(
    conn: Any,
    access: CourseAccess,
    version_id: uuid.UUID,
    key: str,
    decision: Decision,
) -> tuple[str, dict[str, Any]]:
    """Save one decision in one transaction, or return why not (a key of REFUSALS)."""
    course, who = access.course, access.principal
    with conn.transaction():
        row = conn.execute(
            "SELECT v.state, s.parsed FROM grading.submission_version v "
            "JOIN grading.marking_table_snapshot s ON s.id = v.marking_table_snapshot_id "
            "WHERE v.id = %s AND v.site_id = %s AND v.moodle_course_id = %s FOR UPDATE OF v",
            (version_id, course.site_id, course.moodle_course_id),
        ).fetchone()
        if row is None:
            return "not_found", {}
        state, parsed = row
        criteria = parsed["criteria"]
        keys = [str(i) for i in range(1, len(criteria) + 1)]
        if key not in keys:
            return "no_criterion", {}
        if state == "stale":
            return "stale", {}
        if state in PAST_REVIEW:
            return "past_review", {}
        # The set the review view shows: the latest one that is not discarded.
        latest = conn.execute(
            "SELECT id, status FROM grading.draft_set WHERE version_id = %s "
            "AND status <> 'discarded' ORDER BY created_at DESC LIMIT 1",
            (version_id,),
        ).fetchone()
        if latest is None or latest[1] != "ok":
            return "no_draft", {}
        draft_set = latest[0]
        if decision.draft_set is not None and decision.draft_set != draft_set:
            return "draft_changed", {}
        draft = conn.execute(
            "SELECT score, feedback FROM grading.draft WHERE draft_set_id = %s AND criterion_key = %s",
            (draft_set, key),
        ).fetchone()
        if draft is None:
            return "no_draft", {}
        heads = _heads(conn, draft_set)
        mine = heads.get(key, [])
        if len(mine) > 1:  # two latest events cannot be resolved: never guess
            return "conflict", {}
        head = mine[0] if mine else None
        if decision.based_on != (head[0] if head else None):
            return "conflict", {}
        approved = head is not None and head[1] in APPROVED
        current = head[2] if approved and head is not None else _values(*draft)
        action = decision.action
        if action == "approve":
            if approved:
                return "unchanged", {}
            if current["score"] is None:
                return "no_score", {}
            before, after = current, current
        elif action == "edit":
            points = Decimal(str(criteria[int(key) - 1]["points"]))
            if decision.score is None or not 0 <= decision.score <= points:
                return "bad_score", {}
            before, after = current, _values(decision.score, decision.feedback)
        elif action == "reject":
            if head is not None and head[1] == "reject":
                return "unchanged", {}
            before, after = current, {}
        else:  # revoke
            if not approved:
                return "nothing_to_revoke", {}
            before, after = current, {}
        event = conn.execute(
            "INSERT INTO grading.approval (version_id, draft_set_id, criterion_key, action, "
            "based_on_event_id, approver_sub, before, after) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb) RETURNING id",
            (
                version_id,
                draft_set,
                key,
                action,
                decision.based_on,
                who.sub,
                json.dumps(before),
                json.dumps(after),
            ),
        ).fetchone()[0]
        heads[key] = [(event, action, after)]
        new_state = _state_after(state, keys, heads)
        if new_state != state:
            conn.execute(
                "UPDATE grading.submission_version SET state = %s WHERE id = %s",
                (new_state, version_id),
            )
        record(
            conn,
            AuditEntry(
                module="grading",
                actor=who.sub,
                action=f"approval.{action}",
                iss=who.iss,
                lti_context_id=who.context_id,
                object_ids={
                    "version": str(version_id),
                    "draft_set": str(draft_set),
                    "criterion": key,
                    "event": str(event),
                    "site": course.site_id,
                    "course": course.moodle_course_id,
                },
            ),
        )
    return "saved", {
        "version": str(version_id),
        "criterion": key,
        "event": str(event),
        "action": action,
        "state": new_state,
    }


def _heads(
    conn: Any, draft_set: uuid.UUID
) -> dict[str, list[tuple[uuid.UUID, str, dict[str, Any]]]]:
    """Per criterion, the events no later event is based on (one, unless something went wrong)."""
    heads: dict[str, list[tuple[uuid.UUID, str, dict[str, Any]]]] = {}
    for event, key, action, after in conn.execute(
        "SELECT a.id, a.criterion_key, a.action, a.after FROM grading.approval a "
        "WHERE a.draft_set_id = %s AND NOT EXISTS (SELECT 1 FROM grading.approval b "
        "WHERE b.based_on_event_id = a.id)",
        (draft_set,),
    ).fetchall():
        heads.setdefault(key, []).append((event, action, dict(after)))
    return heads


def _state_after(
    state: str,
    keys: list[str],
    heads: dict[str, list[tuple[uuid.UUID, str, dict[str, Any]]]],
) -> str:
    """`approved` once every criterion's latest event is an approval; back to `drafted` if not."""
    every = all(len(heads.get(k, [])) == 1 and heads[k][0][1] in APPROVED for k in keys)
    if every:
        return "approved"
    return "drafted" if state == "approved" else state


@dataclass(frozen=True)
class PostgresDecisions:
    url: str
    timeout_seconds: float

    def decide(
        self, access: CourseAccess, version: uuid.UUID, key: str, decision: Decision
    ) -> tuple[str, dict[str, Any]]:
        import psycopg  # only a service with a database needs the driver

        ms = max(1, math.ceil(self.timeout_seconds * 1000))
        try:
            with psycopg.connect(
                self.url,
                autocommit=True,
                connect_timeout=max(1, math.ceil(self.timeout_seconds)),
                options=f"-c statement_timeout={ms}",
            ) as conn:
                try:
                    return decide(conn, access, version, key, decision)
                except psycopg.errors.UniqueViolation:
                    # Another mentor saved an event on the same prior one first.
                    return "conflict", {}
        except Exception as error:  # noqa: BLE001 - driver and audit text can hold sensitive data
            _down(f"approval.{decision.action}", error)


def _down(action: str, error: Exception) -> NoReturn:
    log.warning(
        "decision unavailable",
        extra={"action": action, "error_type": type(error).__name__},
    )
    raise DecisionsDown() from None


def _uuid_or_none(value: Any) -> uuid.UUID | None:
    """A UUID string, or None for null or absent; anything else raises ValueError."""
    if value is None:
        return None
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError
    return uuid.UUID(value)


def parse(action: str, raw: bytes) -> Decision:
    """The body as a `Decision`, or `AccessRefused` with a code that never repeats what was sent."""
    if len(raw) > BODY_MAX_BYTES:
        raise refused(400, "bad_decision")
    try:
        body = json.loads(raw or b"{}")
        if not isinstance(body, dict):
            raise ValueError
        based_on = _uuid_or_none(body.get("based_on_event_id"))
        draft_set = _uuid_or_none(body.get("draft_set"))
    except ValueError:  # json.JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise refused(400, "bad_decision") from None
    if action != "edit":
        return Decision(action, based_on, draft_set)
    score = body.get("score")
    # A JSON true is an int in Python; it is not a score.
    if isinstance(score, bool) or not isinstance(score, int | float):
        raise refused(400, "bad_score")
    value = Decimal(str(score))
    if not value.is_finite():
        raise refused(400, "bad_score")
    feedback = body.get("feedback")
    if not isinstance(feedback, str) or len(feedback) > FEEDBACK_MAX_CHARS:
        raise refused(400, "bad_feedback")
    return Decision(action, based_on, draft_set, value, feedback)


def add_decision_routes(app: FastAPI, decisions: Decisions | None) -> None:
    access, csrf = app.state.require_course_access, app.state.require_csrf

    def store() -> Decisions:
        if decisions is None:
            raise refused(503, "database_not_configured")
        return decisions

    async def handle(
        action: str, version: str, key: str, request: Request, checked: CourseAccess
    ) -> Any:
        try:
            version_id = uuid.UUID(version)
        except ValueError:
            raise refused(404, "submission_not_found") from None
        decision = parse(action, await request.body())
        try:
            # The database call blocks: off the event loop, like FastAPI's own sync routes.
            outcome, body = await run_in_threadpool(
                store().decide, checked, version_id, key, decision
            )
        except DecisionsDown:
            raise refused(503, "database_unavailable") from None
        if outcome != "saved":
            status, code = REFUSALS[outcome]
            raise refused(status, code)
        return JSONResponse(body, headers={"Cache-Control": "no-store"})

    base = "/api/courses/{course}/submissions/{version}/criteria/{key}"

    @app.post(f"{base}/approve", dependencies=[Depends(csrf)])
    async def approve(
        version: str,
        key: str,
        request: Request,
        checked: CourseAccess = Depends(access),
    ) -> Any:
        return await handle("approve", version, key, request, checked)

    @app.post(f"{base}/edit", dependencies=[Depends(csrf)])
    async def edit(
        version: str,
        key: str,
        request: Request,
        checked: CourseAccess = Depends(access),
    ) -> Any:
        return await handle("edit", version, key, request, checked)

    @app.post(f"{base}/reject", dependencies=[Depends(csrf)])
    async def reject(
        version: str,
        key: str,
        request: Request,
        checked: CourseAccess = Depends(access),
    ) -> Any:
        return await handle("reject", version, key, request, checked)

    @app.post(f"{base}/revoke", dependencies=[Depends(csrf)])
    async def revoke(
        version: str,
        key: str,
        request: Request,
        checked: CourseAccess = Depends(access),
    ) -> Any:
        return await handle("revoke", version, key, request, checked)
