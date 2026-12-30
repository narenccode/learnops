"""The `check` job's payload and its queueing (FR-G-02, FR-G-04; design 5.3, 4.3(c), 9.2.2).

Pure: nothing here reaches a database, the queue's own tests do. The payload is what the sandbox host reads
when it claims the job, so it carries everything the worker needs and nothing from the tools host's files.
Test data only.
"""

from __future__ import annotations

import json
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from grading.check_config import CheckConfig, parse_check_config
from grading.jobs.check_job import (
    NotRun,
    check_request,
    plan_checks,
    sandbox_checks,
    store_not_run,
)

RUN, VERSION = uuid.UUID(int=5), uuid.UUID(int=6)
SHA = "ab" * 32
CONFIG_TEXT = f"""
schema: learnops.checks/v1
image: python312
commands:
  tests:
    argv: ["python", "-m", "pytest", "-q"]
    timeout_s: 120
    requires: ["bin:python"]
  lint:
    argv: ["ruff", "check", "."]
    timeout_s: 60
starter_hashes: ["{SHA}"]
limits: {{memory_mb: 512}}
"""
CONFIG: CheckConfig = parse_check_config(CONFIG_TEXT)
CHECKS = [
    ("1.1", "repo_file", "README.md"),
    ("1.2", "readme_sections", "Setup,Usage"),
    ("2.1", "word_count", "200"),
    ("3.1", "command", "tests"),
]
URL = "https://git.example.test/learner/project"


def plan(**kw: Any) -> Any:
    args: dict[str, Any] = {
        "check_run": RUN,
        "repo_url": URL,
        "repo_reason": None,
        "word_count": 250,
    }
    args.update(kw)
    return plan_checks(
        kw.pop("checks", CHECKS) if "checks" in kw else CHECKS,
        kw.pop("config", CONFIG) if "config" in kw else CONFIG,
        **{k: v for k, v in args.items() if k not in ("checks", "config")},
    )


def table(*checks: tuple[str, str | None]) -> Any:
    return SimpleNamespace(
        criteria=[
            SimpleNamespace(
                checks=[SimpleNamespace(name=n, argument=a) for n, a in checks]
            )
        ]
    )


# --- which checks go to the sandbox --------------------------------------------------------------


def test_only_the_sandbox_checks_are_taken_with_their_table_keys() -> None:
    marking = SimpleNamespace(
        criteria=[
            SimpleNamespace(
                checks=[
                    SimpleNamespace(name="repo_file", argument="a.py"),
                    SimpleNamespace(name="http_ok", argument="demo_url"),
                ]
            ),
            SimpleNamespace(
                checks=[
                    SimpleNamespace(name="command", argument="tests"),
                    SimpleNamespace(name="word_count", argument="5"),
                    SimpleNamespace(name="readme_sections", argument="Setup"),
                ]
            ),
        ]
    )
    assert sandbox_checks(marking) == [
        ("1.1", "repo_file", "a.py"),
        ("2.1", "command", "tests"),
        ("2.2", "word_count", "5"),
        ("2.3", "readme_sections", "Setup"),
    ]


def test_a_table_with_no_sandbox_check_gives_no_plan() -> None:
    assert sandbox_checks(table(("http_ok", "demo_url"))) == []
    assert (
        plan_checks(
            [], CONFIG, check_run=RUN, repo_url=URL, repo_reason=None, word_count=1
        )
        is None
    )


# --- the payload ---------------------------------------------------------------------------------


def test_the_payload_carries_everything_the_sandbox_host_needs() -> None:
    result = plan()
    assert result.not_run == ()
    payload = result.payload
    assert payload["check_run"] == str(RUN) and payload["repo_url"] == URL
    assert payload["image"] == "python312" and payload["word_count"] == 250
    assert payload["starter_hashes"] == [SHA] and payload["limits"] == {
        "memory_mb": 512
    }
    assert payload["checks"][:3] == [
        {"key": "1.1", "name": "repo_file", "arg": "README.md"},
        {"key": "1.2", "name": "readme_sections", "arg": "Setup,Usage"},
        {"key": "2.1", "name": "word_count", "arg": "200"},
    ]
    assert payload["checks"][3] == {
        "key": "3.1",
        "name": "command",
        "arg": "tests",
        "argv": ["python", "-m", "pytest", "-q"],
        "timeout_s": 120,
        "requires": ["bin:python"],
    }
    json.dumps(payload)  # it goes to a jsonb column


def test_a_check_that_the_config_does_not_know_is_not_run_and_never_a_pass() -> None:
    result = plan(checks=[*CHECKS, ("3.2", "command", "deploy")])
    assert [c["key"] for c in result.payload["checks"]] == ["1.1", "1.2", "2.1", "3.1"]
    (missing,) = result.not_run
    assert (missing.key, missing.name, missing.arg) == ("3.2", "command", "deploy")
    assert (missing.result, missing.reason) == ("error", "command_not_configured")
    assert "deploy" in missing.evidence


