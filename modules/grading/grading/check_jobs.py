"""Create the sandbox `check` job of a new submission version, and queue its draft once every check of
the run is in (FR-G-02; design 4.3c, 9.2).

Off unless `GRADING_SANDBOX_CHECKS_ENABLED=true`. The sandbox host never reads the check config: the
commands and the image key travel in the job's payload.

An unavailable sandbox never blocks a draft (design 5.3, 9.2.2): after `GRADING_SANDBOX_WAIT_S` with
no sign of a sandbox worker, a waiting check job is ended and its checks are recorded as `error`.
"""

from __future__ import annotations

import html
import logging
import os
import stat
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import messages
from .check_config import (
    MAX_BYTES,
    CheckConfig,
    CheckConfigError,
    Problem,
    parse_check_config,
)
from .jobs.draft_job import queue_draft
from .jobs.queue import Database, JobQueue, JobRequest, QueueSettings, whole_number

LOG = logging.getLogger(__name__)
SANDBOX_CHECKS = ("repo_clone", "repo_file", "readme_sections", "command", "word_count")
DEFAULT_IMAGE = "python312"  # for a course whose table needs no `command:` check
UNAVAILABLE = "sandbox_unavailable"
UNAVAILABLE_EVIDENCE = "Checks are paused: the sandbox is not available."
# name: default, lowest, highest
_SETTINGS = {"GRADING_SANDBOX_WAIT_S": (3600, 60, 86400)}


def load_wait_s(env: Mapping[str, str]) -> int:
    return whole_number("GRADING_SANDBOX_WAIT_S", env, _SETTINGS)


@dataclass(frozen=True)
class SandboxChecks:
    checks_dir: Path | None

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> SandboxChecks | None:
        if env.get("GRADING_SANDBOX_CHECKS_ENABLED", "").strip().lower() != "true":
            return None
        folder = env.get("GRADING_CHECKS_DIR", "").strip()
        return cls(Path(folder) if folder else None)

    def config(self, site_id: str, shortname: str) -> CheckConfig | None:
        """The course's check config, or None: its `command:` checks are then not configured.

        None also covers a file that cannot be used; the log then says which field to fix or what
        is wrong with the file, never a value from it (it may hold a secret pasted by mistake)."""
        name = html.unescape(shortname)
        # The name comes from Moodle: it must stay one file name inside the site's folder.
        if self.checks_dir is None or not name or set(name) & {"/", "\\", "\0"}:
            return None
        file = self.checks_dir / site_id / f"{name}.yaml"
        try:
            text = _read_plain_file(file)
            return None if text is None else parse_check_config(text)
        except CheckConfigError as problem:
            LOG.warning("check_config_unusable site=%s why=%s", site_id, problem)
        except OSError:
            LOG.warning(
                "check_config_unusable site=%s why=%s",
                site_id,
                messages.CHECK_CONFIG_UNREADABLE,
            )
        return None


