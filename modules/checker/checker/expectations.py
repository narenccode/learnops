"""Role expectations: what each role must see and must not see in one course (FR-C-07).

The file is untrusted input (design 9.2): it is read as plain data, checked against its schema,
and refused as a whole before any browser opens. Error texts name fields, never values.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from . import messages
from .errors import UsageError
from .yaml_safe import YamlProblem, read_yaml

ROLES = ("visitor", "non_member", "learner", "mentor", "administrator")
SCREENS = ("phone", "laptop", "half-screen")
KINDS = ("must_see", "must_not_see")
MAX_BYTES = 64 * 1024
SCHEMA_FILE = (
    Path(__file__).resolve().parents[1] / "schemas" / "role-expectations.v1.schema.json"
)


@dataclass(frozen=True)
class Cell:
    """The checks of one role on one screen profile."""

    must_see: tuple[str, ...]
    must_not_see: tuple[str, ...]


@dataclass(frozen=True)
class Expectations:
    course: str
    cells: dict[tuple[str, str], Cell]


def load_expectations(path: Path) -> Expectations:
    try:
        document = read_yaml(path, max_bytes=MAX_BYTES, aliases=False)
    except YamlProblem as problem:
        raise UsageError(
            messages.ERR_EXPECT_READ.format(path=path, reason=problem)
        ) from None
    schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(document),
        key=lambda error: [str(part) for part in error.absolute_path],
    )
    if errors:
        field, problem_text = _describe(errors[0])
        raise UsageError(
            messages.ERR_EXPECT_FIELD.format(
                path=path, field=field, problem=problem_text
            )
        )
    assert isinstance(document, dict)  # the schema requires a mapping
    return Expectations(document["course"], _cells(path, document["expectations"]))


def _shape(text: str) -> str:
    """Two spellings that differ only in case or spacing would be found on the same page."""
    return " ".join(text.split()).casefold()


def _describe(error: ValidationError) -> tuple[str, str]:
    field = ""
    for part in error.absolute_path:
        field += f"[{part}]" if isinstance(part, int) else f".{part}"
    field = field.lstrip(".") or messages.EXPECT_TOP_LEVEL
    instance: Any = error.instance
    schema: Any = error.schema
    if error.validator == "additionalProperties":
        unknown = [str(k)[:40] for k in instance if k not in schema["properties"]]
        return field, messages.EXPECT_UNKNOWN_KEY.format(keys=", ".join(unknown))
    if error.validator == "required":
        absent = [k for k in schema["required"] if k not in instance]
        return field, messages.EXPECT_MISSING_KEY.format(keys=", ".join(absent))
    return field, messages.EXPECT_BAD_VALUE.format(rule=error.validator)


def _cells(path: Path, entries: list[Mapping[str, Any]]) -> dict[tuple[str, str], Cell]:
    # A dict keeps the first-written order and drops a text listed twice.
    found: dict[tuple[str, str, str], dict[str, None]] = {}
    for entry in entries:
        for screen in entry.get("screens", SCREENS):
            for kind in KINDS:
                texts = found.setdefault((entry["role"], screen, kind), {})
                texts.update(dict.fromkeys(entry.get(kind, ())))
    cells: dict[tuple[str, str], Cell] = {}
    for role in ROLES:
        for screen in SCREENS:
            see, not_see = (
                tuple(found.get((role, screen, kind), ())) for kind in KINDS
            )
            for kind, listed in zip(KINDS, (see, not_see), strict=True):
                if not listed:
                    raise UsageError(
                        messages.ERR_EXPECT_UNCOVERED.format(
                            path=path, role=role, screen=screen, kind=kind
                        )
                    )
            if {_shape(t) for t in see} & {_shape(t) for t in not_see}:
                raise UsageError(
                    messages.ERR_EXPECT_BOTH.format(path=path, role=role, screen=screen)
                )
            cells[role, screen] = Cell(see, not_see)
    return cells
