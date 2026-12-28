"""The `official-v1` text normalisation of decision 0002 section 7.7.

One function for the reference and the hypothesis alike. Digit forms become words first, while
`%`, `.`, `:` and currency symbols are still there; punctuation is removed afterwards. A digit
form that the conventions do not name is left exactly as written (only the punctuation around it
is dropped), so the errors it causes can be listed and counted. Changing any rule here is a
change of method: give it a new name and rerun the baseline.
"""

from __future__ import annotations

import re
import unicodedata

_ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen "
    "fourteen fifteen sixteen seventeen eighteen nineteen"
).split()
_TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
_ORDINALS = (
    "_ first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth "
    "thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth"
).split()
_FILLERS = frozenset({"um", "uh", "erm", "hmm"})
_SYMBOL_CURRENCY = {"₹": "rupees", "$": "dollars"}

# A whole number up to 999,999, with or without commas. A leading zero is a code, not a number.
_WHOLE = r"(?:0|[1-9]\d{0,2}(?:,\d{3})|[1-9]\d{0,5})"
_NUMBER = re.compile(rf"^(?P<whole>{_WHOLE})(?:\.(?P<decimals>\d+))?(?P<percent>%)?$")
_AMOUNT = re.compile(rf"^(?P<sign>[₹$])(?P<whole>{_WHOLE})$")
_ORDINAL = re.compile(r"^([1-9]|[12]\d|3[01])(st|nd|rd|th)$")
_TIME = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")

# Forms written as two chunks, rewritten before the text is split on whitespace.
_RS = re.compile(rf"(?<![\w.])rs\.? ?(?={_WHOLE}(?![\w]))")
_SPACED_SIGN = re.compile(r"([₹$]) (?=\d)")
_TIME_HALF = re.compile(r"(?<![\d:])(\d{1,2}:\d{2}) ?([ap])(?:\.m\.|m(?!\w))")

# Punctuation that may surround a word or number; `%` and currency signs are part of the form.
_EDGES = ".,;:!?\"'()[]{}<>“”‘’…"


def _cardinal(n: int) -> list[str]:
    if n < 20:
        return [_ONES[n]]
    if n < 100:
        return [_TENS[n // 10]] + ([_ONES[n % 10]] if n % 10 else [])
    if n < 1000:
        rest = _cardinal(n % 100) if n % 100 else []
        return [_ONES[n // 100], "hundred", *rest]
    rest = _cardinal(n % 1000) if n % 1000 else []
    return [*_cardinal(n // 1000), "thousand", *rest]


def _ordinal(n: int) -> list[str]:
    if n < 20:
        return [_ORDINALS[n]]
    tens, ones = divmod(n, 10)
    if not ones:
        return [_TENS[tens][:-1] + "ieth"]
    return [_TENS[tens], _ORDINALS[ones]]


def _suffix(n: int) -> str:
    if n % 100 in (11, 12, 13):
        return "th"
    return {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")


def _spoken(chunk: str) -> list[str] | None:
    """The words for a digit form named by the conventions, or None for any other form."""
    if match := _NUMBER.match(chunk):
        words = _cardinal(int(match["whole"].replace(",", "")))
        if match["decimals"]:
            words += ["point", *(_ONES[int(d)] for d in match["decimals"])]
        return words + (["percent"] if match["percent"] else [])
    if match := _AMOUNT.match(chunk):
        amount = _cardinal(int(match["whole"].replace(",", "")))
        return [*amount, _SYMBOL_CURRENCY[match["sign"]]]
    if match := _ORDINAL.match(chunk):
        number = int(match[1])
        return _ordinal(number) if match[2] == _suffix(number) else None
    if match := _TIME.match(chunk):
        hour, minute = int(match[1]), int(match[2])
        if minute == 0:  # not covered by the conventions
            return None
        middle = ["oh"] if minute < 10 else []
        return [*_cardinal(hour), *middle, *_cardinal(minute)]
    return None


def is_left_as_written(token: str) -> bool:
    """True for an output token that still holds a digit form."""
    return any(c.isdigit() for c in token)


def _words(chunk: str) -> list[str]:
    """Steps 5 and 6 for a chunk without digits."""
    spaced = "".join(
        " " if c == "/" or unicodedata.category(c) == "Pd" else c for c in chunk
    )
    words = []
    for part in spaced.split():
        kept = "".join(
            c for c in part if c == "'" or not unicodedata.category(c).startswith("P")
        ).strip("'")
        if kept:
            words.append(kept)
    return words


def official_v1(text: str) -> list[str]:
    """Normalise and split into words (steps 1 to 8 of the decision record)."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("’", "'").replace("‘", "'").replace("—", " ")
    text = _SPACED_SIGN.sub(r"\1", _RS.sub("₹", text))
    text = _TIME_HALF.sub(r"\1 \2 m", text)
    tokens: list[str] = []
    for chunk in text.split():
        core = chunk.strip(_EDGES)
        if not any(c.isdigit() for c in core):
            tokens += _words(chunk)
        else:
            spoken = _spoken(core)
            tokens += spoken if spoken is not None else [core]
    return [t for t in tokens if t not in _FILLERS]
