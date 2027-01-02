"""The `draft` job (FR-G-03; design §4.3d, §5.3, §9.5; §13 row 20): one model call per version.

A draft is queued when a version's checks have their results: at once when its table has no
`http_ok` check or the learner gave no demo link, otherwise when the `http_check` job has stored
its result (`queue_draft`, in the same transaction). The job then:
1. skips a version that is `stale`, and one that already has a draft set for this check run; any
   other version not `fetched` or `checked`, and a check run of another version, fail the job;
2. decides which criteria can be drafted. A criterion is left out of the model call and stored
   `unavailable` when one of its checks has no result yet (`checks_not_run`: the sandbox checks are
   not built; the owner's decision, 18 Dec), or when it is judgement only and there is no excerpt
   to judge (`no_evidence`). Nothing is guessed;
3. builds the identity-free `GradeDraftInputV1` (no learner, no Moodle ids) and makes one
   `run_grade_draft` call through `libs/model_interface`; the library makes its one retry for
   invalid JSON and logs every attempt to `shared.model_calls`;
4. stores one `draft_set` and one `draft` per criterion. Code-side validation decides each
   criterion: `ok`, `flagged` (the model asked for the mentor, a check failed or errored, an
   excerpt it was given was cut, or it is judgement only: "judgement, not checked", §9.5), or
   `unavailable` with the reason as its flag.

The lease (review on #485): the job's lease is checked right before the model call and again,
with the job's and the version's rows locked, in the transaction that stores the draft; a job that
lost it stores nothing. The runner stops extending the lease after `DRAFT_MAX_RUN_S`.

Excerpts go to judgement-only criteria (proposed): a criterion with checks is judged on them, so the
report is not repeated for every criterion. Nothing from inputs, prompts or model output is logged.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final, Literal, cast

import model_interface as model
from model_interface.prompts import load_prompt

from ..draft_schemas import (
    GradeDraftCheckInput,
    GradeDraftCriterionInput,
    GradeDraftExcerptInput,
    GradeDraftInputV1,
)
from ..draft_task import PROMPT_DIR, TASK_NAME, DraftOutputInvalid, run_grade_draft
from .queue import Database, Job, JobQueue, JobRequest, QueueSettings, still_held
from .runner import Failed, Handler, JobContext, Retry

# Proposed: one model call, its one retry, and the stores around them. The worker gives it to the
# runner as `max_run_s`; it covers the library's two attempts at the transport's 120 s timeout.
DRAFT_MAX_RUN_S: Final = 300.0
DRAFTABLE: Final = ("fetched", "checked")
CHECKS_NOT_RUN: Final = "checks_not_run"
NO_EVIDENCE: Final = "no_evidence"
TRUNCATED: Final = "excerpt_truncated"
JUDGEMENT: Final = "judgement_not_checked"


def current_prompt_version() -> str:
    """The prompt the next draft uses, as `result.meta` logs it (for example grade_draft/v1)."""
    return load_prompt(TASK_NAME, PROMPT_DIR).prompt_version


def queue_draft(
    database: Database,
    settings: QueueSettings,
    run_id: uuid.UUID,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
    check_run: uuid.UUID | None,
) -> Job:
    """Queue the version's draft once (design §5.3 key); call it inside the caller's transaction.
    Returns the job, or the one already queued with the same key."""
    version = current_prompt_version()
    return JobQueue(database, settings).enqueue(
        JobRequest(
            run_id=run_id,
            type="draft",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=f"draft:{version_id}:{check_run or 'none'}:{version}",
            payload={"check_run": None if check_run is None else str(check_run)},
            version_id=version_id,
        )
    )


@dataclass(frozen=True)
class Excerpt:
    id: str
    source: Literal["readme", "report"]
    text: str
    truncated: bool


@dataclass(frozen=True)
class Plan:
    """What one version's draft is made of."""

    task_input: GradeDraftInputV1 | None  # None when no criterion can be drafted
    left_out: Mapping[str, str]  # criterion key -> reason it is stored unavailable
    keys: tuple[str, ...]  # every criterion, in table order
    truncated: frozenset[str]  # criteria that were given a cut excerpt
    judgement: frozenset[str]  # judgement-only criteria


