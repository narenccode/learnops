"""Points as exact decimals (checker design §3.2, decided by the guide: no tolerance, never from a
float)."""

import json
from decimal import Decimal
from typing import Any


def parse_model(text: str) -> Any:
    """Read a course model so that `100.00000` stays the digits that were written."""
    return json.loads(text, parse_float=Decimal)


def exact(value: object) -> Decimal | None:
    """The number as a Decimal, or None when it cannot be one exactly (a float, for example)."""
    if isinstance(value, bool) or not isinstance(value, int | Decimal):
        return None
    number = Decimal(value)
    return number if number.is_finite() else None


def shown(number: Decimal) -> str:
    return format(number, "f")
