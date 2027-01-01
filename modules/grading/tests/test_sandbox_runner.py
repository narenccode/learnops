"""The sandbox worker's lifecycle and result rules (FR-G-02; design 9.2.2, 9.2.5), with a fake runtime.

Fictional jobs only. Nothing runs a container; the Docker runner has its own tests.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import uuid
from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from grading.check_config import parse_check_config
from grading.jobs.check_job import plan_checks
from grading.sandbox.backend import ExecResult
from grading.sandbox.database import Claim
from grading.sandbox.runner import _Job, REQUIRES_PROBE, Settings, run_once

CHECKS = [
    {"key": "1.1", "name": "repo_clone", "arg": None},
    {"key": "1.2", "name": "repo_file", "arg": "a.py"},
    {"key": "1.3", "name": "readme_sections", "arg": "Setup, Use"},
    {"key": "1.4", "name": "word_count", "arg": "200"},
    {
        "key": "1.5",
        "name": "command",
        "arg": "tests",
        "argv": ["python", "-m", "pytest"],
        "timeout_s": 60,
    },
    {
        "key": "1.6",
        "name": "command",
        "arg": "lint",
        "argv": ["python", "lint.py"],
        "timeout_s": 60,
    },
]
PAYLOAD = {
    "check_run": "r",
    "repo_url": "https://git.example.test/a/b",
    "checks": CHECKS,
    "image": "python312",
    "limits": {},
    "starter_hashes": [],
    "word_count": 250,
}
HELPER_OUTPUT = json.dumps(
    {
        "checks": [
            {"check": "repo_file:a.py", "result": "pass"},
            {
                "check": "readme_sections:Setup, Use",
                "result": "fail",
                "missing": ["Use"],
            },
        ],
        "readme_excerpt": {
            "text": "# Setup\nmail learner@example.test",
            "truncated": False,
        },
    }
)
SETTINGS = Settings(images={"python312": "img@sha256:" + "a" * 64})


class FakeDatabase:
    def __init__(
        self, payload: dict[str, Any] | None = PAYLOAD, lease_s: int = 120
    ) -> None:
        self.claimed = (
            None if payload is None else Claim("job", "token", payload, lease_s)
        )
        self.submitted: tuple[list[dict[str, Any]], str, Any, Any] | None = None
        self.extends = True

    def claim(self) -> Claim | None:
        return self.claimed

    def extend(self, claim: Claim) -> bool:
        return self.extends

    def submit(
        self, claim: Claim, results: Any, outcome: str, readme: Any, prints: Any
    ) -> str:
        self.submitted = results, outcome, readme, prints
        return "ok"


class FakeBackend:
    def __init__(self, **changes: Any) -> None:
        self.calls: list[str] = []
        self.commands: list[ExecResult] = [
            ExecResult(0, "2 passed"),
            ExecResult(1, "1 error"),
        ]
        self.cloned = ExecResult(0, '{"ok": true}')
        self.removed = self.alone = self.no_network = self.destroyed = True
        self.wait = 0.0
        self.full: bool | None = False
        self.__dict__.update(changes)

    def create_volume(self, job_id: str) -> None:
        self.calls.append("volume")

    def clone(self, job_id: str, url: str, *, timeout_s: float) -> ExecResult:
        self.calls.append("clone")
        time.sleep(self.wait)
        return self.cloned

    def remove_preparation(self, job_id: str) -> bool:
        self.calls.append("remove_preparation")
        return self.removed

    def create_execution(self, job_id: str, image: str) -> None:
        self.calls.append("execution")

    def isolated(self, job_id: str) -> bool:
        self.calls.append("isolated")
        return self.no_network

    def run(
        self, job_id: str, argv: Sequence[str], *, timeout_s: float, data: bool = False
    ) -> ExecResult:
        if "grading.sandbox.file_check_helper" in argv:
            self.calls.append("helper")
            return ExecResult(1, HELPER_OUTPUT)
        if "grading.sandbox.fingerprint_helper" in argv:
            self.calls.append("fingerprint")
            return ExecResult(1, "not json")
        self.calls.append("command")
        return self.commands.pop(0)

    def kill_processes(self, job_id: str) -> bool:
        self.calls.append("kill")
        return self.alone

    def volume_full(self, job_id: str) -> bool | None:
        assert self.calls[-2:] == ["kill", "isolated"]  # after nothing can still write
        return self.full

    def destroy(self, job_id: str) -> bool:
        self.calls.append("destroy")
        return self.destroyed


def _run(
    backend: FakeBackend, database: FakeDatabase | None = None
) -> dict[str, tuple[str, Any]]:
    database = database or FakeDatabase()
    assert run_once(database, backend, SETTINGS) == "ok"  # type: ignore[arg-type]
    assert database.submitted
    return {
        r["key"]: (r["result"], r.get("reason_code")) for r in database.submitted[0]
    }


def test_a_job_runs_in_order_and_only_what_passed_counts_as_a_pass() -> None:
    backend, database = FakeBackend(), FakeDatabase()
    results = _run(backend, database)

    assert results == {
        "1.1": ("pass", None),
        "1.2": ("pass", None),
        "1.3": ("fail", "sections_missing"),
        "1.4": ("pass", None),
        "1.5": ("pass", None),
        "1.6": ("fail", "exit_nonzero"),
    }
    assert backend.calls == [
        "volume",
        "clone",
        "remove_preparation",
        "execution",
        "isolated",
        "helper",
        "fingerprint",
        "isolated",
        "command",
        "kill",
        "isolated",
        "command",
        "kill",
        "isolated",
        "destroy",
    ]
    assert database.submitted
    readme = database.submitted[2]
    assert "learner@example.test" not in readme["text"]
    assert database.submitted[3]["status"] == "not_checked"


def test_nothing_due_touches_nothing() -> None:
    backend = FakeBackend()
    assert run_once(FakeDatabase(None), backend, SETTINGS) is None  # type: ignore[arg-type]
    assert backend.calls == []


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        (
            {"cloned": ExecResult(1, '{"ok": false, "reason": "host_not_allowed"}')},
            "host_not_allowed",
        ),
        ({"cloned": ExecResult(1, "not json")}, "clone_failed"),
        ({"cloned": ExecResult(137, timed_out=True)}, "clone_timeout"),
        ({"removed": False}, "preparation_not_removed"),
        ({"no_network": False}, "sandbox_isolation_failed"),
    ],
)
def test_a_failed_step_runs_no_learner_code_and_still_cleans_up(
    changes: dict[str, Any], reason: str
) -> None:
    backend = FakeBackend(**changes)
    results = _run(backend)

    assert results["1.5"] == ("error", reason)
    assert "command" not in backend.calls
    assert backend.calls[-1] == "destroy"


@pytest.mark.parametrize(
    ("done", "reason"),
    [
        (ExecResult(0, timed_out=True), "check_timeout"),
        (ExecResult(0, out_of_memory=True), "memory_limit"),
        (ExecResult(0, pids_limit=True), "pids_limit"),
        (ExecResult(0, disk_full=True), "disk_limit"),
        (ExecResult(0, limits_unknown=True), "limits_unknown"),
    ],
)
def test_a_limit_beats_exit_code_zero(done: ExecResult, reason: str) -> None:
    assert _run(FakeBackend(commands=[done, ExecResult(0)]))["1.5"] == ("error", reason)


def test_a_process_that_survives_stops_the_later_commands() -> None:
    results = _run(FakeBackend(alone=False))
    assert results["1.5"] == ("pass", None) and results["1.6"] == (
        "error",
        "processes_left",
    )


def test_an_unknown_image_or_check_is_an_error_not_a_pass() -> None:
    checks = [*CHECKS, {"key": "1.7", "name": "http_ok", "arg": "demo_url"}]
    results = _run(FakeBackend(), FakeDatabase({**PAYLOAD, "checks": checks}))
    assert results["1.7"] == ("error", "unknown_check")

    backend = FakeBackend()
    results = _run(backend, FakeDatabase({**PAYLOAD, "image": "other"}))
    assert (
        results["1.2"] == ("error", "image_not_allowed")
        and "execution" not in backend.calls
    )


def test_the_payload_the_tools_host_builds_is_the_one_the_worker_reads() -> None:
    config = parse_check_config(
        "schema: learnops.checks/v1\nimage: python312\n"
        "commands:\n  tests:\n    argv: [python, -m, pytest]\n    timeout_s: 60\n"
        "limits:\n  total_timeout_s: 500\n"
    )
    plan = plan_checks(
        [("1.1", "word_count", "200"), ("1.2", "command", "tests")],
        config,
        check_run=uuid.uuid4(),
        repo_url="https://git.example.test/a/b",
        repo_reason=None,
        word_count=250,
    )
    assert plan and plan.payload

    results = _run(FakeBackend(), FakeDatabase(json.loads(json.dumps(plan.payload))))

    assert results == {"1.1": ("pass", None), "1.2": ("pass", None)}


def test_a_course_limit_shortens_the_total_time() -> None:
    ticks = iter([0.0, 1, 2, 3, 40])
    database = FakeDatabase({**PAYLOAD, "limits": {"total_timeout_s": 30}})
    assert (
        run_once(database, FakeBackend(), SETTINGS, lambda: next(ticks, 50.0)) == "ok"
    )  # type: ignore[arg-type]
    assert database.submitted
    assert database.submitted[0][-1]["reason_code"] == "sandbox_timeout"


def test_the_total_time_stops_the_remaining_commands() -> None:
    ticks = iter([0.0, 1, 2, 3, 500, 800, 801, 802, 803])
    database, backend = FakeDatabase(), FakeBackend()
    assert run_once(database, backend, SETTINGS, lambda: next(ticks, 900.0)) == "ok"  # type: ignore[arg-type]
    assert database.submitted
    assert database.submitted[0][-1]["reason_code"] == "sandbox_timeout"


def test_a_runtime_failure_submits_nothing_and_cleans_up() -> None:
    database, backend = FakeDatabase(), FakeBackend(commands=[])  # run() raises
    with pytest.raises(IndexError):
        run_once(database, backend, SETTINGS)  # type: ignore[arg-type]
    assert database.submitted is None and backend.calls[-1] == "destroy"


def test_isolation_lost_after_a_restart_stops_the_later_commands() -> None:
    class Changed(FakeBackend):
        def isolated(self, job_id: str) -> bool:
            return "kill" not in self.calls

    backend = Changed()
    results = _run(backend)

    assert results["1.5"] == ("pass", None)
    assert results["1.6"] == ("error", "sandbox_isolation_failed")
    assert backend.calls.count("command") == 1 and backend.calls[-1] == "destroy"


def test_an_unconfirmed_cleanup_submits_nothing() -> None:
    """The job stays claimed until its lease runs out, then it is tried again."""
    database, backend = FakeDatabase(), FakeBackend(destroyed=False)
    assert run_once(database, backend, SETTINGS) == "cleanup_failed"  # type: ignore[arg-type]
    assert database.submitted is None and backend.calls[-1] == "destroy"


def test_a_lost_lease_submits_nothing() -> None:
    database, backend = FakeDatabase(lease_s=0), FakeBackend(wait=0.2)
    database.extends = False
    assert run_once(database, backend, SETTINGS) == "lease_lost"  # type: ignore[arg-type]
    assert database.submitted is None and "command" not in backend.calls


@pytest.mark.parametrize(
    ("full", "reason"), [(True, "disk_limit"), (None, "limits_unknown")]
)
def test_a_volume_left_full_voids_a_pass_and_a_fail(
    full: bool | None, reason: str
) -> None:
    results = _run(FakeBackend(full=full))
    assert [r for r in results.values()].count(("error", reason)) == 2


def test_cut_output_is_marked_and_the_result_is_unchanged() -> None:
    database = FakeDatabase()
    long = ExecResult(0, "x" * 600 + "END", truncated=True)
    _run(FakeBackend(commands=[long, ExecResult(1, "short")]), database)
    assert database.submitted
    cut, whole = [
        r for r in database.submitted[0] if r["evidence"].endswith(("END", "short"))
    ]
    assert cut["result"] == "pass" and len(cut["evidence"]) == 500
    assert cut["evidence"].startswith("[output_truncated] ")
    assert "output_truncated" not in whole["evidence"]


def test_the_fixed_helpers_run_in_isolated_mode() -> None:
    """`-I`, so a `grading/` folder in the learner's repository cannot replace a helper."""
    seen: list[list[str]] = []

    class Recording(FakeBackend):
        def run(
            self,
            job_id: str,
            argv: Sequence[str],
            *,
            timeout_s: float,
            data: bool = False,
        ) -> ExecResult:
            seen.append(list(argv))
            assert data == any(w.startswith("grading.sandbox.") for w in argv)
            return super().run(job_id, argv, timeout_s=timeout_s)

    _run(Recording())
    helpers = [a for a in seen if any(w.startswith("grading.sandbox.") for w in a)]
    assert len(helpers) == 2 and all(a[:3] == ["python", "-I", "-m"] for a in helpers)