def test_without_a_check_config_only_the_commands_are_not_run() -> None:
    result = plan(config=None)
    assert result.payload is not None
    sent = [c["name"] for c in result.payload["checks"]]
    assert sent == [name for _, name, _ in CHECKS if name != "command"]
    assert result.payload["image"] == "python312"
    assert [(n.key, n.result, n.reason) for n in result.not_run] == [
        (key, "error", "course_checks_missing")
        for key, name, _ in CHECKS
        if name == "command"
    ]


@pytest.mark.parametrize(
    ("reason", "result"),
    [
        ("field_missing", "fail"),
        ("field_repeated", "fail"),
        ("html_element", "error"),
        ("character_reference", "error"),
    ],
)
def test_no_usable_repository_link_stores_the_results_now_like_a_missing_demo(
    reason: str, result: str
) -> None:
    outcome = plan(repo_url=None, repo_reason=reason)
    assert outcome.payload is None
    assert {(n.result, n.reason) for n in outcome.not_run} == {(result, reason)}
    assert len(outcome.not_run) == len(CHECKS)


@pytest.mark.parametrize(
    "url",
    [
        "http://git.example.test/a/b",
        "ssh://git@git.example.test/a/b",
        "git://git.example.test/a/b",
        "file:///etc/passwd",
        "https://user@git.example.test/a/b",
        "https://user:pw@git.example.test/a/b",
        "https:///a/b",
        "https://",
        "",
        "https://git.example.test/a b",
        "https://git.example.test/a\nb",
        "https://git.example.test:abc/a",
        "https://git.example.test/" + "a" * 2100,
        "HTTP://git.example.test/a",
    ],
)
def test_a_link_that_is_not_a_plain_https_link_is_not_cloned(url: str) -> None:
    outcome = plan(repo_url=url)
    assert outcome.payload is None
    assert {(n.result, n.reason) for n in outcome.not_run} == {
        ("error", "url_not_allowed")
    }


def test_an_https_link_with_a_port_and_a_query_is_accepted() -> None:
    assert (
        plan(repo_url="https://git.example.test:8443/a/b.git?x=1").payload is not None
    )


def test_no_report_gives_a_null_count_and_the_other_checks_are_unchanged() -> None:
    payload = plan(word_count=None).payload
    assert payload["word_count"] is None and len(payload["checks"]) == 4


def test_the_limits_are_empty_when_the_config_has_none() -> None:
    config = parse_check_config(
        'schema: learnops.checks/v1\nimage: python312\ncommands:\n  t: {argv: ["python"], timeout_s: 5}\n'
    )
    payload = plan(config=config).payload
    assert payload["limits"] == {} and payload["starter_hashes"] == []


def test_a_command_check_with_no_argument_is_not_run() -> None:
    result = plan(checks=[("1.1", "command", None)])
    assert result.payload is None
    assert result.not_run[0].reason == "command_not_configured"


# --- queueing and storing ------------------------------------------------------------------------


def test_the_job_request_has_the_designs_key_and_the_version() -> None:
    request = check_request(
        uuid.UUID(int=9), "moodle53", 6, VERSION, RUN, {"check_run": str(RUN)}
    )
    assert (request.type, request.site_id, request.moodle_course_id) == (
        "check",
        "moodle53",
        6,
    )
    assert request.idempotency_key == f"check:{VERSION}:{RUN}"
    assert request.version_id == VERSION and request.run_id == uuid.UUID(int=9)
    assert dict(request.payload) == {"check_run": str(RUN)}


class Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple[str, Any]] = []

    def execute(self, query: str, params: Any = None) -> Any:
        self.calls.append((query, params))


def test_unrun_checks_are_stored_with_their_reason_and_never_as_learner_text() -> None:
    database = Recorder()
    rows = (
        NotRun("1.1", "repo_file", "README.md", "fail", "field_missing", "No link."),
        NotRun(
            "3.1",
            "command",
            "tests",
            "error",
            "command_not_configured",
            "Not configured.",
        ),
    )
    store_not_run(database, RUN, rows)
    assert len(database.calls) == 2
    for (query, params), row in zip(database.calls, rows):
        assert "INSERT INTO grading.submission_check" in query and "false, 0" in query
        assert params == (
            RUN,
            row.key,
            row.name,
            row.arg,
            row.result,
            row.reason,
            row.evidence,
        )


def test_no_link_and_no_reason_is_a_missing_field_fail_not_an_error() -> None:
    outcome = plan(repo_url=None, repo_reason=None)
    assert {(n.result, n.reason) for n in outcome.not_run} == {
        ("fail", "field_missing")
    }


def test_a_link_just_inside_the_length_limit_is_cloned_and_one_over_is_not() -> None:
    inside = "https://git.example.test/" + "a" * (
        2048 - len("https://git.example.test/")
    )
    assert len(inside) == 2048 and plan(repo_url=inside).payload is not None
    assert plan(repo_url=inside + "a").payload is None
