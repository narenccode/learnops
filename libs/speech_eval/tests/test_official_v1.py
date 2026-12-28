"""Tests for the `official-v1` normalisation (decision 0002 section 7.7). Made-up text only."""

from __future__ import annotations

import pytest

from speech_eval import evaluate, load_run, render_report
from speech_eval.normalise import is_left_as_written, official_v1
from speech_eval.stats import bootstrap_interval, leftover_errors

from .test_speech_eval import make_run


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("Hello,  WORLD!", "hello world"),
        ("ＡＢＣ", "abc"),
        ("It’s 'quoted' and isn't", "it's quoted and isn't"),
        ("well-known and/or one—two", "well known and or one two"),
        ("um so uh yes erm hmm.", "so yes"),
        ("123", "one hundred twenty three"),
        ("In 2026.", "in two thousand twenty six"),
        ("0 and 45 and 100", "zero and forty five and one hundred"),
        (
            "1,000 or 999,999",
            "one thousand or nine hundred ninety nine thousand nine hundred ninety nine",
        ),
        ("3.5 then 0.05", "three point five then zero point zero five"),
        ("20% (3.5%)", "twenty percent three point five percent"),
        (
            "₹500, Rs 20, Rs. 7 and $5",
            "five hundred rupees twenty rupees seven rupees and five dollars",
        ),
        (
            "1st 2nd 3rd 12th 21st 31st",
            "first second third twelfth twenty first thirty first",
        ),
        ("20th and 30th", "twentieth and thirtieth"),
        ("3:30 and 10:05", "three thirty and ten oh five"),
        ("3:30 p.m. or 9:15am", "three thirty p m or nine fifteen a m"),
        ("I am here", "i am here"),
    ],
)
def test_official_v1_conventions(text: str, words: str) -> None:
    assert official_v1(text) == words.split()


@pytest.mark.parametrize(
    "form",
    [
        "17/12/2026",
        "10-20",
        "mp4",
        "20-minute",
        "1950s",
        "32nd",
        "40th",  # ordinals are defined from 1st to 31st only
        "2st",
        "007",
        "-5",
        "1,000,000",
        "10:00",
        "25:10",
        "$3.50",
    ],
)
def test_other_digit_forms_are_left_as_written(form: str) -> None:
    assert official_v1(f"see {form}.") == ["see", form]
    assert is_left_as_written(form)


def test_both_sides_are_normalised_alike() -> None:
    result = evaluate(
        [("lecture-01", "Twenty percent, um, of it.", "20% of it")], "official-v1"
    )
    assert result.pooled.errors == 0


@pytest.mark.parametrize(
    ("reference", "hypothesis", "forms", "errors"),
    [
        ("a b c", "a b c", (), 0),
        ("code 007 now", "code 0007 now", ("007", "0007"), 1),  # a form on both sides
        (
            "code 007 now",
            "code 007 now",
            (),
            0,
        ),  # the same form on both is not an error
        ("the code is 007", "the code is", ("007",), 1),  # deleted, reference only
        ("the code is 007", "the code is seven", ("007",), 1),  # substituted
        ("on seventeen twelve now", "on 17/12/2026 now", ("17/12/2026",), 2),
        ("x on seventeen now", "y on 17/12 now", ("17/12",), 1),
    ],
)
def test_errors_caused_by_leftover_forms_are_counted_apart(
    reference: str, hypothesis: str, forms: tuple[str, ...], errors: int
) -> None:
    found = leftover_errors(official_v1(reference), official_v1(hypothesis))
    assert (found.forms, found.errors) == (forms, errors)


def test_interval_is_repeatable_and_holds_the_pooled_wer() -> None:
    lectures = [(1, 10), (2, 10), (0, 10), (5, 10), (1, 20)]
    low, high = bootstrap_interval(lectures)
    assert (low, high) == bootstrap_interval(lectures)
    assert 0.0 <= low <= 9 / 60 <= high <= 0.5


def test_interval_needs_two_lectures() -> None:
    with pytest.raises(ValueError, match="two lectures"):
        bootstrap_interval([(1, 10)])


def test_report_states_what_was_and_was_not_computed(tmp_path) -> None:  # type: ignore[no-untyped-def]
    run = load_run(make_run(tmp_path, normaliser="official-v1"))
    assert run.errors == []
    pairs = [
        ("lecture-01", "alpha bravo", "alpha bravo"),
        ("lecture-02", "charlie on five", "charlie on 5/5"),
    ]
    report = render_report(run, evaluate(pairs, "official-v1"))
    assert "95% bootstrap interval" in report
    assert "| lecture-02 | 5/5 | 1 |" in report
    assert "Whisper" in report and "domain terms" in report
    assert "charlie" not in report
