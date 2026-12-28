"""The result the harness reads: one JSON object as the last line of stdout, and an exit code to match."""

import json
from dataclasses import dataclass, field

PASS, FAIL, NOT_RUN = "pass", "fail", "not run"
STEP_NAMES = (
    "health",
    "lesson_created",
    "upload",
    "transcode",
    "captions",
    "chapters",
    "slides",
    "lesson_json",
    "status_list",
    "cleanup",
)
EXIT = {PASS: 0, FAIL: 1, NOT_RUN: 2}


@dataclass
class Step:
    name: str
    status: str = NOT_RUN
    detail: str = ""


@dataclass
class Report:
    steps: dict[str, Step] = field(
        default_factory=lambda: {n: Step(n) for n in STEP_NAMES}
    )
    refused: bool = (
        False  # the test could not start, so the overall status is `not run`
    )

    def set(self, name: str, status: str, detail: str) -> None:
        self.steps[name] = Step(name, status, detail)

    @property
    def status(self) -> str:
        if self.refused:
            return NOT_RUN
        return FAIL if any(s.status == FAIL for s in self.steps.values()) else PASS

    def all_not_run(self, detail: str) -> None:
        self.steps = {n: Step(n, NOT_RUN, detail) for n in STEP_NAMES}

    def to_json(self) -> str:
        steps = [
            {"name": s.name, "status": s.status, "detail": s.detail}
            for s in self.steps.values()
        ]
        return json.dumps(
            {"status": self.status, "steps": steps}, separators=(",", ":")
        )
