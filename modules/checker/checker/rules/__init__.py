"""The rule engine's rules that need only a B2 course model (FR-C-03; checker design §3.4).

`run_rules` validates the model against B2 first, then returns one result per rule and item it
applies to. CK-06 to CK-08 and CK-10 to CK-12 are built. The other CK rules are not, so an empty list of
findings does not say that a course passes the checker.
"""

from collections.abc import Callable, Collection, Mapping
from functools import partial
from typing import Any

from contracts import ValidationReport, validate_course_model

from .ck06 import ck06
from .ck07 import ck07
from .ck08 import ck08
from .ck10 import ck10
from .ck11 import ck11
from .ck12 import ck12
from .result import Result, State

__all__ = ["InvalidModel", "Result", "State", "run_rules"]


class InvalidModel(Exception):
    """The model is not a valid B2 course model, so no rule may judge it (PRD B.0 rule 4)."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("; ".join(issue.message for issue in report.errors))
        self.report = report


def run_rules(
    model: Mapping[str, Any],
    reference: Mapping[str, Any] | None = None,
    protected_idnumbers: Collection[str] = (),
) -> list[Result]:
    """Results in rule order, then in the order of the course.

    `reference` is the template course's model and `protected_idnumbers` are the ones a site adds
    to the two defaults; only CK-07 reads them.
    """
    for document in (model, reference):
        if document is None:
            continue
        report = validate_course_model(document)
        if not report.ok:
            raise InvalidModel(report)
    rules: tuple[Callable[[Mapping[str, Any]], list[Result]], ...] = (
        ck06,
        partial(ck07, reference=reference, protected_idnumbers=protected_idnumbers),
        ck08,
        ck10,
        ck11,
        ck12,
    )
    return [result for rule in rules for result in rule(model)]