@pytest.mark.parametrize(
    ("flag", "reason"),
    [
        ("out_of_memory", "memory_limit"),
        ("pids_limit", "pids_limit"),
        ("disk_full", "disk_limit"),
    ],
)
def test_a_helper_that_reached_a_limit_is_not_believed(flag: str, reason: str) -> None:
    class Limited(FakeBackend):
        def run(
            self,
            job_id: str,
            argv: Sequence[str],
            *,
            timeout_s: float,
            data: bool = False,
        ) -> ExecResult:
            done = super().run(job_id, argv, timeout_s=timeout_s, data=data)
            return replace(done, **{flag: True}) if data else done

    database = FakeDatabase()
    results = _run(Limited(), database)

    assert results["1.2"] == results["1.3"] == ("error", reason)
    assert database.submitted
    assert database.submitted[2] is None
    assert database.submitted[3]["status"] == "not_checked"


class Image(FakeBackend):
    """An image that lacks what `lacking` names; `probe` is what the pre-check gives."""

    probe = ExecResult(0, '{"missing": ["python:pytest"]}')
    limits: dict[str, int] = {}
    ran: list[list[str]]

    def create_execution(self, job_id: str, image: str, **limits: int) -> None:
        self.limits = limits
        super().create_execution(job_id, image)

    def run(
        self, job_id: str, argv: Sequence[str], *, timeout_s: float, data: bool = False
    ) -> ExecResult:
        if "-c" in argv and argv[3] == REQUIRES_PROBE:
            self.calls.append("requires")
            self.wanted = list(argv[4:])
            return self.probe
        return super().run(job_id, argv, timeout_s=timeout_s, data=data)


