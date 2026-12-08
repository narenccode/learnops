"""`checker diff`: read two course models and print how they differ (checker design §3.7, §6.2).

Exit 0 = no difference and nothing unmatched, 1 = otherwise, 2 = it could not run. Nothing is
written, so there is nothing to undo.
"""

import json
from collections.abc import Mapping
from dataclasses import asdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from contracts import validate_course_model

from . import messages
from .compare import Comparison, Difference, compare
from .errors import UsageError
from .rules.ck12 import shown_address
from .rules.result import Item

VALUE_LIMIT = 120  # characters of one value in the text report


def run_diff(path_a: str, path_b: str, as_json: bool) -> int:
    comparison = compare(load_model(path_a), load_model(path_b))
    if as_json:
        print(json.dumps(to_json(comparison), indent=2, default=_number))
    else:
        print(to_text(comparison))
    return 0 if comparison.equal else 1


def load_model(path: str) -> Mapping[str, Any]:
    """A valid B2 model with its numbers kept exact. Errors never quote the file."""
    try:
        # Points are compared as exact decimals, never as floats (design §3.2).
        model = json.loads(Path(path).read_text(encoding="utf-8"), parse_float=Decimal)
    except OSError as error:
        raise UsageError(
            messages.DIFF_UNREADABLE.format(path=path, reason=type(error).__name__)
        ) from None
    except (ValueError, RecursionError):
        raise UsageError(messages.DIFF_NOT_JSON.format(path=path)) from None
    report = validate_course_model(model)
    if not report.ok:
        first = "/".join(str(part) for part in report.errors[0].location)
        raise UsageError(
            messages.DIFF_INVALID.format(
                path=path,
                count=len(report.errors),
                place=first or messages.DIFF_WHOLE_FILE,
            )
        )
    loaded: Mapping[str, Any] = model
    return loaded


def to_json(comparison: Comparison) -> dict[str, Any]:
    return {
        "differences": [asdict(_safe(d)) for d in comparison.differences],
        "unmatched": {
            "a": [asdict(item) for item in comparison.unmatched_a],
            "b": [asdict(item) for item in comparison.unmatched_b],
        },
        "not_compared": [asdict(entry) for entry in comparison.not_compared],
        "summary": {
            "differences": len(comparison.differences),
            "unmatched": len(comparison.unmatched_a) + len(comparison.unmatched_b),
            "not_compared": len(comparison.not_compared),
        },
    }


def to_text(comparison: Comparison) -> str:
    summary = to_json(comparison)["summary"]
    lines = [messages.DIFF_SUMMARY.format(**summary)]
    for difference in map(_safe, comparison.differences):
        template = (
            messages.DIFF_CHANGED
            if difference.kind in ("changed", "moved")
            else messages.DIFF_PRESENCE
        )
        lines.append(
            template.format(
                kind=difference.kind,
                where=_where(difference.item),
                field=difference.field,
                a=_short(difference.a),
                b=_short(difference.b),
            )
        )
    for side, items in (("a", comparison.unmatched_a), ("b", comparison.unmatched_b)):
        lines += [
            messages.DIFF_UNMATCHED.format(side=side, where=_where(item))
            for item in items
        ]
    lines += [
        messages.DIFF_SKIPPED.format(
            where=_where(entry.item), field=entry.field, reason=entry.reason
        )
        for entry in comparison.not_compared
    ]
    return "\n".join(lines)


def _safe(difference: Difference) -> Difference:
    """A media address is shown without its query or fragment, which can hold a token."""
    if difference.field != "media_refs":
        return difference
    return Difference(
        difference.kind,
        difference.item,
        difference.field,
        [shown_address(ref) for ref in difference.a],
        [shown_address(ref) for ref in difference.b],
    )


def _where(item: Item | None) -> str:
    if item is None:
        return messages.DIFF_COURSE
    return messages.DIFF_ITEM.format(
        section=item.section, name=item.idnumber or item.title or "?"
    )


def _short(value: Any) -> str:
    text = json.dumps(value, default=_number, ensure_ascii=False)
    return text if len(text) <= VALUE_LIMIT else text[:VALUE_LIMIT] + "..."


def _number(value: object) -> Any:
    if isinstance(value, Decimal):
        # Whole numbers as numbers; others as their exact text, never rounded to a float.
        return int(value) if value == value.to_integral_value() else str(value)
    raise TypeError(type(value).__name__)
