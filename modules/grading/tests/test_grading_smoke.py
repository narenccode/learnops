"""The grading smoke test the harness calls (FR-C-08; design row 27, T42): its settings, its result,
`--check`/`--dry-run` and the steps. Against a fake service only: the first real run is on the lab tools host."""

from __future__ import annotations

import io
import json
import uuid
from typing import Any

import pytest
from gateway_session import SESSION_COOKIE
from lti.gateway.csrf import CSRF_HEADER, csrf_token

from grading import messages
from grading.smoke import cli
from grading.smoke.client import NetworkError, Response
from grading.smoke.report import FAIL, NOT_RUN, PASS, STEP_NAMES, Report
from grading.smoke.settings import SmokeSettings

SESSION = "test-session-value-1234567890abcdef"
ENV = {
    "GRADING_SMOKE_BASE_URL": "https://tools.example/grading",
    "GRADING_SMOKE_SESSION": SESSION,
    "GRADING_SMOKE_COURSE": "6",
}
# The steps' tests poll fast; the clock is a fake, so nothing waits.
STEP_ENV = {
    **ENV,
    "GRADING_SMOKE_POLL_SECONDS": "1",
    "GRADING_SMOKE_TIMEOUT_SECONDS": "10",
}
JOB = str(uuid.uuid4())


