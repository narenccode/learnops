"""The shared rule library (design item 10; FR-C-03, checker design §3.4). It imports no module.

`run_rules` validates the model against B2 first, then returns one result per rule and item it
applies to. CK-01 to CK-13 are built. Read a model with `parse_model`, so that points stay
exact. `build_package_model` builds a model from a Course Studio package (FR-C-01).
"""

from collections.abc import Callable, Collection, Mapping
from datetime import date
from functools import partial
from typing import Any

from contracts import ValidationReport, validate_course_model

from .ck01 import ck01
from .ck02 import ck02
from .ck03 import ck03
from .ck04 import ck04
from .ck05 import ck05
from .ck06 import ck06
from .ck07 import ck07
from .ck08 import ck08
from .ck09 import ck09
from .ck10 import ck10
from .ck11 import ck11
from .ck12 import ck12
from .ck13 import ck13
from .numbers import parse_model
from .package import BuiltModel, PackageInvalid, build_package_model
from .result import Result, State

__all__ = [
    "BuiltModel",
    "InvalidModel",
    "PackageInvalid",
    "Result",
    "State",
    "build_package_model",
    "parse_model",
    "run_rules",
]


class InvalidModel(Exception):
    """The model is not a valid B2 course model, so no rule may judge it (PRD B.0 rule 4)."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("; ".join(issue.message for issue in report.errors))
        self.report = report


def run_rules(
    model: Mapping[str, Any],
    reference: Mapping[str, Any] | None = None,
    protected_idnumbers: Collection[str] = (),
    as_of: date | None = None,
) -> list[Result]:
    """Results in rule order, then in the order of the course.

    `reference` is the template course's model and `protected_idnumbers` are the ones a site adds
    to the two defaults. Only CK-07 reads the template; CK-07 and CK-09 read the idnumbers.
    `as_of` is the run date CK-01 judges date conditions against (design §3.5); without it, today.
    """
    for document in (model, reference):
        if document is None:
            continue
        report = validate_course_model(document)
        if not report.ok:
            raise InvalidModel(report)
    rules: tuple[Callable[[Mapping[str, Any]], list[Result]], ...] = (
        partial(ck01, as_of=as_of or date.today()),
        ck02,
        ck03,
        ck04,
        ck05,
        ck06,
        partial(ck07, reference=reference, protected_idnumbers=protected_idnumbers),
        ck08,
        partial(ck09, protected_idnumbers=protected_idnumbers),
        ck10,
        ck11,
        ck12,
        ck13,
    )
    return [result for rule in rules for result in rule(model)]