def plan_draft(
    idnumber: str,
    parsed: Mapping[str, Any],
    results: Mapping[str, Mapping[str, Any]],
    excerpts: Sequence[Excerpt],
) -> Plan:
    """The model input and the criteria left out of it. `results` maps a check key ("1.1") to its
    stored result; criterion keys are their numbers in the table, from 1."""
    criteria: list[GradeDraftCriterionInput] = []
    left_out: dict[str, str] = {}
    keys: list[str] = []
    truncated: set[str] = set()
    judgement: set[str] = set()
    for i, criterion in enumerate(parsed["criteria"], 1):
        key = str(i)
        keys.append(key)
        checks = criterion["checks"]
        check_keys = [f"{i}.{j}" for j in range(1, len(checks) + 1)]
        if any(k not in results for k in check_keys):
            left_out[key] = CHECKS_NOT_RUN
            continue
        given = [] if checks else list(excerpts)
        if not checks:
            judgement.add(key)
            if not given:
                left_out[key] = NO_EVIDENCE
                continue
        if any(e.truncated for e in given):
            truncated.add(key)
        criteria.append(
            GradeDraftCriterionInput(
                key=key,
                name=str(criterion["name"]),
                points_max=int(criterion["points"]),
                full_marks_when=str(criterion["full_marks_when"]),
                judgement_only=not checks,
                checks=[
                    GradeDraftCheckInput(
                        check_id=k,
                        name=str(results[k]["name"]),
                        arg=results[k]["arg"],
                        result=results[k]["result"],
                        evidence=str(results[k]["evidence"]),
                    )
                    for k in check_keys
                ],
                excerpts=[
                    GradeDraftExcerptInput(
                        excerpt_id=e.id, source=e.source, text=e.text
                    )
                    for e in given
                ],
            )
        )
    task_input = (
        GradeDraftInputV1(assignment_idnumber=idnumber, criteria=criteria)
        if criteria
        else None
    )
    return Plan(
        task_input, left_out, tuple(keys), frozenset(truncated), frozenset(judgement)
    )


def _always() -> bool:
    return True


def draft_version(
    database: Database,
    version_id: uuid.UUID,
    check_run: uuid.UUID | None,
    held: Callable[[], bool] = _always,
) -> str:
    """Draft one version; returns what happened ("drafted", "unavailable", "stale",
    "already_drafted", "lease_lost"). `held` says whether the job still holds its lease."""
    row = database.execute(
        "SELECT v.state, v.assignment_idnumber, s.parsed FROM grading.submission_version v "
        "JOIN grading.marking_table_snapshot s ON s.id = v.marking_table_snapshot_id "
        "WHERE v.id = %s",
        (version_id,),
    ).fetchone()
    if row is None:
        raise Failed("version_not_found")
    state, idnumber, parsed = row
    if state == "stale":
        return "stale"  # a newer attempt replaced it: never drafted (FR-G-08)
    version = current_prompt_version()
    if database.execute(
        "SELECT 1 FROM grading.draft_set WHERE version_id = %s AND "
        "check_run_id IS NOT DISTINCT FROM %s AND prompt_version = %s",
        (version_id, check_run, version),
    ).fetchone():
        return "already_drafted"
    if state not in DRAFTABLE:
        raise Failed("version_not_draftable")
    _check_run_is_its_own(database, version_id, check_run)
    plan = plan_draft(
        str(idnumber),
        parsed,
        _results(database, check_run),
        _excerpts(database, version_id),
    )

    def store(run: Any, call_id: uuid.UUID | None, failure: str | None) -> str:
        prompt = version if run is None else run.prompt_version
        args = (version_id, check_run, prompt, run, plan, call_id, failure)
        return _store(database, held, *args)

    def unavailable(reason: str, call_id: uuid.UUID | None = None) -> str:
        return store(None, call_id, reason)

    if plan.task_input is None:
        return unavailable("no_draftable_criteria")
    if not held():
        return "lease_lost"
    try:
        run = run_grade_draft(plan.task_input)
    except model.ProviderUnavailable:
        raise Retry("model_unavailable") from None
    except model.CallLoggerMissing:
        raise Failed("model_log_missing") from None
    except DraftOutputInvalid as error:
        # The call succeeded and was logged; only its value could not be read.
        return unavailable("model_output_invalid", error.call_id)
    except (model.InvalidOutput, model.InvalidMeta):
        # The library gave up after its attempts, so no result names a row: model_call_id stays
        # empty. The failed attempts are still in shared.model_calls (design §5.2).
        return unavailable("model_output_invalid")
    except model.InvalidInput:
        return unavailable("model_input_invalid")
    except model.BudgetExceeded:
        # The spend cap is used up (design section 10): trying again changes nothing.
        raise Failed("budget_exceeded") from None
    except model.UnreconciledSpend:
        # Attempts of unknown cost wait for the owner's reconciliation, so the job is tried again.
        raise Retry("spend_unreconciled") from None
    except model.CostCeilingUnknown:
        # No prices are set for the hosted model: a settings problem, not a transient one.
        raise Failed("cost_ceiling_unknown") from None
    except model.ModelError:
        # The call could not be logged (shared.model_calls) or the spend could not be read: its
        # result is not used.
        raise Retry("model_log_unavailable") from None
    return store(run, run.call_id, None)


