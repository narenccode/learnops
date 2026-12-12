"""The rule engine's rules that need only a B2 course model (FR-C-03; checker design §3.4).

`run_rules` validates the model against B2 first, then returns one result per rule and item it
applies to. CK-01 to CK-06 and CK-09 to CK-13 are built. CK-07 and CK-08 are not, so an empty
list of findings does not say that a course passes the checker. Read a model with
`parse_model`, so that points stay exact.
"""

from collections.abc import Callable, Mapping
from datetime import date
from typing import Any

from contracts import ValidationReport, validate_course_model

from .ck01 import ck01
from .ck02 import ck02
from .ck03 import ck03
from .ck04 import ck04
from .ck05 import ck05
from .ck06 import ck06
from .ck09 import ck09
from .ck10 import ck10
from .ck11 import ck11
from .ck12 import ck12
from .ck13 import ck13
from .numbers import parse_model
from .result import Result, State

__all__ = ["InvalidModel", "Result", "State", "parse_model", "run_rules"]

RULES: tuple[Callable[[Mapping[str, Any]], list[Result]], ...] = (
    ck02,
    ck03,
    ck04,
    ck05,
    ck06,
    ck09,
    ck10,
    ck11,
    ck12,
    ck13,
)


class InvalidModel(Exception):
    """The model is not a valid B2 course model, so no rule may judge it (PRD B.0 rule 4)."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("; ".join(issue.message for issue in report.errors))
        self.report = report


def run_rules(model: Mapping[str, Any], as_of: date | None = None) -> list[Result]:
    """Results in rule order, then in the order of the course. `as_of` is the run date that CK-01
    judges date conditions against (design §3.5); without it, today."""
    report = validate_course_model(model)
    if not report.ok:
        raise InvalidModel(report)
    reachable = ck01(model, as_of or date.today())
    return reachable + [result for rule in RULES for result in rule(model)]
