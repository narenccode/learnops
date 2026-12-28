"""A stand-in for the Video service behind its proxy, for the smoke test's tests. Nothing here is real:
NOT VERIFIED against the real service until the smoke test runs on the lab."""

import base64
import json
from dataclasses import dataclass, field

from video.smoke.client import NetworkError, Response

LESSON = "0a1b2c3d-0000-4000-8000-000000000001"
FOLDER = "courses/smoke-course/99-smoke/01-smoke-abc"


def reply(
    status: int, body: object = None, headers: dict[str, str] | None = None
) -> Response:
    data = b"" if body is None else json.dumps(body).encode()
    return Response(status, {k.lower(): v for k, v in (headers or {}).items()}, data)


@dataclass
class FakeService:
    """`outcome` picks what the worker does: ready, no_speech, transcode_failed, stuck."""

    outcome: str = "ready"
    health_down: bool = False
    create_status: int = 201
    create_error: str = ""
    location: str = "/uploads/0123456789abcdef0123456789abcdef"
    prefix: str = ""  # a proxy path prefix: the Location it returns starts with it
    in_list: bool = True
    still_listed_after_removal: bool = False
    requests: list[tuple[str, str, dict[str, str], bytes]] = field(default_factory=list)
    removed: bool = False
    list_breaks_after_removal: str = ""  # "network" or "error"
    received: int = 0
    length: int = 0

    def request(
        self,
        method: str,
        path: str,
        headers: dict[str, str] | None = None,
        body: bytes = b"",
    ) -> Response:
        headers = headers or {}
        self.requests.append((method, path, headers, body))
        if path == "/health":
            if self.health_down:
                raise NetworkError("down")
            return reply(
                200, {"status": "ok", "service": "video-web", "version": "0.1.0"}
            )
        if method == "POST" and path == "/lessons":
            if self.create_status != 201:
                return reply(
                    self.create_status, {"error": self.create_error, "message": "x"}
                )
            return reply(
                201, {"id": LESSON, "lesson": "01-smoke-abc", "folder": FOLDER}
            )
        if method == "POST" and path == "/uploads/":
            self.length = int(headers["Upload-Length"])
            return reply(
                201,
                None,
                {"Location": "http://other-host.invalid" + self.prefix + self.location},
            )
        if method == "PATCH" and path == self.location:
            self.received += len(body)
            return reply(204, None, {"Upload-Offset": str(self.received)})
        if method == "GET" and path == f"/lessons/{LESSON}":
            return reply(200, self.detail())
        if method == "GET" and path == "/lessons":
            if self.removed and self.list_breaks_after_removal == "network":
                raise NetworkError("down")
            if self.removed and self.list_breaks_after_removal == "error":
                return reply(500, {"error": "x"})
            listed = self.in_list and (
                not self.removed or self.still_listed_after_removal
            )
            return reply(200, {"lessons": [{"id": LESSON}] if listed else []})
        return reply(404, {"error": "no"})

    def detail(self) -> dict[str, object]:
        def step(name: str, state: str) -> dict[str, object]:
            return {"name": name, "state": state, "attempts": 1, "error": None}

        done = "succeeded"
        table = {
            "ready": ("ready", [done] * 6),
            "no_speech": (
                "failed",
                [done, "failed", "pending", "pending", "pending", "pending"],
            ),
            "transcode_failed": (
                "failed",
                ["failed", "pending", "pending", "pending", "pending", "pending"],
            ),
            "stuck": (
                "processing",
                ["running", "pending", "pending", "pending", "pending", "pending"],
            ),
        }
        state, states = table[self.outcome]
        names = ["transcode", "transcribe", "chapters", "summary", "slides", "manifest"]
        return {
            "id": LESSON,
            "state": state,
            "steps": [step(n, s) for n, s in zip(names, states, strict=True)],
        }


def metadata(header: str) -> dict[str, str]:
    found = {}
    for pair in header.split(","):
        key, _, value = pair.strip().partition(" ")
        found[key] = base64.b64decode(value).decode()
    return found
