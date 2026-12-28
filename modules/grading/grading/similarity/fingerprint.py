"""Similarity fingerprints (design §3.1; PRD FR-G-04): word shingles of a report, and the
containment score of a pair. Code fingerprints are in `code_fingerprint.py`.

This file imports only the standard library and nothing else from `grading`, so the sandbox image can
copy it unchanged: code fingerprints will be computed inside the container, after its network is
removed and before any learner command runs (design §9.2.2). It stores and logs nothing, and what it
returns holds hashes, file paths and line numbers only, never the text.

The method is winnowing (`docs/literature-grading.md` L6): hash every k-gram, then keep the smallest
hash of every window of `window` consecutive hashes. Two texts that share a run of at least
`k + window - 1` tokens therefore share at least one kept hash. `k` and `window` are settings, and
`Method.version` records them with the method, so fingerprints of two methods are never compared.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Final

METHOD: Final = "winnow1"
REPORT_PATH: Final = "report"
_WORD: Final = re.compile(r"[^\W_]+")


class FingerprintError(ValueError):
    """The input cannot be fingerprinted; the code is the reason, never learner text."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Method:
    """k-gram length and winnowing window: the settings that make two fingerprints comparable."""

    k: int
    window: int

    def __post_init__(self) -> None:
        if not 3 <= self.k <= 50 or not 1 <= self.window <= 100:
            raise ValueError(
                "k must be between 3 and 50; window must be between 1 and 100"
            )

    @property
    def version(self) -> str:
        return f"{METHOD}-k{self.k}-w{self.window}"


@dataclass(frozen=True)
class Mark:
    """One kept hash, with where its k-gram starts, so the review view can show matched lines."""

    hash: int
    path: str
    line: int


@dataclass(frozen=True)
class Fingerprint:
    marks: tuple[Mark, ...]

    @property
    def hashes(self) -> frozenset[int]:
        return frozenset(mark.hash for mark in self.marks)

    def to_json(self) -> dict[str, Any]:
        """The value stored in `similarity_fingerprint.fingerprint`."""
        return {"hashes": [[m.hash, m.path, m.line] for m in self.marks]}

    @classmethod
    def from_json(cls, value: object) -> Fingerprint:
        """The stored value back; anything not shaped like `to_json` is refused."""
        if not isinstance(value, dict) or set(value) != {"hashes"}:
            raise FingerprintError("bad_fingerprint")
        rows = value["hashes"]
        if not isinstance(rows, list):
            raise FingerprintError("bad_fingerprint")
        marks = []
        for row in rows:
            if not (
                isinstance(row, list)
                and len(row) == 3
                and type(row[0]) is int
                and isinstance(row[1], str)
                and type(row[2]) is int
            ):
                raise FingerprintError("bad_fingerprint")
            marks.append(Mark(row[0], row[1], row[2]))
        return cls(tuple(marks))


def gram_hash(gram: Sequence[str]) -> int:
    """A hash that is the same in every process and on every machine (Python's `hash()` is not),
    and below 2**48, so it survives JSON readers that hold numbers as doubles."""
    digest = hashlib.blake2b("\x1f".join(gram).encode("utf-8"), digest_size=6)
    return int.from_bytes(digest.digest(), "big")


def winnow(hashes: Sequence[int], window: int) -> list[int]:
    """The positions kept: the smallest hash of each window, the rightmost one on a tie, each
    position once. A text shorter than one window keeps its smallest hash."""
    if not hashes:
        return []
    if len(hashes) <= window:
        return [_rightmost_min(hashes, 0, len(hashes))]
    kept: list[int] = []
    for start in range(len(hashes) - window + 1):
        chosen = _rightmost_min(hashes, start, start + window)
        if not kept or kept[-1] != chosen:
            kept.append(chosen)
    return kept


def _rightmost_min(hashes: Sequence[int], start: int, end: int) -> int:
    best = start
    for i in range(start, end):
        if hashes[i] <= hashes[best]:
            best = i
    return best


def _marks(tokens: Sequence[tuple[str, int]], path: str, method: Method) -> list[Mark]:
    """Winnowed k-grams of one file. A file with fewer than k tokens adds nothing."""
    if len(tokens) < method.k:
        return []
    hashes = []
    lines = []
    for i in range(len(tokens) - method.k + 1):
        hashes.append(gram_hash([text for text, _ in tokens[i : i + method.k]]))
        lines.append(tokens[i][1])
    return [Mark(hashes[i], path, lines[i]) for i in winnow(hashes, method.window)]


# --- reports ------------------------------------------------------------------------------------


def report_words(text: str) -> list[tuple[str, int]]:
    """Words, case-folded, with their line; punctuation and spacing do not count."""
    return [
        (word.casefold(), number)
        for number, line in enumerate(text.splitlines(), start=1)
        for word in _WORD.findall(line)
    ]


def report_fingerprint(text: str, method: Method) -> Fingerprint:
    """Word shingles of the full report text, held in memory only (§3.1)."""
    return Fingerprint(tuple(_marks(report_words(text), REPORT_PATH, method)))


# --- comparing two fingerprints -----------------------------------------------------------------


def containment(a: Fingerprint, b: Fingerprint) -> float:
    """The larger of the two containment ratios (§3.1 "Pair score"): the share of the smaller
    side's hashes found in the other. 0 when either side has none."""
    first, second = a.hashes, b.hashes
    if not first or not second:
        return 0.0
    shared = len(first & second)
    return max(shared / len(first), shared / len(second))


def matched_lines(
    side: Fingerprint, other: Fingerprint, gap: int = 2
) -> dict[str, list[tuple[int, int]]]:
    """Where `side` matches `other`: per file, line ranges whose marks are shared, with ranges at
    most `gap` lines apart joined. This is what the review view shows instead of any text."""
    shared = side.hashes & other.hashes
    lines: dict[str, set[int]] = {}
    for mark in side.marks:
        if mark.hash in shared:
            lines.setdefault(mark.path, set()).add(mark.line)
    ranges: dict[str, list[tuple[int, int]]] = {}
    for path in sorted(lines):
        merged: list[tuple[int, int]] = []
        for line in sorted(lines[path]):
            if merged and line - merged[-1][1] <= gap:
                merged[-1] = (merged[-1][0], line)
            else:
                merged.append((line, line))
        ranges[path] = merged
    return ranges