def _needing(**changes: Any) -> dict[str, Any]:
    checks = [
        {
            "key": key,
            "name": "command",
            "arg": name,
            "argv": [name],
            "timeout_s": 10,
            "requires": needs,
        }
        for key, name, needs in (
            ("1.1", "tests", ["python:pytest", "bin:python"]),
            ("1.2", "build", ["bin:python"]),
        )
    ]
    return {**PAYLOAD, "checks": checks, **changes}


def test_a_missing_package_is_an_error_and_its_command_is_not_run() -> None:
    backend = Image(commands=[ExecResult(0, "ok")])
    results = _run(backend, FakeDatabase(_needing()))
    assert results == {
        "1.1": ("error", "dependency_missing"),
        "1.2": ("pass", None),
    }
    assert backend.wanted == ["bin:python", "python:pytest"]
    assert backend.calls.index("requires") < backend.calls.index("command")
    assert backend.calls.count("command") == 1


@pytest.mark.parametrize(
    "probe", [ExecResult(1, ""), ExecResult(0, "not json"), ExecResult(0, "{}")]
)
def test_an_unanswered_requires_check_is_never_a_fail(probe: ExecResult) -> None:
    backend = Image(commands=[], probe=probe)
    results = _run(backend, FakeDatabase(_needing()))
    assert set(results.values()) == {("error", "helper_failed")}
    assert "command" not in backend.calls


