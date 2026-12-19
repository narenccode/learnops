"""The steps of the smoke test, in order. Everything it needs from outside is passed in, so a test can fake it."""

import base64
import json
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit

from lti.gateway.csrf import CSRF_HEADER, csrf_token

from video.smoke import messages
from video.smoke.client import Client, NetworkError, Response
from video.smoke.report import FAIL, NOT_RUN, PASS, Report
from video.smoke.settings import SmokeSettings

SESSION_COOKIE = "__Host-learnops-session"
CHUNK_BYTES = 90 * 1024**2  # the design's default tus chunk; under a 100 MB proxy limit
REFUSED = (
    401,
    403,
)  # the session is not accepted (or not from this page): the test could not start
Remove = Callable[[str], bool]


class _Refused(Exception):
    """The service will not let this session create a lesson, so there is nothing to test."""


def _meta(**pairs: str) -> str:
    return ",".join(
        f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in pairs.items()
    )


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
        remove: Remove,
        sleep: Callable[[float], None] = time.sleep,
        now: Callable[[], float] = time.monotonic,
    ) -> None:
        self.s, self.client, self.remove = settings, client, remove
        self.sleep, self.now = sleep, now
        self.report = Report()
        self.failed = False
        self.deadline = now() + settings.timeout_seconds
        cookie = f"{SESSION_COOKIE}={settings.session}"
        self.read = {"Cookie": cookie, "Accept": "application/json"}
        self.write = {
            **self.read,
            "Origin": settings.origin,
            CSRF_HEADER: csrf_token(settings.session),
        }

    # -- recording ---------------------------------------------------------------------------------
    def mark(self, name: str, status: str, detail: str) -> None:
        if self.failed and status != FAIL:
            status, detail = NOT_RUN, messages.NOT_RUN_BEFORE
        self.report.set(name, status, detail)

    def fail(self, name: str, detail: str) -> None:
        self.report.set(name, FAIL, detail)
        self.failed = True

    # -- the run -----------------------------------------------------------------------------------
    def run(self) -> Report:
        folder = lesson_id = ""
        try:
            if not self._health():
                return self.report
            try:
                lesson, folder = self._create()
            except _Refused:
                self.report.refused = True
                self.report.all_not_run(messages.NOT_RUN_REFUSED)
                return self.report
            lesson_id = lesson
            if lesson:
                self._upload(lesson)
                self._process(lesson)
                self._listed(lesson)
        except NetworkError:
            self._fail_next(messages.STEP_FAILED)
        finally:
            if folder:
                self._cleanup(lesson_id, folder)
        return self.report

    def _fail_next(self, detail: str) -> None:
        """The service stopped answering in the middle of a step: the first step not yet marked fails."""
        for step in self.report.steps.values():
            if step.status == NOT_RUN and step.name != "cleanup":
                self.fail(step.name, detail)
                return

    def _health(self) -> bool:
        try:
            answer = self.client.request("GET", "/health", dict(self.read))
        except NetworkError:
            answer = None
        if (
            answer is None
            or answer.status != 200
            or _json(answer).get("status") != "ok"
        ):
            self.fail("health", messages.HEALTH_FAILED)
            return False
        self.mark("health", PASS, messages.OK)
        return True

    def _create(self) -> tuple[str, str]:
        token = format(
            int(self.now() * 1000) % 16**8, "08x"
        )  # keeps two runs from meeting in one slug
        body = {
            "module_number": 99,
            "module_title": "Smoke test",
            "lesson_number": 1,
            "lesson_title": f"Smoke {token}",
        }
        answer = self.client.request(
            "POST",
            "/lessons",
            {**self.write, "Content-Type": "application/json"},
            json.dumps(body).encode(),
        )
        found = _json(answer)
        if answer.status in REFUSED or (
            answer.status == 409 and found.get("error") == "course_not_linked"
        ):
            raise _Refused
        if answer.status != 201 or not found.get("id") or not found.get("folder"):
            self.fail("lesson_created", messages.CREATE_FAILED)
            return "", ""
        self.mark("lesson_created", PASS, messages.OK)
        return str(found["id"]), str(found["folder"])

    def _upload(self, lesson: str) -> None:
        if self.failed:
            return
        size = self.s.video.stat().st_size
        meta = _meta(
            lesson=lesson, role="main", filename=f"smoke{self.s.video.suffix.lower()}"
        )
        tus = {"Tus-Resumable": "1.0.0"}
        started = self.client.request(
            "POST",
            "/uploads/",
            {**self.write, **tus, "Upload-Length": str(size), "Upload-Metadata": meta},
        )
        # Only the path of the Location is used: the answer cannot send the test to another host.
        path = urlsplit(started.headers.get("location", "")).path
        prefix = self.s.prefix
        if started.status != 201 or not path.startswith(f"{prefix}/uploads/"):
            self.fail("upload", messages.UPLOAD_FAILED)
            return
        # The client puts the prefix in front of every path itself, so the Location's own one comes off.
        path = path.removeprefix(prefix)
        offset = 0
        with self.s.video.open("rb") as handle:
            while offset < size:
                chunk = handle.read(CHUNK_BYTES)
                answer = self.client.request(
                    "PATCH",
                    path,
                    {
                        **self.write,
                        **tus,
                        "Upload-Offset": str(offset),
                        "Content-Type": "application/offset+octet-stream",
                    },
                    chunk,
                )
                try:
                    new = int(answer.headers.get("upload-offset", ""))
                except ValueError:
                    new = -1
                if answer.status != 204 or new != offset + len(chunk):
                    self.fail("upload", messages.UPLOAD_FAILED)
                    return
                offset = new
        self.mark("upload", PASS, messages.OK)

    def _process(self, lesson: str) -> None:
        if self.failed:
            return
        detail: dict[str, Any] = {}
        while True:
            detail = _json(
                self.client.request("GET", f"/lessons/{lesson}", dict(self.read))
            )
            if self._settled(detail) or self.now() >= self.deadline:
                break
            self.sleep(self.s.poll_seconds)
        self._judge(detail)

    def _settled(self, detail: dict[str, Any]) -> bool:
        steps = self._states(detail)
        state = detail.get("state")
        if state in ("ready", "failed") or steps.get("transcode") == "failed":
            return True
        # Without the speech service the job stops at transcribe: that is as far as it can go.
        return (
            not self.s.captions
            and steps.get("transcode") == "succeeded"
            and steps.get("transcribe") == "failed"
        )

    @staticmethod
    def _states(detail: dict[str, Any]) -> dict[str, str]:
        listed = detail.get("steps")
        return (
            {
                str(x.get("name")): str(x.get("state"))
                for x in listed
                if isinstance(x, dict)
            }
            if isinstance(listed, list)
            else {}
        )

    def _judge(self, detail: dict[str, Any]) -> None:
        steps = self._states(detail)
        wanted = self.s.captions
        transcode = steps.get("transcode")
        if transcode == "succeeded":
            self.mark("transcode", PASS, messages.OK)
        elif transcode == "failed":
            self.fail("transcode", messages.STEP_FAILED)
        else:
            self.fail("transcode", messages.TIMEOUT)
        for name, step in (("captions", "transcribe"), ("chapters", "chapters")):
            self._optional(name, steps.get(step), wanted, messages.NOT_RUN_SPEECH)
        self._optional("slides", steps.get("slides"), wanted, messages.NOT_RUN_SPEECH)
        manifest = steps.get("manifest")
        ready = detail.get("state") == "ready"
        self._optional(
            "lesson_json",
            "succeeded" if manifest == "succeeded" and ready else manifest,
            wanted,
            messages.NOT_RUN_SPEECH,
        )

    def _optional(self, name: str, state: str | None, wanted: bool, why: str) -> None:
        """A step that needs the speech service: required once captions are expected, `not run` before."""
        if state == "succeeded":
            self.mark(name, PASS, messages.OK)
        elif state == "skipped":
            self.mark(name, NOT_RUN, messages.NOT_RUN_FLAG)
        elif wanted:
            self.fail(
                name, messages.STEP_FAILED if state == "failed" else messages.TIMEOUT
            )
        elif state == "failed" and name not in ("captions", "chapters"):
            self.fail(name, messages.STEP_FAILED)
        else:
            self.mark(name, NOT_RUN, why)

    def _listed(self, lesson: str) -> None:
        if self.failed:
            return
        found = _json(self.client.request("GET", "/lessons", dict(self.read))).get(
            "lessons"
        )
        ids = (
            [x.get("id") for x in found if isinstance(x, dict)]
            if isinstance(found, list)
            else []
        )
        if lesson in ids:
            self.mark("status_list", PASS, messages.OK)
        else:
            self.fail("status_list", messages.LIST_FAILED)

    def _cleanup(self, lesson: str, folder: str) -> None:
        removed = False
        # A lesson whose last job is still waiting or retrying is refused as busy. Without a speech
        # service the transcribe job retries for minutes, so wait for it, but not longer than the timeout.
        give_up = self.now() + self.s.timeout_seconds
        while True:
            try:
                removed = self.remove(folder)
            except Exception:  # noqa: BLE001 - the text of the error is never shown (it can hold a path)
                removed = False
            remaining = give_up - self.now()
            if removed or remaining <= 0:
                break
            # Never sleep past the deadline, and never start an attempt after it.
            self.sleep(min(self.s.poll_seconds, remaining))
            if self.now() >= give_up:
                break
        if not removed:
            self.fail("cleanup", messages.REMOVE_FAILED)
            return
        try:
            answer = self.client.request("GET", "/lessons", dict(self.read))
        except NetworkError:
            self.fail("cleanup", messages.NOT_VERIFIED)  # not confirmed is never a pass
            return
        found = _json(answer).get("lessons")
        if answer.status != 200 or not isinstance(found, list):
            self.fail("cleanup", messages.NOT_VERIFIED)
            return
        still = any(isinstance(x, dict) and x.get("id") == lesson for x in found)
        if still:
            self.fail("cleanup", messages.STILL_LISTED)
        else:
            self.report.set("cleanup", PASS, messages.REMOVED)