def _read_plain_file(file: Path) -> str | None:
    """The text of a plain file of at most MAX_BYTES; None when there is no such file (a course
    need not have one); `CheckConfigError` for a link, a folder, a file over the limit or text that is
    not UTF-8. A link is looked at, not followed, and the size is checked before anything is read."""
    try:
        info = file.lstat()
    except (FileNotFoundError, NotADirectoryError):
        return None
    reason = None
    if not stat.S_ISREG(info.st_mode):
        reason = messages.CHECK_CONFIG_NOT_A_FILE
    elif info.st_size > MAX_BYTES:
        reason = messages.CHECK_CONFIG_FILE_TOO_LARGE.format(limit=MAX_BYTES // 1024)
    if reason is not None:
        raise CheckConfigError([Problem(messages.CHECK_CONFIG_FILE, reason)])
    flags = os.O_RDONLY | getattr(
        os, "O_NOFOLLOW", 0
    )  # also refuses a link made after the check
    with os.fdopen(os.open(file, flags), "rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    try:
        if len(data) > MAX_BYTES:
            raise CheckConfigError(
                [
                    Problem(
                        messages.CHECK_CONFIG_FILE,
                        messages.CHECK_CONFIG_FILE_TOO_LARGE.format(
                            limit=MAX_BYTES // 1024
                        ),
                    )
                ]
            )
        return data.decode("utf-8")
    except UnicodeDecodeError:
        raise CheckConfigError(
            [Problem(messages.CHECK_CONFIG_FILE, messages.CHECK_CONFIG_NOT_UTF8)]
        ) from None


def sandbox_checks(table: Any) -> list[dict[str, str | None]]:
    """The table's checks the sandbox runs, keyed `<criterion>.<check>` from 1 (as http_ok is)."""
    return [
        {"key": f"{i}.{j}", "name": check.name, "arg": check.argument}
        for i, criterion in enumerate(table.criteria, 1)
        for j, check in enumerate(criterion.checks, 1)
        if check.name in SANDBOX_CHECKS
    ]


def enqueue_check_job(
    database: Database,
    settings: QueueSettings,
    run_id: uuid.UUID,
    site_id: str,
    course_id: int,
    version_id: uuid.UUID,
    check_run: uuid.UUID,
    checks: list[dict[str, str | None]],
    repo_url: str,
    report_words: int | None,
    config: CheckConfig | None,
) -> None:
    asked = {c["arg"] for c in checks if c["name"] == "command"}
    commands = {
        name: {"argv": list(command.argv), "timeout_s": command.timeout_s}
        for name, command in (config.commands.items() if config else ())
        if name in asked
    }
    JobQueue(database, settings).enqueue(
        JobRequest(
            run_id=run_id,
            type="check",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=f"check:{version_id}:{check_run}",
            payload={
                "check_run": str(check_run),
                "repo_url": repo_url,
                "checks": checks,
                "image": config.image if config else DEFAULT_IMAGE,
                "commands": commands,
                "report_words": report_words,
            },
            version_id=version_id,
        )
    )


# A run with a check job, nothing of it still to do, and no draft job yet.
_WAITING = """
SELECT j.run_id, j.site_id, j.moodle_course_id, j.version_id, j.payload ->> 'check_run'
FROM grading.job AS j
WHERE j.type = 'check' AND j.status IN ('done', 'failed')
  AND NOT EXISTS (SELECT 1 FROM grading.job AS h WHERE h.type = 'http_check'
      AND h.payload ->> 'check_run' = j.payload ->> 'check_run'
      AND h.status IN ('queued', 'running'))
  AND NOT EXISTS (SELECT 1 FROM grading.job AS d WHERE d.type = 'draft'
      AND d.payload ->> 'check_run' = j.payload ->> 'check_run')
LIMIT 100
"""


# Waiting too long, and no sign of a sandbox worker in that time: none holds a live lease and none has
# ended a job. A busy sandbox with a backlog is therefore not "unavailable". The jobs this statement
# ended do not count as a sign of life.
_END_UNAVAILABLE = """
UPDATE grading.job AS j
SET status = 'failed', error_code = %(code)s, lease_owner = NULL, lease_expires_at = NULL,
    finished_at = now()
WHERE j.type = 'check'
  AND ((j.status = 'queued' AND j.created_at < now() - make_interval(secs => %(wait)s))
    OR (j.status = 'running' AND j.lease_expires_at < now() - make_interval(secs => %(wait)s)))
  AND NOT EXISTS (SELECT 1 FROM grading.job AS s WHERE s.type = 'check'
      AND ((s.status = 'running' AND s.lease_expires_at >= now())
        OR (s.status IN ('done', 'failed') AND s.error_code IS DISTINCT FROM %(code)s
            AND s.finished_at >= now() - make_interval(secs => %(wait)s))))
RETURNING j.payload
"""


def end_unavailable(database: Database, wait_s: int) -> int:
    """End the check jobs no sandbox worker is coming for, and store each check as `error`, never a
    pass. Call it inside the caller's transaction."""
    rows = database.execute(
        _END_UNAVAILABLE, {"code": UNAVAILABLE, "wait": wait_s}
    ).fetchall()
    for (payload,) in rows:
        for check in payload["checks"]:
            database.execute(
                "INSERT INTO grading.submission_check (check_run_id, check_key, check_name, "
                "check_arg, result, reason_code, evidence, learner_originated, duration_ms) "
                "VALUES (%s, %s, %s, %s, 'error', %s, %s, false, 0) "
                "ON CONFLICT (check_run_id, check_key) DO NOTHING",
                (
                    uuid.UUID(payload["check_run"]),
                    check["key"],
                    check["name"],
                    check["arg"],
                    UNAVAILABLE,
                    UNAVAILABLE_EVIDENCE,
                ),
            )
        LOG.warning("sandbox_unavailable check_run=%s", payload["check_run"])
    return len(rows)


def queue_waiting_drafts(
    database: Database, settings: QueueSettings, wait_s: int = 3600
) -> int:
    """Safe to repeat: the draft job's key is unique. A failed check job still gets a draft, whose
    sandboxed criteria then show that the checks did not run."""
    queued = 0
    with database.transaction():
        end_unavailable(database, wait_s)
        for run_id, site_id, course_id, version_id, check_run in database.execute(
            _WAITING
        ).fetchall():
            queue_draft(
                database,
                settings,
                run_id,
                site_id,
                course_id,
                version_id,
                uuid.UUID(check_run),
            )
            queued += 1
    return queued


def has_check_job(database: Database, check_run: uuid.UUID) -> bool:
    return (
        database.execute(
            "SELECT 1 FROM grading.job WHERE type = 'check' AND payload ->> 'check_run' = %s",
            (str(check_run),),
        ).fetchone()
        is not None
    )
