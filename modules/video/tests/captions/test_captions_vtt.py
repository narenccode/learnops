"""FR-V-04: a B5.4 transcript becomes WebVTT captions. The line limits are PROPOSED (not in the PRD)."""

import re
from typing import Any

import pytest
from video.captions.vtt import (
    MAX_CUE_SECONDS,
    MAX_LINE_CHARS,
    MAX_LINES,
    build_cues,
    check_vtt,
    to_vtt,
)

from captions_helpers import segment


def doc(*segments: dict[str, Any]) -> dict[str, Any]:
    return {"segments": list(segments)}


def test_short_segments_become_one_caption_each() -> None:
    text = to_vtt(
        doc(
            segment(0.0, 2.4, "Welcome to week one."),
            segment(2.9, 5.6, "Today we create a repository."),
        )
    )
    assert text == (
        "WEBVTT\n\n"
        "00:00:00.000 --> 00:00:02.400\nWelcome to week one.\n\n"
        "00:00:02.900 --> 00:00:05.600\nToday we create a repository.\n"
    )
    assert check_vtt(text) is None


def test_no_segments_gives_only_the_header() -> None:
    assert to_vtt(doc()) == "WEBVTT\n"
    assert check_vtt("WEBVTT\n") is None


def test_empty_text_is_skipped() -> None:
    assert build_cues(doc(segment(0, 1, "  ", words=False))) == []


def test_long_segment_is_split_within_the_limits() -> None:
    words = " ".join(f"word{i}" for i in range(80))
    cues = build_cues(doc(segment(0.0, 40.0, words)))
    assert len(cues) > 1
    for cue in cues:
        assert len(cue.lines) <= MAX_LINES
        assert all(len(line) <= MAX_LINE_CHARS for line in cue.lines)
        assert cue.end - cue.start <= MAX_CUE_SECONDS + 1e-9
    assert " ".join(" ".join(c.lines) for c in cues) == words


def test_without_word_timings_time_is_shared_by_characters() -> None:
    words = " ".join(["abcdefghij"] * 12)  # 131 characters: more than two lines
    cues = build_cues(doc(segment(10.0, 16.0, words, words=False)))
    assert len(cues) == 2
    assert cues[0].start == 10.0 and cues[-1].end == 16.0
    assert cues[0].end == cues[1].start


def test_a_word_longer_than_a_line_is_broken_into_line_sized_pieces() -> None:
    long_word = "x" * 100
    cues = build_cues(doc(segment(0.0, 5.0, f"see {long_word} here")))
    lines = [line for cue in cues for line in cue.lines]
    assert all(len(line) <= MAX_LINE_CHARS for line in lines)
    assert "".join(lines).replace(" ", "") == "see" + long_word + "here"
    assert check_vtt(to_vtt(doc(segment(0.0, 5.0, long_word)))) is None


def test_segments_are_sorted_and_an_overlap_is_cut() -> None:
    cues = build_cues(doc(segment(5.0, 8.0, "second"), segment(0.0, 6.0, "first")))
    assert [c.lines for c in cues] == [("first",), ("second",)]
    assert cues[0].end == 5.0


def test_a_zero_length_segment_still_gets_a_valid_time() -> None:
    text = to_vtt(doc(segment(3.0, 3.0, "hi", words=False)))
    assert check_vtt(text) is None


def test_special_characters_are_escaped() -> None:
    text = to_vtt(doc(segment(0, 1, "a < b && c --> d", words=False)))
    assert "a &lt; b &amp;&amp; c --&gt; d" in text
    assert "-->" not in text.split("\n", 3)[3]


def test_times_past_one_hour() -> None:
    text = to_vtt(doc(segment(3725.5, 3727.25, "late", words=False)))
    assert "01:02:05.500 --> 01:02:07.250" in text


