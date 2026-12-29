"""Planning and queueing the `check` job (FR-G-02, FR-G-04; design §5.3, §4.3(c), §9.2.2).

When a version's marking table has checks that need the repository (`repo_file`, `readme_sections`,
`command`) or the report's word count, one `check` job goes to the sandbox host. This module decides what
that job carries and which checks cannot run at all, and stores those now, as `fail` or `error`, never
as a pass. It starts nothing and reads no file: the check config is passed in already parsed (the loader
is separate), and the repository link comes from the fetch step, learner-originated and held only in the
job's payload, as `demo_url` is for `http_check`.

The payload is everything the worker needs, because the sandbox host reads nothing from the tools host:
`check_run`, `repo_url`, `image`, `checks` (key, name, argument, and for `command` checks the resolved argv,
time limit and requirements), `limits`, `starter_hashes` and `word_count` (the report's word count, or
null; no report text goes to the sandbox). The idempotency key is `check:<version>:<check_run>`.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import urlsplit

from .. import messages
from ..check_config import CheckConfig
from .queue import Database, JobRequest

SANDBOX_NAMES: Final = ("repo_file", "readme_sections", "word_count", "command")
DEFAULT_IMAGE: Final = "python312"  # for a course whose table needs no `command:` check
MAX_URL_CHARS: Final = 2048
_NOT_FOUND: Final = (
    "field_missing",
    "field_repeated",
)  # the learner gave none, or two: a fail


@dataclass(frozen=True)
class NotRun:
    """A check that is stored without running, with why (never `pass`)."""

    key: str
    name: str
    arg: str | None
    result: str
    reason: str
    evidence: str


@dataclass(frozen=True)
class CheckPlan:
    payload: dict[str, Any] | None  # None when no check can go to the sandbox
    not_run: tuple[NotRun, ...]


def sandbox_checks(table: Any) -> list[tuple[str, str, str | None]]:
    """(key, name, argument) of each check the sandbox host answers; the key is
    `<criterion>.<check>`, both from 1 (the same as `http_ok_checks`)."""
    return [
        (f"{i}.{j}", check.name, check.argument)
        for i, criterion in enumerate(table.criteria, 1)
        for j, check in enumerate(criterion.checks, 1)
        if check.name in SANDBOX_NAMES
    ]


def _plain_https(url: str | None) -> bool:
    """A plain `https` link with a host and no credentials: the only kind the sandbox clones."""
    if (
        not url
        or len(url) > MAX_URL_CHARS
        or any(c.isspace() or ord(c) < 32 for c in url)
    ):
        return False
    if not url.startswith("https://"):
        return False
    try:
        parts = urlsplit(url)
        parts.port  # noqa: B018 - raises ValueError for a port that is not a number
    except ValueError:
        return False
    return bool(parts.hostname) and parts.username is None and parts.password is None


def _all(
    checks: Sequence[tuple[str, str, str | None]], result: str, reason: str, text: str
) -> tuple[NotRun, ...]:
    return tuple(NotRun(k, n, a, result, reason, text) for k, n, a in checks)


def plan_checks(
    checks: Sequence[tuple[str, str, str | None]],
    config: CheckConfig | None,
    *,
    check_run: uuid.UUID,
    repo_url: str | None,
    repo_reason: str | None,
    word_count: int | None,
) -> CheckPlan | None:
    """None when the table has no sandbox check. Otherwise the payload and the unrun checks."""
    if not checks:
        return None
    if repo_url is None:
        reason = repo_reason or "field_missing"
        result = "fail" if reason in _NOT_FOUND else "error"
        return CheckPlan(
            None,
            _all(
                checks,
                result,
                reason,
                messages.CHECK_NO_REPO_EVIDENCE.format(reason=reason),
            ),
        )
    if not _plain_https(repo_url):
        return CheckPlan(
            None,
            _all(checks, "error", "url_not_allowed", messages.CHECK_URL_NOT_ALLOWED),
        )

    listed: list[dict[str, Any]] = []
    not_run: list[NotRun] = []
    for key, name, arg in checks:
        entry: dict[str, Any] = {"key": key, "name": name, "arg": arg}
        if name == "command":
            command = config.commands.get(arg) if config and arg is not None else None
            if command is None:
                reason = "command_not_configured"
                text = messages.CHECK_COMMAND_NOT_CONFIGURED.format(
                    name=(arg or "")[:60]
                )
                if config is None:  # the other checks need no config and still run
                    reason = "course_checks_missing"
                    text = messages.CHECK_COURSE_CHECKS_MISSING
                not_run.append(NotRun(key, name, arg, "error", reason, text))
                continue
            entry |= {
                "argv": list(command.argv),
                "timeout_s": command.timeout_s,
                "requires": list(command.requires),
            }
        listed.append(entry)
    if not listed:
        return CheckPlan(None, tuple(not_run))
    payload: dict[str, Any] = {
        "check_run": str(check_run),
        "repo_url": repo_url,
        "image": config.image if config else DEFAULT_IMAGE,
        "checks": listed,
        "limits": config.limits.model_dump(exclude_none=True)
        if config and config.limits
        else {},
        "starter_hashes": list(config.starter_hashes) if config else [],
        "word_count": word_count,
    }
    return CheckPlan(payload, tuple(not_run))


def check_request(
    run_id: uuid.UUID,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
    check_run: uuid.UUID,
    payload: Mapping[str, Any],
) -> JobRequest:
    return JobRequest(
        run_id=run_id,
        type="check",
        site_id=site_id,
        moodle_course_id=course_id,
        idempotency_key=f"check:{version_id}:{check_run}",
        payload=payload,
        version_id=version_id,
    )


_INSERT: Final = (
    "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, result, "
    "reason_code, evidence, learner_originated, duration_ms) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, false, 0)"
)


def store_not_run(
    database: Database, check_run: uuid.UUID, rows: Sequence[NotRun]
) -> None:
    """One row per unrun check. The evidence is fixed wording, so `learner_originated` is false."""
    for row in rows:
        database.execute(
            _INSERT,
            (
                check_run,
                row.key,
                row.name,
                row.arg,
                row.result,
                row.reason,
                row.evidence,
            ),
        )