def test_a_course_memory_and_cpu_limit_reach_the_container() -> None:
    backend = Image(commands=[ExecResult(0, ""), ExecResult(0, "")])
    payload = _needing(limits={"memory_mb": 512, "cpus": 1, "total_timeout_s": 500})
    _run(backend, FakeDatabase(payload))
    assert backend.limits == {"memory_mb": 512, "cpus": 1}


def test_the_requires_probe_finds_what_is_there() -> None:
    wanted = ["bin:no-such-program", "python:pytest", "python:no-such-package"]
    done = subprocess.run(
        [sys.executable, "-I", "-c", REQUIRES_PROBE, *wanted],
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(done.stdout) == {
        "missing": ["bin:no-such-program", "python:no-such-package"]
    }


@pytest.mark.parametrize(
    ("step", "never"),
    [
        ("volume", "clone"),
        ("clone", "execution"),
        ("remove_preparation", "execution"),
        ("execution", "helper"),
        ("helper", "command"),
    ],
)
def test_a_cancelled_job_takes_no_further_step(step: str, never: str) -> None:
    """Cancelling ends the lease; the worker stops at the next step (design 9.2.7)."""
    lost = threading.Event()

    class Calls(list[str]):
        def append(self, name: str) -> None:
            super().append(name)
            if name == step:
                lost.set()

    backend = FakeBackend()
    backend.calls = Calls()
    job = _Job(backend, SETTINGS, Claim("job", "token", PAYLOAD, 120), time.monotonic)  # type: ignore[arg-type]
    job.execute(lost)
    assert step in backend.calls and never not in backend.calls
