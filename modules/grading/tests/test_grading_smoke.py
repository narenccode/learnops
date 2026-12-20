"""The grading smoke test the harness calls (FR-C-08; design row 27, T42): its settings, its result and
`--check`/`--dry-run`. The steps come in the next pull request."""

from __future__ import annotations

import io
import json
from typing import Any

import pytest

from grading import messages
from grading.smoke import cli
from grading.smoke.report import FAIL, NOT_RUN, PASS, STEP_NAMES, Report
from grading.smoke.settings import SmokeSettings

SESSION = "test-session-value-1234567890abcdef"
ENV = {
    "GRADING_SMOKE_BASE_URL": "https://tools.example/grading",
    "GRADING_SMOKE_SESSION": SESSION,
    "GRADING_SMOKE_COURSE": "6",
}


def run(
    env: dict[str, str] | None = None, *args: str
) -> tuple[int, dict[str, Any], str]:
    out, err = io.StringIO(), io.StringIO()
    code = cli.main(list(args), env=ENV if env is None else env, out=out, err=err)
    lines = out.getvalue().strip().splitlines()
    assert len(lines) == 1  # stdout holds only the result
    return code, json.loads(lines[-1]), err.getvalue()


def details(result: dict[str, Any]) -> set[str]:
    return {s["detail"] for s in result["steps"]}


# --- the settings ----------------------------------------------------------------------------------


def test_the_settings_and_their_defaults() -> None:
    settings = SmokeSettings.from_env(ENV)
    assert (settings.course, settings.timeout_seconds, settings.poll_seconds) == (
        6,
        300,
        5,
    )
    assert settings.drafts is False
    assert settings.origin == "https://tools.example"  # an Origin carries no path
    chosen = SmokeSettings.from_env(
        {
            **ENV,
            "GRADING_SMOKE_TIMEOUT_SECONDS": "600",
            "GRADING_SMOKE_POLL_SECONDS": "2",
            "GRADING_SMOKE_DRAFTS": "TRUE",
            "GRADING_SMOKE_BASE_URL": "https://tools.example:8443/grading/",
        }
    )
    assert (chosen.timeout_seconds, chosen.poll_seconds, chosen.drafts) == (
        600,
        2,
        True,
    )
    assert chosen.base_url == "https://tools.example:8443/grading"


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_SMOKE_BASE_URL", ""),
        ("GRADING_SMOKE_BASE_URL", "http://tools.example"),
        ("GRADING_SMOKE_BASE_URL", "https://user@tools.example"),
        ("GRADING_SMOKE_BASE_URL", "https://tools.example/grading?x=1"),
        ("GRADING_SMOKE_BASE_URL", "https://tools.example/a b"),
        ("GRADING_SMOKE_BASE_URL", "https://tools.example:0"),
        ("GRADING_SMOKE_BASE_URL", "ftp://tools.example"),
        ("GRADING_SMOKE_SESSION", ""),
        ("GRADING_SMOKE_COURSE", ""),
        ("GRADING_SMOKE_COURSE", "six"),
        ("GRADING_SMOKE_COURSE", "0"),
        ("GRADING_SMOKE_COURSE", "-6"),
        ("GRADING_SMOKE_TIMEOUT_SECONDS", "0"),
        ("GRADING_SMOKE_POLL_SECONDS", "90000"),
        ("GRADING_SMOKE_DRAFTS", "yes"),
    ],
)
def test_a_missing_or_wrong_setting_is_not_run_named_and_never_repeated(
    name: str, value: str
) -> None:
    code, result, err = run({**ENV, name: value})
    assert code == 2 and result["status"] == "not run"
    assert details(result) == {messages.SMOKE_NOT_RUN_SETTINGS}
    assert name in err
    if len(value) > 4:  # a short number can occur in the message itself
        assert value not in err and value not in json.dumps(result)


@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_plain_http_is_accepted_only_for_this_computer(host: str) -> None:
    code, _, _ = run(
        {**ENV, "GRADING_SMOKE_BASE_URL": f"http://{host}:8030"}, "--check"
    )
    assert code == 0


# --- the command -----------------------------------------------------------------------------------


@pytest.mark.parametrize("flag", ["--check", "--dry-run"])
def test_check_and_dry_run_run_no_step_and_exit_0(flag: str) -> None:
    code, result, err = run(None, flag)
    assert code == 0 and result["status"] == "not run"
    assert [s["name"] for s in result["steps"]] == list(STEP_NAMES)
    assert details(result) == {messages.SMOKE_NOT_RUN_CHECK}
    expected = (
        messages.SMOKE_PLAN.format(drafts="")
        if flag == "--dry-run"
        else messages.SMOKE_CHECKED
    )
    assert err.strip() == expected


def test_dry_run_names_the_draft_step_only_when_it_is_switched_on() -> None:
    _, _, err = run({**ENV, "GRADING_SMOKE_DRAFTS": "true"}, "--dry-run")
    assert messages.SMOKE_PLAN_DRAFTS in err


def test_a_run_before_the_steps_exist_is_not_run_never_a_pass() -> None:
    code, result, _ = run()
    assert code == 2 and result["status"] == "not run"
    assert details(result) == {messages.SMOKE_NOT_RUN_NO_STEPS}


def test_other_arguments_are_refused_and_not_repeated() -> None:
    code, _, err = run(None, "--session", "secret-xyz")
    assert code == 2 and "secret-xyz" not in err
    assert err.strip() == messages.SMOKE_BAD_ARGUMENTS


def test_the_session_and_address_never_reach_the_output() -> None:
    for env, args in (
        (ENV, ()),
        (ENV, ("--dry-run",)),
        ({**ENV, "GRADING_SMOKE_COURSE": "x"}, ()),
    ):
        _, result, err = run(env, *args)
        assert SESSION not in json.dumps(result) and SESSION not in err
        assert "tools.example" not in json.dumps(result)


# --- the result ------------------------------------------------------------------------------------


def test_the_result_is_one_compact_json_line_whose_status_follows_the_steps() -> None:
    report = Report()
    report.set("health", PASS, "ok")
    assert report.status == PASS  # a step not run does not fail the test
    report.set("fetch", FAIL, "the step failed")
    assert report.status == FAIL
    report.refused = True
    assert report.status == NOT_RUN  # the test could not start
    line = report.to_json()
    assert (
        "\n" not in line and '", "' not in line and '": "' not in line
    )  # compact separators
    assert json.loads(line)["steps"][0] == {
        "name": "health",
        "status": "pass",
        "detail": "ok",
    }
