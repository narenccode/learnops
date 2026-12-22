"""The result the harness reads: one JSON object as the last line of stdout, and an exit code to match."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Final

PASS, FAIL, NOT_RUN = "pass", "fail", "not run"
STEP_NAMES: Final = (
    "health",
    "session",
    "course_access",
    "fetch",
    "submissions",
    "draft",
    "write",
)
EXIT: Final = {PASS: 0, FAIL: 1, NOT_RUN: 2}


@dataclass
class Step:
    name: str
    status: str = NOT_RUN
    detail: str = ""


def _fresh() -> dict[str, Step]:
    return {name: Step(name) for name in STEP_NAMES}


@dataclass
class Report:
    steps: dict[str, Step] = field(default_factory=_fresh)
    refused: bool = (
        False  # the test could not start, so the overall status is `not run`
    )

    def set(self, name: str, status: str, detail: str) -> None:
        self.steps[name] = Step(name, status, detail)

    def all_not_run(self, detail: str) -> None:
        self.steps = {name: Step(name, NOT_RUN, detail) for name in STEP_NAMES}

    @property
    def status(self) -> str:
        if self.refused:
            return NOT_RUN
        return FAIL if any(s.status == FAIL for s in self.steps.values()) else PASS

    def to_json(self) -> str:
        steps = [
            {"name": s.name, "status": s.status, "detail": s.detail}
            for s in self.steps.values()
        ]
        return json.dumps(
            {"status": self.status, "steps": steps}, separators=(",", ":")
        )
