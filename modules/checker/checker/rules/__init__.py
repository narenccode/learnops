"""The rule engine's rules that need only a B2 course model (FR-C-03; checker design §3.4).

`run_rules` validates the model against B2 first, then returns one result per rule and item it
applies to. CK-06, CK-10, CK-11 and CK-12 are built. The other CK rules are not, so an empty list of
findings does not say that a course passes the checker.
"""

from collections.abc import Callable, Mapping
from typing import Any

from contracts import ValidationReport, validate_course_model

from .ck06 import ck06
from .ck10 import ck10
from .ck11 import ck11
from .ck12 import ck12
from .result import Result, State

__all__ = ["InvalidModel", "Result", "State", "run_rules"]

RULES: tuple[Callable[[Mapping[str, Any]], list[Result]], ...] = (
    ck06,
    ck10,
    ck11,
    ck12,
)


class InvalidModel(Exception):
    """The model is not a valid B2 course model, so no rule may judge it (PRD B.0 rule 4)."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("; ".join(issue.message for issue in report.errors))
        self.report = report


def run_rules(model: Mapping[str, Any]) -> list[Result]:
    """Results in rule order, then in the order of the course."""
    report = validate_course_model(model)
    if not report.ok:
        raise InvalidModel(report)
    return [result for rule in RULES for result in rule(model)]
