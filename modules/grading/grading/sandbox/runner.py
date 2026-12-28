"""One check job from claim to submit (FR-G-02; design 9.2.2, 9.2.5).

The payload is private to Grading. Beyond what the submit function reads (`check_run`, `repo_url`,
`checks`), the worker reads `image` (a key), `commands` ({name: {argv, timeout_s}}) and `report_words`
(counted on the tools host, so no report text comes here).

Results never count as a pass unless the check ran and passed. Learner-controlled text is scrubbed and
capped before it leaves this process.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from grading.excerpts import scrub
from grading.sandbox.backend import Backend, ExecResult
from grading.sandbox.database import Claim, SandboxDatabase

LOG = logging.getLogger(__name__)
REPOSITORY = "/work/repo"
# -I: the current folder is not imported, so a learner's grading/ folder cannot replace the helper.
HELPER = ("python", "-I", "-m", "grading.sandbox.file_check_helper", REPOSITORY)
FILE_CHECKS = {"repo_file": "--repo-file", "readme_sections": "--readme-sections"}
EVIDENCE_CHARS = 500  # the submit function refuses more
README_CHARS = 4000  # the database's default readme_max_chars


@dataclass(frozen=True)
class Settings:
    images: Mapping[
        str, str
    ]  # image key -> reference pinned by digest, from the approved list
    total_timeout_s: float = 600
    clone_timeout_s: float = 120
    exec_timeout_s: float = 300
    check_timeout_s: float = 120


def _result(
    check: Mapping[str, Any],
    result: str,
    reason: str | None,
    evidence: str = "",
    ms: int = 0,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "key": check["key"],
        "result": result,
        "evidence": scrub(evidence.replace("\x00", ""))[-EVIDENCE_CHARS:],
        "duration_ms": min(max(ms, 0), 9_999_999),
    }
    if result != "pass":
        row["reason_code"] = reason
    return row


def _json(text: str) -> dict[str, Any]:
    try:
        value = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


class _Lease:
    """Extends the lease while the job runs; `lost` is set when the database says it is not ours."""

    def __init__(self, database: SandboxDatabase, claim: Claim) -> None:
        self.lost = threading.Event()
        self._done = threading.Event()
        self._thread = threading.Thread(
            target=self._beat, args=(database, claim), daemon=True
        )

    def _beat(self, database: SandboxDatabase, claim: Claim) -> None:
        while not self._done.wait(claim.lease_s / 3):
            try:
                if database.extend(claim):
                    continue
            except Exception:
                LOG.warning("sandbox_lease_extend_failed job=%s", claim.job_id)
            self.lost.set()
            return

    def __enter__(self) -> _Lease:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._done.set()
        self._thread.join()


class _Job:
    def __init__(
        self,
        backend: Backend,
        settings: Settings,
        claim: Claim,
        clock: Callable[[], float],
    ) -> None:
        self.backend, self.settings, self.claim, self.clock = (
            backend,
            settings,
            claim,
            clock,
        )
        self.deadline = clock() + settings.total_timeout_s
        self.checks: list[dict[str, Any]] = claim.payload["checks"]
        self.results: dict[str, dict[str, Any]] = {}
        self.clone_outcome = "not_run"
        self.readme: dict[str, Any] | None = None

    def stop(self, reason: str) -> None:
        """Every check without a result becomes an error with this reason."""
        for check in self.checks:
            if check["key"] not in self.results:
                self.results[check["key"]] = _result(check, "error", reason)

    def clone(self) -> bool:
        limit = min(self.settings.clone_timeout_s, self.deadline - self.clock())
        done = self.backend.clone(
            self.claim.job_id, self.claim.payload["repo_url"], timeout_s=limit
        )
        answer = _json(done.output)
        if done.timed_out:
            self.clone_outcome = "clone_timeout"
        elif done.disk_full:
            self.clone_outcome = "repo_too_large"
        elif done.exit_code == 0 and answer.get("ok") is True:
            self.clone_outcome = "ok"
        else:
            reason = str(answer.get("reason"))
            known = (
                "url_not_allowed",
                "host_not_allowed",
                "repo_too_large",
                "clone_timeout",
            )
            self.clone_outcome = reason if reason in known else "clone_failed"
        ok = self.clone_outcome == "ok"
        for check in self.checks:
            if check["name"] == "repo_clone":
                self.results[check["key"]] = _result(
                    check, "pass" if ok else "fail", self.clone_outcome
                )
        return ok

    def word_count(self) -> None:
        words = self.claim.payload.get("report_words")
        for check in self.checks:
            if check["name"] != "word_count":
                continue
            wanted = str(check.get("arg"))
            if not isinstance(words, int) or not wanted.isdecimal():
                self.results[check["key"]] = _result(
                    check, "error", "report_unreadable"
                )
            else:
                self.results[check["key"]] = _result(
                    check,
                    "pass" if words >= int(wanted) else "fail",
                    "too_few_words",
                    f"{words} words",
                )

    def file_checks(self) -> None:
        """Before any command, so learner code cannot change what these see."""
        wanted = [c for c in self.checks if c["name"] in FILE_CHECKS]
        argv = list(HELPER)
        for check in wanted:
            argv.append(f"{FILE_CHECKS[check['name']]}={check.get('arg')}")
        limit = min(self.settings.check_timeout_s, self.deadline - self.clock())
        done = self.backend.run(self.claim.job_id, argv, timeout_s=limit)
        answer = _json(done.output)
        found = {
            c.get("check"): c for c in answer.get("checks", []) if isinstance(c, dict)
        }
        for check in wanted:
            one = found.get(f"{check['name']}:{check.get('arg')}")
            if (
                done.timed_out
                or one is None
                or one.get("result") not in ("pass", "fail", "error")
            ):
                reason = "check_timeout" if done.timed_out else "helper_failed"
                self.results[check["key"]] = _result(check, "error", reason)
                continue
            missing = ", ".join(str(m) for m in one.get("missing") or [])
            default = "sections_missing" if missing else "file_missing"
            self.results[check["key"]] = _result(
                check,
                one["result"],
                one.get("reason") or default,
                f"missing: {missing}" if missing else "",
            )
        excerpt = answer.get("readme_excerpt")
        if isinstance(excerpt, dict) and isinstance(excerpt.get("text"), str):
            text = scrub(excerpt["text"].replace("\x00", ""))
            self.readme = {
                "text": text[:README_CHARS],
                "truncated": bool(excerpt.get("truncated")) or len(text) > README_CHARS,
            }

    def commands(self, lost: threading.Event) -> None:
        spent = 0.0
        for check in (c for c in self.checks if c["name"] == "command"):
            if lost.is_set():
                return
            command = self.claim.payload.get("commands", {}).get(check.get("arg"))
            if command is None:
                self.results[check["key"]] = _result(
                    check, "error", "command_not_configured"
                )
                continue
            own = min(command["timeout_s"], self.settings.check_timeout_s)
            shared = min(
                self.settings.exec_timeout_s - spent, self.deadline - self.clock()
            )
            if shared <= 0:
                self.results[check["key"]] = _result(check, "error", "sandbox_timeout")
                continue
            started = self.clock()
            done = self.backend.run(
                self.claim.job_id, command["argv"], timeout_s=min(own, shared)
            )
            took = self.clock() - started
            spent += took
            self.results[check["key"]] = self._command_result(
                check,
                done,
                "check_timeout" if own <= shared else "sandbox_timeout",
                took,
            )
            if not self.backend.kill_processes(self.claim.job_id):
                self.stop("processes_left")
                return

    @staticmethod
    def _command_result(
        check: Mapping[str, Any], done: ExecResult, timeout_reason: str, took: float
    ) -> dict[str, Any]:
        # A limit that was hit beats the exit code: a killed program proves nothing either way.
        for hit, reason in (
            (done.timed_out, timeout_reason),
            (done.out_of_memory, "memory_limit"),
            (done.pids_limit, "pids_limit"),
            (done.disk_full, "disk_limit"),
        ):
            if hit:
                return _result(check, "error", reason, done.output, int(took * 1000))
        result = "pass" if done.exit_code == 0 else "fail"
        return _result(check, result, "exit_nonzero", done.output, int(took * 1000))

    def execute(self, lost: threading.Event) -> None:
        job = self.claim.job_id
        image = self.settings.images.get(str(self.claim.payload.get("image")))
        self.backend.create_volume(job)
        if not self.clone():
            return self.stop(self.clone_outcome)
        # The network must be gone before anything else touches the work volume.
        if not self.backend.remove_preparation(job):
            return self.stop("preparation_not_removed")
        self.word_count()
        if image is None:
            return self.stop("image_not_allowed")
        self.backend.create_execution(job, image)
        if not self.backend.isolated(job):
            return self.stop("sandbox_isolation_failed")
        self.file_checks()
        self.commands(lost)
        self.stop("unsupported_check")


def run_once(
    database: SandboxDatabase,
    backend: Backend,
    settings: Settings,
    clock: Callable[[], float] = time.monotonic,
) -> str | None:
    """Take one job and finish it. None when nothing is due, else the submit function's answer,
    or `lease_lost`. A runtime failure raises: nothing is submitted and the lease runs out, so the
    job is tried again."""
    claim = database.claim()
    if claim is None:
        return None
    with _Lease(database, claim) as lease:
        job = _Job(backend, settings, claim, clock)
        try:
            job.execute(lease.lost)
        finally:
            if not backend.destroy(claim.job_id):
                LOG.error("container_orphaned job=%s", claim.job_id)
        if lease.lost.is_set():
            return "lease_lost"
        rows = [job.results[c["key"]] for c in job.checks]
        answer = database.submit(claim, rows, job.clone_outcome, job.readme)
    LOG.info(
        "sandbox_job job=%s clone=%s submit=%s", claim.job_id, job.clone_outcome, answer
    )
    return answer
