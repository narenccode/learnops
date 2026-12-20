"""Similarity fingerprints (design §3.1; FR-G-04). All texts here are made up for the tests."""

from __future__ import annotations

import ast
import hashlib
import random
import sys
from pathlib import Path

import pytest

from grading.similarity import fingerprint as fp
from grading.similarity.fingerprint import (
    Fingerprint,
    FingerprintError,
    Mark,
    Method,
    containment,
    matched_lines,
    report_fingerprint,
    winnow,
)

METHOD = Method(k=5, window=4)

REPORT = """Our team built a small library app for the village school.
We chose a simple design: one page lists the books, another records loans.
Testing showed that the loan page failed when two pupils borrowed the same book.
We fixed it by checking the stock before saving, and the tests now pass.
Next we would add reminders for late returns and a printable report."""

OTHER_REPORT = """The weather station measures rain and wind every ten minutes.
It sends readings over radio to a laptop in the staff room.
The hardest part was keeping the batteries warm during the cold nights.
A solar panel now charges them, and readings arrive without gaps."""

# --- the method -----------------------------------------------------------------------------------


def test_the_method_version_names_k_and_window() -> None:
    assert Method(k=7, window=4).version == "winnow1-k7-w4"


@pytest.mark.parametrize("k, window", [(2, 4), (51, 4), (7, 0), (7, 101)])
def test_the_method_rejects_values_outside_the_documented_ranges(
    k: int, window: int
) -> None:
    with pytest.raises(ValueError):
        Method(k=k, window=window)


def test_the_method_accepts_each_range_endpoint() -> None:
    assert Method(k=3, window=1).version == "winnow1-k3-w1"
    assert Method(k=50, window=100).version == "winnow1-k50-w100"


def test_the_hash_is_the_same_in_every_process_and_below_2_to_the_48() -> None:
    assert fp.gram_hash(["def", "V", "("]) == fp.gram_hash(["def", "V", "("])
    expected = int.from_bytes(
        hashlib.blake2b("def\x1fV\x1f(".encode(), digest_size=6).digest(), "big"
    )
    assert fp.gram_hash(["def", "V", "("]) == expected < 2**48
    assert fp.gram_hash(["ab", "c"]) != fp.gram_hash(["a", "bc"])


def test_winnowing_keeps_the_rightmost_minimum_of_each_window_once() -> None:
    assert winnow([77, 74, 42, 17, 98, 50, 17, 98, 8, 88], 4) == [3, 6, 8]
    assert winnow([5, 5, 5, 5, 5], 3) == [2, 3, 4]
    assert winnow([], 4) == []
    assert winnow([9, 3, 7], 4) == [1]  # shorter than a window: its smallest hash


def test_a_shared_run_of_k_plus_window_minus_one_tokens_always_shares_a_mark() -> None:
    rng = random.Random(2026)
    method = Method(k=4, window=5)
    for _ in range(200):
        words = [f"w{rng.randrange(40)}" for _ in range(rng.randrange(30, 80))]
        start = rng.randrange(0, len(words) - 8)
        shared = words[start : start + method.k + method.window - 1]
        noise = [f"x{rng.randrange(40)}" for _ in range(20)]
        first = report_fingerprint(" ".join(words), method)
        second = report_fingerprint(" ".join(noise + shared + noise), method)
        assert first.hashes & second.hashes


# --- reports ------------------------------------------------------------------------------------


def test_the_same_report_is_fully_contained_and_spacing_case_and_punctuation_do_not_count() -> (
    None
):
    a = report_fingerprint(REPORT, METHOD)
    b = report_fingerprint(
        REPORT.upper().replace(",", " ;  ").replace(".", "!"), METHOD
    )
    assert a.marks and a.hashes == b.hashes
    assert containment(a, b) == 1.0


def test_unrelated_reports_share_nothing() -> None:
    assert (
        containment(
            report_fingerprint(REPORT, METHOD), report_fingerprint(OTHER_REPORT, METHOD)
        )
        == 0.0
    )


def test_a_copied_paragraph_inside_a_longer_report_scores_high() -> None:
    copied = REPORT.splitlines()[2] + "\n" + REPORT.splitlines()[3]
    longer = OTHER_REPORT + "\n" + copied + "\nWe also painted the box green."
    score = containment(
        report_fingerprint(copied, METHOD), report_fingerprint(longer, METHOD)
    )
    assert score == 1.0  # every hash of the copied part is in the longer report


def test_a_report_shorter_than_k_words_has_no_fingerprint_and_scores_zero() -> None:
    short = report_fingerprint("Too short.", METHOD)
    assert short.marks == ()
    assert containment(short, report_fingerprint(REPORT, METHOD)) == 0.0


def test_report_marks_carry_the_line_where_their_words_start() -> None:
    marks = report_fingerprint(REPORT, METHOD).marks
    assert {m.path for m in marks} == {"report"}
    assert {m.line for m in marks} <= {1, 2, 3, 4, 5}
    assert max(m.line for m in marks) >= 4


# --- storing and comparing ----------------------------------------------------------------------


def test_the_stored_form_round_trips_and_holds_no_text() -> None:
    original = report_fingerprint(REPORT, METHOD)
    stored = original.to_json()
    assert original.marks and Fingerprint.from_json(stored) == original
    assert "library" not in str(stored) and "pupils" not in str(stored)


@pytest.mark.parametrize(
    "value",
    [
        [],
        {},
        {"hashes": {}},
        {"hashes": [[1, "a.py"]]},
        {"hashes": [["1", "a.py", 2]]},
        {"hashes": [[True, "a.py", 2]]},
        {"hashes": [[1, 2, 3]]},
        {"hashes": [], "text": "x"},
    ],
)
def test_a_stored_value_of_another_shape_is_refused(value: object) -> None:
    with pytest.raises(FingerprintError) as refused:
        Fingerprint.from_json(value)
    assert refused.value.code == "bad_fingerprint"


def test_containment_is_the_larger_ratio_and_zero_for_an_empty_side() -> None:
    a = Fingerprint(tuple(Mark(h, "a", 1) for h in (1, 2, 3, 4)))
    b = Fingerprint(tuple(Mark(h, "b", 1) for h in (3, 4)))
    assert containment(a, b) == containment(b, a) == 1.0
    c = Fingerprint(tuple(Mark(h, "c", 1) for h in (4, 9, 10, 11)))
    assert containment(a, c) == 0.25
    assert containment(a, Fingerprint(())) == 0.0


def test_matched_lines_joins_nearby_lines_per_file() -> None:
    side = Fingerprint(
        (
            Mark(1, "a.py", 3),
            Mark(2, "a.py", 4),
            Mark(3, "a.py", 6),
            Mark(4, "a.py", 20),
            Mark(5, "b.py", 1),
            Mark(9, "b.py", 2),
        )
    )
    other = Fingerprint(tuple(Mark(h, "x", 1) for h in (1, 2, 3, 4, 5)))
    assert matched_lines(side, other) == {"a.py": [(3, 6), (20, 20)], "b.py": [(1, 1)]}


def test_the_fingerprint_module_imports_only_the_standard_library() -> None:
    # The sandbox image copies this one file; an import of grading or a package would break it.
    tree = ast.parse(Path(fp.__file__).read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "no relative imports"
            names.add((node.module or "").split(".")[0])
    assert names <= set(sys.stdlib_module_names) | {"__future__"}
