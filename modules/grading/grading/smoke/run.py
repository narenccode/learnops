"""The steps of the smoke test, in order. Everything it needs from outside is passed in, so a test can
fake it."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Any, Final

from gateway_session import SESSION_COOKIE
from lti.gateway.csrf import CSRF_HEADER, csrf_token

from grading import messages
from grading.smoke.client import Client, NetworkError, Response
from grading.smoke.report import FAIL, NOT_RUN, PASS, Report
from grading.smoke.settings import SmokeSettings

# Not accepted (401), not from the page or not this course's mentor (403), or no such course link
# (404): the test could not start, so it is `not run`, never a failure of Grading.
REFUSED: Final = (401, 403, 404)
ENDED: Final = ("done", "failed", "cancelled")
ERROR_CODE: Final = re.compile(
    r"[a-z][a-z0-9_]{0,63}"
)  # the service's own stable codes only


class _Refused(Exception):
    pass


class _TimedOut(Exception):
    pass


class _Stop(Exception):
    """A step failed: the steps after it are `not run`."""


def _json(answer: Response) -> dict[str, Any]:
    try:
        loaded = json.loads(answer.body or b"{}")
    except ValueError:
        return {}
    return loaded if isinstance(loaded, dict) else {}


class SmokeRun:
    def __init__(
        self,
        settings: SmokeSettings,
        client: Client,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.s, self.client, self.sleep, self.now = settings, client, sleep, now
        self.report = Report()
        self.deadline = now() + settings.timeout_seconds
        self.course = f"/api/courses/{settings.course}"
        self.read = {
            "Cookie": f"{SESSION_COOKIE}={settings.session}",
            "Accept": "application/json",
        }
        self.change = {
            **self.read,
            "Origin": settings.origin,
            CSRF_HEADER: csrf_token(settings.session),
        }

    def run(self) -> Report:
        self.report.set("write", NOT_RUN, messages.SMOKE_NOT_RUN_WRITE)
        try:
            if not self._health():
                return self._rest_not_run()
            self._session()
            self._course_access()
            if not self._fetch():
                return self._rest_not_run()
            total = self._submissions()
            if total is not None:
                self._draft(total)
        except _Refused:
            self.report.refused = True
            self.report.all_not_run(messages.SMOKE_NOT_RUN_REFUSED)
        except _Stop:
            self._rest_not_run()
        except NetworkError:
            self._fail_next(messages.SMOKE_STEP_FAILED)
        return self.report

    # -- recording ---------------------------------------------------------------------------------
    def _failed(self) -> bool:
        return any(s.status == FAIL for s in self.report.steps.values())

    def _fail_next(self, detail: str) -> None:
        """The service stopped answering in the middle of a step: the first step not yet marked fails."""
        for step in self.report.steps.values():
            if step.status == NOT_RUN and not step.detail:
                self.report.set(step.name, FAIL, detail)
                break
        self._rest_not_run()

    def _rest_not_run(self) -> Report:
        for step in self.report.steps.values():
            if step.status == NOT_RUN and not step.detail:
                self.report.set(step.name, NOT_RUN, messages.SMOKE_NOT_RUN_BEFORE)
        return self.report

    def _mark(self, name: str, ok: bool, failed: str) -> None:
        if not ok:
            self.report.set(name, FAIL, failed)
            raise _Stop
        self.report.set(name, PASS, messages.SMOKE_OK)

    def _get(self, path: str) -> Response:
        return self.client.request("GET", path, dict(self.read))

    def _wait(self) -> None:
        if self.now() >= self.deadline:
            raise _TimedOut
        self.sleep(self.s.poll_seconds)

    # -- the steps ---------------------------------------------------------------------------------
    def _health(self) -> bool:
        try:
            answer = self.client.request(
                "GET", "/health", {"Accept": "application/json"}
            )
        except NetworkError:
            answer = None
        body = {} if answer is None else _json(answer)
        if answer is None or answer.status != 200 or body.get("database") != "ok":
            self.report.set("health", FAIL, messages.SMOKE_HEALTH_FAILED)
            return False
        self.report.set("health", PASS, messages.SMOKE_OK)
        return True

    def _session(self) -> None:
        answer = self._get("/api/session")
        if answer.status in REFUSED:
            raise _Refused
        if answer.status == 200 and _json(answer).get("role") != "mentor":
            raise _Refused  # a learner or an administrator: not the mentor the test acts as
        self._mark("session", answer.status == 200, messages.SMOKE_SESSION_FAILED)

    def _course_access(self) -> None:
        answer = self._get(f"{self.course}/jobs?limit=1")
        if answer.status in REFUSED:
            raise _Refused  # no fetch has been queued, so the run did not start
        self._mark("course_access", answer.status == 200, messages.SMOKE_COURSE_FAILED)

    def _fetch(self) -> bool:
        answer = self.client.request("POST", f"{self.course}/fetch", dict(self.change))
        if answer.status in REFUSED:
            self.report.set("fetch", FAIL, messages.SMOKE_FETCH_QUEUE_FAILED)
            return False
        job = _json(answer).get("job")
        if (
            answer.status != 202
            or not isinstance(job, str)
            or not re.fullmatch(r"[0-9a-f-]{36}", job)
        ):
            self.report.set("fetch", FAIL, messages.SMOKE_FETCH_QUEUE_FAILED)
            return False
        try:
            while True:
                answer = self._get(f"{self.course}/jobs/{job}")
                if answer.status in REFUSED:
                    self.report.set("fetch", FAIL, messages.SMOKE_FETCH_POLL_FAILED)
                    return False
                progress = _json(answer)
                status = progress.get("status")
                if status in ENDED:
                    break
                self._wait()
        except _TimedOut:
            self.report.set("fetch", FAIL, messages.SMOKE_TIMEOUT)
            return False
        if status == "done":
            self.report.set("fetch", PASS, messages.SMOKE_OK)
            return True
        code = progress.get("error_code")
        if isinstance(code, str) and ERROR_CODE.fullmatch(code):
            detail = messages.SMOKE_FETCH_ENDED_CODE.format(status=status, code=code)
        else:
            detail = messages.SMOKE_FETCH_ENDED.format(status=status)
        self.report.set("fetch", FAIL, detail)
        return False

    def _list(self) -> dict[str, Any] | None:
        answer = self._get(f"{self.course}/submissions?page=1")
        body = _json(answer)
        if answer.status != 200 or not isinstance(body.get("total"), int):
            return None
        return body

    def _submissions(self) -> int | None:
        body = self._list()
        if body is None:
            self.report.set("submissions", FAIL, messages.SMOKE_LIST_FAILED)
            self._rest_not_run()
            return None
        total = int(body["total"])
        if total == 0:
            self.report.set(
                "submissions", NOT_RUN, messages.SMOKE_NOT_RUN_NOTHING_STORED
            )
        else:
            self.report.set(
                "submissions", PASS, messages.SMOKE_STORED.format(total=total)
            )
        return total

    def _draft(self, total: int) -> None:
        if not self.s.drafts:
            self.report.set("draft", NOT_RUN, messages.SMOKE_NOT_RUN_DRAFTS_OFF)
            return
        if total == 0:
            self.report.set("draft", NOT_RUN, messages.SMOKE_NOT_RUN_NO_SUBMISSION)
            return
        try:
            while True:
                body = self._list()
                if body is None:
                    self.report.set("draft", FAIL, messages.SMOKE_DRAFT_CHECK_FAILED)
                    return
                rows = body.get("submissions") or []
                drafts = [r.get("draft") for r in rows if isinstance(r, dict)]
                if "ok" in drafts:
                    self.report.set("draft", PASS, messages.SMOKE_OK)
                    return
                if drafts and None not in drafts:  # every version drafted, none usable
                    self.report.set("draft", FAIL, messages.SMOKE_DRAFT_UNAVAILABLE)
                    return
                self._wait()
        except _TimedOut:
            self.report.set("draft", FAIL, messages.SMOKE_TIMEOUT)
