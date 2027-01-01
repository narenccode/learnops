"""One check job from claim to submit (FR-G-02; design 9.2.2, 9.2.5).

The payload is the one `jobs/check_job.py` builds: `check_run`, `repo_url`, `image` (a key), `checks`
(a `command` check carries its own `argv` and `timeout_s`), `limits`, `starter_hashes` and `word_count`
(counted on the tools host, so no report text comes here).

Results never count as a pass unless the check ran and passed. Learner-controlled text is scrubbed and
capped before it leaves this process.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from grading.excerpts import scrub
from grading import messages
from grading.sandbox import fixed_helpers
from grading.sandbox.backend import Backend, ExecResult
from grading.sandbox.database import Claim, SandboxDatabase

LOG = logging.getLogger(__name__)
REPOSITORY = "/work/repo"
# -I: the current folder is not imported, so a learner's grading/ folder cannot replace the helper.
EVIDENCE_CHARS = 500  # the submit function refuses more
# Run in the execution container before any command: which `requires` entries the image does not have
# (design 9.2.12). It is given `bin:<program>` or `python:<package>` and imports nothing it finds.
REQUIRES_PROBE = """
import importlib.metadata, importlib.util, json, shutil, sys
missing = []
for item in sys.argv[1:]:
    kind, _, name = item.partition(":")
    if kind == "bin":
        found = shutil.which(name) is not None
    else:
        try:
            importlib.metadata.distribution(name)
            found = True
        except importlib.metadata.PackageNotFoundError:
            module = name.replace("-", "_")
            found = module.isidentifier() and importlib.util.find_spec(module) is not None
    if not found:
        missing.append(item)
