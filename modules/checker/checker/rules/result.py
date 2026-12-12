"""What a rule says about one item (checker design §3.4 "Report state per rule", §3.6)."""

from dataclasses import dataclass
from enum import StrEnum


class State(StrEnum):
    PASS = "pass"
    FINDING = "finding"
    NOT_CHECKED = "not checked"
    # CK-01 only: unreachable, but another finding is the cause, so it is not counted (§3.6)
    EXPLAINED = "unreachable, explained"


@dataclass(frozen=True)
class Item:
    """The section or activity judged, as the report names it."""

    section: int
    idnumber: str | None
    title: str | None


@dataclass(frozen=True)
class Result:
    rule: str
    state: State
    item: Item | None  # None: the course as a whole (CK-03)
    message: str | None = None  # None for a pass
    fix_hint: str | None = None  # findings only
    reason_code: str | None = None  # not checked only (§3.6)
    severity: str = "error"  # every v1 rule is an error (§12 item 12)
    explained_by: tuple[str, ...] = ()