def _check_run_is_its_own(
    database: Database, version_id: uuid.UUID, check_run: uuid.UUID | None
) -> None:
    """Another version's check results are never sent as this one's (review on #485)."""
    if check_run is None:
        return
    owner = database.execute(
        "SELECT version_id FROM grading.check_run WHERE id = %s", (check_run,)
    ).fetchone()
    if owner is None:
        raise Failed("check_run_not_found")
    if owner[0] != version_id:
        raise Failed("check_run_mismatch")


def _results(
    database: Database, check_run: uuid.UUID | None
) -> dict[str, dict[str, Any]]:
    if check_run is None:
        return {}
    rows = database.execute(
        "SELECT check_key, check_name, check_arg, result, evidence FROM grading.submission_check "
        "WHERE check_run_id = %s",
        (check_run,),
    ).fetchall()
    return {
        key: {"name": name, "arg": arg, "result": result, "evidence": evidence}
        for key, name, arg, result, evidence in rows
    }


def _excerpts(database: Database, version_id: uuid.UUID) -> list[Excerpt]:
    rows = database.execute(
        "SELECT source, text, truncated FROM grading.submission_excerpt "
        "WHERE version_id = %s AND expires_at > now() ORDER BY source",
        (version_id,),
    ).fetchall()
    return [
        Excerpt(
            f"excerpt:{source}",
            cast(Literal["readme", "report"], source),
            text,
            truncated,
        )
        for source, text, truncated in rows
    ]


def _store(
    database: Database,
    held: Callable[[], bool],
    version_id: uuid.UUID,
    check_run: uuid.UUID | None,
    version: str,
    run: Any,
    plan: Plan,
    call_id: uuid.UUID | None,
    failure: str | None,
) -> str:
    """One draft set and a draft per criterion, in one transaction."""
    drafted = {c.key: c for c in run.validation.criteria} if run is not None else {}
    evidence = (
        {c.key: c.evidence for c in run.response.criteria} if run is not None else {}
    )
    with database.transaction():
        # After the model call: the lease and the version's state again, their rows locked.
        if not held():
            return "lease_lost"
        locked = database.execute(
            "SELECT state FROM grading.submission_version WHERE id = %s FOR UPDATE",
            (version_id,),
        ).fetchone()
        if locked[0] == "stale":
            return "stale"
        if locked[0] not in DRAFTABLE:
            raise Failed("version_not_draftable")
        draft_set = database.execute(
            "INSERT INTO grading.draft_set (version_id, check_run_id, model_call_id, "
            "prompt_version, status, reason_code) VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
            (
                version_id,
                check_run,
                call_id,
                version,
                "ok" if failure is None else "unavailable",
                failure,
            ),
        ).fetchone()[0]
        for key in plan.keys:
            criterion = drafted.get(key)
            if criterion is None or criterion.status == "unavailable":
                reason = plan.left_out.get(key) or (
                    criterion.reason_code if criterion else failure
                )
                _insert(
                    database,
                    draft_set,
                    key,
                    None,
                    [],
                    "",
                    "unavailable",
                    [reason or "unavailable"],
                )
                continue
            flags = list(criterion.flags)
            if key in plan.truncated:
                flags.append(TRUNCATED)
            if key in plan.judgement:
                flags.append(JUDGEMENT)
            status = "flagged" if flags or criterion.needs_mentor_attention else "ok"
            items = [e.model_dump(exclude_none=True) for e in evidence[key]]
            _insert(
                database,
                draft_set,
                key,
                criterion.score,
                items,
                criterion.feedback or "",
                status,
                flags,
            )
        if failure is None:
            database.execute(
                "UPDATE grading.submission_version SET state = 'drafted' WHERE id = %s "
                "AND state IN ('fetched', 'checked')",
                (version_id,),
            )
    return "drafted" if failure is None else "unavailable"


def _insert(
    database: Database,
    draft_set: uuid.UUID,
    key: str,
    score: float | None,
    evidence: list[dict[str, Any]],
    feedback: str,
    status: str,
    flags: list[str],
) -> None:
    database.execute(
        "INSERT INTO grading.draft (draft_set_id, criterion_key, score, evidence, feedback, status, "
        "flags) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s::jsonb)",
        (
            draft_set,
            key,
            score,
            json.dumps(evidence),
            feedback,
            status,
            json.dumps(flags),
        ),
    )


def draft_handler(connect: Callable[[], Any]) -> Handler:
    """The runner's handler for `draft` jobs: its own database connection per job."""

    def handle(context: JobContext) -> None:
        job: Job = context.job
        if job.version_id is None:
            raise Failed("bad_payload")
        raw = job.payload.get("check_run")
        try:
            check_run = None if raw is None else uuid.UUID(str(raw))
        except ValueError:
            raise Failed("bad_payload") from None
        database = connect()

        def held() -> bool:
            if context.lease_lost.is_set():
                return False
            return still_held(database, job, lock=True)

        try:
            draft_version(database, job.version_id, check_run, held)
        finally:
            close = getattr(database, "close", None)
            if close is not None:
                close()

    return handle