print(json.dumps({"missing": missing}))
"""


@dataclass(frozen=True)
class Settings:
    images: Mapping[
        str, str
    ]  # image key -> reference pinned by digest, from the approved list
    total_timeout_s: float = 600
    clone_timeout_s: float = 120
    exec_timeout_s: float = 300
    check_timeout_s: float = 120
    readme_chars: int = 4000  # the database's default readme_max_chars
    similarity_k: int = 7
    similarity_window: int = 4


def _result(
    check: Mapping[str, Any],
    result: str,
    reason: str | None,
    evidence: str = "",
    ms: int = 0,
    mark: str = "",  # fixed wording in front of the evidence, never cut off
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "key": check["key"],
        "result": result,
        "evidence": mark
        + scrub(evidence.replace("\x00", ""))[len(mark) - EVIDENCE_CHARS :],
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


def _limit_reached(done: ExecResult) -> str | None:
    if done.out_of_memory:
        return "memory_limit"
    if done.pids_limit:
        return "pids_limit"
    return "disk_limit" if done.disk_full else None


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
        total = settings.total_timeout_s
        course = claim.payload.get("limits", {}).get("total_timeout_s")
        if course is not None:  # a course may only shorten the platform's limit
            total = min(total, course)
        self.deadline = clock() + total
        self.checks: list[dict[str, Any]] = claim.payload["checks"]
        self.results: dict[str, dict[str, Any]] = {}
        self.clone_outcome = "not_run"
        self.readme: dict[str, Any] | None = None
        self.fingerprint: dict[str, Any] | None = None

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

    def fixed_checks(self) -> None:
        """Before any command, so learner code cannot change what these see."""

        hit: dict[str, str] = {}  # helper module -> the limit its run reached

        def run(argv: Sequence[str], timeout_s: float) -> fixed_helpers.ExecResult:
            limit = min(timeout_s, self.deadline - self.clock())
            done = self.backend.run(self.claim.job_id, argv, timeout_s=limit, data=True)
            reason = _limit_reached(done)
            if reason is not None:  # whatever it printed, it is not an answer
                hit.update({word: reason for word in argv})
                return fixed_helpers.ExecResult(None, b"", done.timed_out)
            return fixed_helpers.ExecResult(
                done.exit_code, done.output.encode(), done.timed_out
            )

        outcome = fixed_helpers.run_fixed_helpers(
            run,
            [c for c in self.checks if c["name"] != "repo_clone"],
            word_count=self.claim.payload.get("word_count"),
            settings=fixed_helpers.FixedSettings(
                folder=REPOSITORY,
                k=self.settings.similarity_k,
                window=self.settings.similarity_window,
                excerpt_chars=self.settings.readme_chars,
                timeout_s=self.settings.check_timeout_s,
            ),
            starter_hashes=self.claim.payload.get("starter_hashes", []),
            clock=self.clock,
        )
        self.results.update({row["key"]: row for row in outcome.results})
        self.readme, self.fingerprint = outcome.readme, outcome.fingerprint
        reason = hit.get(fixed_helpers.FILE_HELPER)
        if reason is not None:
            for check in self.checks:
                if check["name"] in ("repo_file", "readme_sections"):
                    self.results[check["key"]] = _result(check, "error", reason)

    def required_packages(self) -> bool:
        """True when the image was asked. A command whose `requires` the image lacks ends `error` / `dependency_missing` and is not
        run: its exit code could not tell that from a failing check (design 9.2.12)."""
        needing = [
            c for c in self.checks if c["name"] == "command" and c.get("requires")
        ]
        wanted = sorted({item for c in needing for item in c["requires"]})
        if not wanted:
            return False
        limit = min(self.settings.check_timeout_s, self.deadline - self.clock())
        done = self.backend.run(
            self.claim.job_id,
            ["python", "-I", "-c", REQUIRES_PROBE, *wanted],
            timeout_s=limit,
            data=True,
        )
        missing = _json(done.output).get("missing")
        answered = (
            not done.timed_out
            and done.exit_code == 0
            and _limit_reached(done) is None
            and isinstance(missing, list)
        )
        for check in needing:
            if not answered:  # not knowing is never a plain fail
                self.results[check["key"]] = _result(check, "error", "helper_failed")
                continue
            lacking = [item for item in check["requires"] if item in missing]
            if lacking:
                self.results[check["key"]] = _result(
                    check,
                    "error",
                    "dependency_missing",
                    "missing: " + ", ".join(lacking),
                )
        return True

    def commands(self, lost: threading.Event) -> None:
        spent = 0.0
        for check in (c for c in self.checks if c["name"] == "command"):
            if check["key"] in self.results:
                continue
            if lost.is_set():
                return
            own = min(check["timeout_s"], self.settings.check_timeout_s)
            shared = min(
                self.settings.exec_timeout_s - spent, self.deadline - self.clock()
            )
            if shared <= 0:
                self.results[check["key"]] = _result(check, "error", "sandbox_timeout")
                continue
            started = self.clock()
            done = self.backend.run(
                self.claim.job_id, check["argv"], timeout_s=min(own, shared)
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
            if not self.still_isolated():
                return
            self.disk_limit(check, done, took)

    def disk_limit(
        self, check: Mapping[str, Any], done: ExecResult, took: float
    ) -> None:
        """A volume left full voids a pass or a fail (design 9.2.3). Read after the processes are
        killed, so nothing is still writing."""
        if self.results[check["key"]]["result"] == "error":
            return  # the reason already found stands
        full = self.backend.volume_full(self.claim.job_id)
        if full is False:
            return
        self.results[check["key"]] = self._command_result(
            check,
            replace(done, disk_full=bool(full), limits_unknown=full is None),
            "check_timeout",  # unused: a command that timed out is already an error
            took,
        )

    def still_isolated(self) -> bool:
        """The container may have been restarted (design 9.2.2 step 6), so look again from the host."""
        if self.backend.isolated(self.claim.job_id):
            return True
        self.stop("sandbox_isolation_failed")
        return False

    @staticmethod
    def _command_result(
        check: Mapping[str, Any], done: ExecResult, timeout_reason: str, took: float
    ) -> dict[str, Any]:
        # A limit that was hit beats the exit code: a killed program proves nothing either way.
        reached = timeout_reason if done.timed_out else _limit_reached(done)
        if reached is None and done.limits_unknown:
            reached = "limits_unknown"
        if reached is not None:
            result = "error"
        else:
            result = "pass" if done.exit_code == 0 else "fail"
        return _result(
            check,
            result,
            reached or "exit_nonzero",
            done.output,
            int(took * 1000),
            mark=messages.CHECK_OUTPUT_TRUNCATED if done.truncated else "",
        )

    def execute(self, lost: threading.Event) -> None:
        job = self.claim.job_id
        image = self.settings.images.get(str(self.claim.payload.get("image")))
        self.backend.create_volume(job)
        # `lost` is also how a cancel arrives (design 9.2.7): look before every step.
        if lost.is_set():
            return
        if not self.clone():
            return self.stop(self.clone_outcome)
        if lost.is_set():
            return
        # The network must be gone before anything else touches the work volume.
        if not self.backend.remove_preparation(job):
            return self.stop("preparation_not_removed")
        if image is None:
            return self.stop("image_not_allowed")
        if lost.is_set():
            return
        limits = self.claim.payload.get("limits", {})
        self.backend.create_execution(
            job, image, **{k: limits[k] for k in ("memory_mb", "cpus") if k in limits}
        )
        if not self.backend.isolated(job):
            return self.stop("sandbox_isolation_failed")
        if lost.is_set():
            return
        self.fixed_checks()
        if lost.is_set():
            return
        if self.still_isolated():  # a helper that timed out restarts the container
            if not self.required_packages() or self.still_isolated():
                self.commands(lost)


def run_once(
    database: SandboxDatabase,
    backend: Backend,
    settings: Settings,
    clock: Callable[[], float] = time.monotonic,
) -> str | None:
    """Take one job and finish it. None when nothing is due, else the submit function's answer,
    `lease_lost`, or `cleanup_failed` when the containers and volume are not confirmed removed.
    In the last case, as when the runtime fails (which raises), nothing is submitted and the lease
    runs out, so the job is tried again."""
    claim = database.claim()
    if claim is None:
        return None
    with _Lease(database, claim) as lease:
        job = _Job(backend, settings, claim, clock)
        removed = False
        try:
            job.execute(lease.lost)
        finally:
            removed = backend.destroy(claim.job_id)
            if not removed:
                LOG.error("container_orphaned job=%s", claim.job_id)
        if not removed:
            return "cleanup_failed"
        if lease.lost.is_set():
            return "lease_lost"
        rows = [job.results[c["key"]] for c in job.checks]
        answer = database.submit(
            claim, rows, job.clone_outcome, job.readme, job.fingerprint
        )
    LOG.info(
        "sandbox_job job=%s clone=%s submit=%s", claim.job_id, job.clone_outcome, answer
    )
    return answer