class FakeGrading:
    """Answers like the Grading service; each attribute changes one answer."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict[str, str]]] = []
        self.health: dict[str, Any] = {"status": "ok", "database": "ok"}
        self.session_status, self.role = 200, "mentor"
        self.course_status = 200
        self.fetch_status = 202
        self.job_status = 200
        self.submissions_status = 200
        self.draft_status = 200
        self.list_calls = 0
        self.job_states = ["queued", "running", "done"]
        self.error_code: str | None = None
        self.total = 2
        self.drafts: list[list[str | None]] = [[None, None], ["ok", None]]
        self.down_at: str | None = (
            None  # a path prefix after which the service stops answering
        )

    def request(self, method: str, path: str, headers: dict[str, str]) -> Response:
        self.calls.append((method, path, headers))
        if self.down_at and path.startswith(self.down_at):
            raise NetworkError("unreachable")
        if path == "/health":
            return _answer(200, self.health)
        if path == "/api/session":
            return _answer(self.session_status, {"role": self.role, "csrf_token": "x"})
        if path == "/api/courses/6/jobs?limit=1":
            return _answer(self.course_status, {"jobs": [], "more": False})
        if path == "/api/courses/6/fetch" and method == "POST":
            return _answer(
                self.fetch_status, {"job": JOB, "status": "queued", "new": True}
            )
        if path == f"/api/courses/6/jobs/{JOB}":
            state = (
                self.job_states.pop(0)
                if len(self.job_states) > 1
                else self.job_states[0]
            )
            return _answer(
                self.job_status,
                {"job": JOB, "status": state, "error_code": self.error_code},
            )
        if path == "/api/courses/6/submissions?page=1":
            status = (
                self.submissions_status if self.list_calls == 0 else self.draft_status
            )
            self.list_calls += 1
            drafts = self.drafts.pop(0) if len(self.drafts) > 1 else self.drafts[0]
            rows = [{"version": str(uuid.uuid4()), "draft": d} for d in drafts][
                : self.total
            ]
            return _answer(status, {"total": self.total, "submissions": rows})
        return _answer(404, {"code": "not_found"})


def _answer(status: int, body: dict[str, Any]) -> Response:
    return Response(status, json.dumps(body).encode())


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += seconds


def run(
    env: dict[str, str] | None = None, *args: str
) -> tuple[int, dict[str, Any], str]:
    out, err, clock = io.StringIO(), io.StringIO(), Clock()
    code = cli.main(
        list(args),
        env=ENV if env is None else env,
        client=FakeGrading(),
        sleep=clock.sleep,
        now=clock.now,
        out=out,
        err=err,
    )
    lines = out.getvalue().strip().splitlines()
    assert len(lines) == 1  # stdout holds only the result
    return code, json.loads(lines[-1]), err.getvalue()


def details(result: dict[str, Any]) -> set[str]:
    return {s["detail"] for s in result["steps"]}


def run_steps(
    fake: FakeGrading | None = None, env: dict[str, str] | None = None, *args: str
) -> tuple[int, dict[str, Any], str, FakeGrading]:
    fake = fake or FakeGrading()
    out, err, clock = io.StringIO(), io.StringIO(), Clock()
    code = cli.main(
        list(args),
        env=STEP_ENV if env is None else env,
        client=fake,
        sleep=clock.sleep,
        now=clock.now,
        out=out,
        err=err,
    )
    result = json.loads(out.getvalue().strip().splitlines()[-1])
    return code, result, err.getvalue(), fake


def steps(result: dict[str, Any]) -> dict[str, tuple[str, str]]:
    return {s["name"]: (s["status"], s["detail"]) for s in result["steps"]}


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


# --- the steps -------------------------------------------------------------------------------------


def test_a_run_passes_each_step_in_order_and_never_writes() -> None:
    code, result, _, fake = run_steps(env={**STEP_ENV, "GRADING_SMOKE_DRAFTS": "true"})
    assert code == 0 and result["status"] == "pass"
    assert [s["name"] for s in result["steps"]] == list(STEP_NAMES)
    assert steps(result) == {
        "health": ("pass", "ok"),
        "session": ("pass", "ok"),
        "course_access": ("pass", "ok"),
        "fetch": ("pass", "ok"),
        "submissions": ("pass", "2 submission version(s) stored"),
        "draft": ("pass", "ok"),
        "write": ("not run", messages.SMOKE_NOT_RUN_WRITE),
    }
    # Only the one fetch changes anything; nothing approves, decides or writes.
    assert [(m, p) for m, p, _ in fake.calls if m != "GET"] == [
        ("POST", "/api/courses/6/fetch")
    ]


def test_the_session_goes_as_the_cookie_and_the_change_carries_csrf_and_origin() -> (
    None
):
    _, _, _, fake = run_steps()
    (_, _, posted) = next(c for c in fake.calls if c[0] == "POST")
    assert posted["Cookie"] == f"{SESSION_COOKIE}={SESSION}"
    assert posted[CSRF_HEADER] == csrf_token(SESSION)
    assert posted["Origin"] == "https://tools.example"  # no path in an Origin
    health = next(h for _, p, h in fake.calls if p == "/health")
    assert "Cookie" not in health  # /health needs no session


def test_drafts_are_not_run_unless_switched_on() -> None:
    code, result, _, _ = run_steps()
    assert code == 0
    assert steps(result)["draft"] == ("not run", messages.SMOKE_NOT_RUN_DRAFTS_OFF)


def test_nothing_stored_is_not_run_not_a_failure() -> None:
    """Until an assignment is confirmed for Grading, a fetch stores nothing (FR-G-01 blocker)."""
    fake = FakeGrading()
    fake.total = 0
    code, result, _, _ = run_steps(fake, {**STEP_ENV, "GRADING_SMOKE_DRAFTS": "true"})
    assert code == 0 and result["status"] == "pass"
    assert steps(result)["submissions"] == (
        "not run",
        messages.SMOKE_NOT_RUN_NOTHING_STORED,
    )
    assert steps(result)["draft"] == ("not run", messages.SMOKE_NOT_RUN_NO_SUBMISSION)


def after(result: dict[str, Any], name: str) -> set[str]:
    names = list(STEP_NAMES)
    return {steps(result)[n][1] for n in names[names.index(name) + 1 :] if n != "write"}


def test_a_service_whose_database_is_down_fails_at_health() -> None:
    fake = FakeGrading()
    fake.health = {"status": "degraded", "database": "unreachable"}
    code, result, _, fake = run_steps(fake)
    assert code == 1
    assert steps(result)["health"] == ("fail", messages.SMOKE_HEALTH_FAILED)
    assert after(result, "health") == {messages.SMOKE_NOT_RUN_BEFORE}
    assert [p for _, p, _ in fake.calls] == ["/health"]


def test_an_unreachable_service_fails_at_health() -> None:
    fake = FakeGrading()
    fake.down_at = "/"
    code, result, _, _ = run_steps(fake)
    assert code == 1 and steps(result)["health"][0] == "fail"


@pytest.mark.parametrize(
    ("ending", "code", "detail"),
    [
        ("failed", "moodle_refused", "the fetch job ended as failed (moodle_refused)"),
        ("cancelled", None, "the fetch job ended as cancelled"),
        ("failed", "Text with https://secret.example", "the fetch job ended as failed"),
    ],
)
def test_a_fetch_that_ends_badly_fails_with_only_its_stable_code(
    ending: str, code: str | None, detail: str
) -> None:
    fake = FakeGrading()
    fake.job_states, fake.error_code = ["running", ending], code
    exit_code, result, _, _ = run_steps(fake)
    assert exit_code == 1 and steps(result)["fetch"] == ("fail", detail)
    assert after(result, "fetch") == {messages.SMOKE_NOT_RUN_BEFORE}


def test_a_fetch_that_never_ends_fails_at_the_time_limit() -> None:
    fake = FakeGrading()
    fake.job_states = ["running"]
    code, result, _, _ = run_steps(fake)
    assert code == 1 and steps(result)["fetch"] == ("fail", messages.SMOKE_TIMEOUT)


def test_a_refused_job_poll_fails_fetch_without_resetting_the_run() -> None:
    fake = FakeGrading()
    fake.job_status = 404
    code, result, _, fake = run_steps(fake)
    assert code == 1 and result["status"] == "fail"
    assert steps(result)["health"][0] == "pass"
    assert steps(result)["session"][0] == "pass"
    assert steps(result)["course_access"][0] == "pass"
    assert steps(result)["fetch"] == ("fail", messages.SMOKE_FETCH_POLL_FAILED)
    assert any(
        method == "POST" and path.endswith("/fetch") for method, path, _ in fake.calls
    )


def test_a_fetch_that_cannot_be_queued_fails() -> None:
    fake = FakeGrading()
    fake.fetch_status = 503
    code, result, _, _ = run_steps(fake)
    assert code == 1 and steps(result)["fetch"] == (
        "fail",
        messages.SMOKE_FETCH_QUEUE_FAILED,
    )


def test_a_refused_submission_list_preserves_the_completed_fetch() -> None:
    fake = FakeGrading()
    fake.submissions_status = 404
    code, result, _, _ = run_steps(fake)
    assert code == 1 and result["status"] == "fail"
    assert steps(result)["fetch"][0] == "pass"
    assert steps(result)["submissions"] == ("fail", messages.SMOKE_LIST_FAILED)
    assert steps(result)["draft"] == ("not run", messages.SMOKE_NOT_RUN_BEFORE)


def test_a_refused_draft_check_preserves_fetch_and_submissions() -> None:
    fake = FakeGrading()
    fake.draft_status = 403
    code, result, _, _ = run_steps(fake, {**STEP_ENV, "GRADING_SMOKE_DRAFTS": "true"})
    assert code == 1 and result["status"] == "fail"
    assert steps(result)["fetch"][0] == "pass"
    assert steps(result)["submissions"][0] == "pass"
    assert steps(result)["draft"] == ("fail", messages.SMOKE_DRAFT_CHECK_FAILED)


def test_drafts_that_are_all_unavailable_fail_and_none_in_time_fails() -> None:
    fake = FakeGrading()
    fake.drafts = [["unavailable", "unavailable"]]
    code, result, _, _ = run_steps(fake, {**STEP_ENV, "GRADING_SMOKE_DRAFTS": "true"})
    assert code == 1 and steps(result)["draft"] == (
        "fail",
        messages.SMOKE_DRAFT_UNAVAILABLE,
    )
    fake = FakeGrading()
    fake.drafts = [[None, None]]
    code, result, _, _ = run_steps(fake, {**STEP_ENV, "GRADING_SMOKE_DRAFTS": "true"})
    assert code == 1 and steps(result)["draft"] == ("fail", messages.SMOKE_TIMEOUT)


def test_a_service_that_stops_answering_fails_the_step_it_was_in() -> None:
    fake = FakeGrading()
    fake.down_at = "/api/courses/6/submissions"
    code, result, _, _ = run_steps(fake)
    assert code == 1
    assert steps(result)["submissions"] == ("fail", messages.SMOKE_STEP_FAILED)
    assert steps(result)["draft"] == ("not run", messages.SMOKE_NOT_RUN_BEFORE)


def test_a_server_error_on_the_course_fails_rather_than_being_refused() -> None:
    fake = FakeGrading()
    fake.course_status = 503
    code, result, _, _ = run_steps(fake)
    assert code == 1 and steps(result)["course_access"] == (
        "fail",
        messages.SMOKE_COURSE_FAILED,
    )


@pytest.mark.parametrize(
    ("where", "status", "role"),
    [
        ("session", 401, "mentor"),
        ("session", 200, "learner"),
        ("course", 403, "mentor"),  # not linked, or not this course's mentor
        ("course", 404, "mentor"),
    ],
)
def test_a_refused_session_or_course_is_not_run(
    where: str, status: int, role: str
) -> None:
    fake = FakeGrading()
    fake.role = role
    if where == "session":
        fake.session_status = status
    else:
        fake.course_status = status
    code, result, _, fake = run_steps(fake)
    assert code == 2 and result["status"] == "not run"
    assert {s[1] for s in steps(result).values()} == {messages.SMOKE_NOT_RUN_REFUSED}
    assert all(m == "GET" for m, _, _ in fake.calls)  # nothing queued