def test_check_finds_broken_captions() -> None:
    assert check_vtt("hello") is not None
    assert check_vtt("WEBVTT\n\n00:00:02.000 --> 00:00:01.000\nback\n") is not None
    assert check_vtt("WEBVTT\n\nnot a time\ntext\n") is not None
    assert re.search("WEBVTT", check_vtt("") or "")


@pytest.mark.parametrize(
    "words", [True, False], ids=["word-timings", "no-word-timings"]
)
def test_a_word_or_segment_longer_than_the_limit_is_capped(words: bool) -> None:
    cues = build_cues(doc(segment(4.0, 24.0, "Sooooo", words=words)))
    assert [(c.start, c.end) for c in cues] == [(4.0, 4.0 + MAX_CUE_SECONDS)]


def test_overlapping_segments_give_captions_in_start_order() -> None:
    long_text = " ".join(f"word{i}" for i in range(40))
    cues = build_cues(doc(segment(0.0, 20.0, long_text), segment(2.0, 3.0, "aside")))
    starts = [c.start for c in cues]
    assert starts == sorted(starts)
    assert (
        check_vtt(
            to_vtt(doc(segment(0.0, 20.0, long_text), segment(2.0, 3.0, "aside")))
        )
        is None
    )
    for cue in cues:
        assert cue.end - cue.start <= MAX_CUE_SECONDS + 1e-9


def spans(*segments: dict[str, Any]) -> list[tuple[float, float, tuple[str, ...]]]:
    return [(c.start, c.end, c.lines) for c in build_cues(doc(*segments))]


def test_segments_that_start_together_share_one_caption() -> None:
    both = spans(segment(1.0, 3.0, "Yes."), segment(1.0, 4.0, "No, wait."))
    assert both == [(1.0, 4.0, ("Yes.", "No, wait."))]


def test_segments_that_start_nearly_together_are_not_cut_to_a_flash() -> None:
    both = spans(segment(1.0, 3.0, "Yes."), segment(1.02, 3.0, "No."))
    assert both == [(1.0, 3.0, ("Yes.", "No."))]


def test_short_captions_close_together_without_an_overlap_stay_separate() -> None:
    apart = spans(segment(0.0, 0.3, "Yes."), segment(0.5, 0.8, "No."))
    assert apart == [(0.0, 0.3, ("Yes.",)), (0.5, 0.8, ("No.",))]


def test_too_much_simultaneous_text_follows_one_another_without_overlap() -> None:
    first = " ".join(["alpha"] * 12)  # two full lines
    second = " ".join(["bravo"] * 12)
    cues = build_cues(
        doc(
            segment(0.0, 6.0, first, words=False),
            segment(0.0, 6.0, second, words=False),
            segment(6.0, 7.0, "next"),
        )
    )
    assert [(c.start, c.end) for c in cues] == [(0.0, 3.0), (3.0, 6.0), (6.0, 7.0)]
    assert all(len(c.lines) <= MAX_LINES for c in cues)
    assert " ".join(" ".join(c.lines) for c in cues) == f"{first} {second} next"


def test_simultaneous_captions_end_where_the_next_one_starts() -> None:
    cues = spans(
        segment(0.0, 5.0, "one"), segment(0.0, 5.0, "two"), segment(2.0, 3.0, "three")
    )
    assert cues == [(0.0, 2.0, ("one", "two")), (2.0, 3.0, ("three",))]


def test_uneven_simultaneous_captions_each_keep_the_time_limit() -> None:
    long_text = " ".join(["alpha"] * 12)  # two full lines
    cues = build_cues(
        doc(
            segment(0.0, 7.0, long_text, words=False),
            segment(0.0, 7.0, long_text, words=False),
            segment(0.9, 7.9, "ok", words=False),
        )
    )
    assert all(0 < c.end - c.start <= MAX_CUE_SECONDS + 1e-9 for c in cues)
    assert " ".join(" ".join(c.lines) for c in cues) == f"{long_text} {long_text} ok"
