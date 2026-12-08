"""Turn a B5.4 transcript into WebVTT captions (FR-V-04).

The limits below are PROPOSED, not set by the PRD: they follow common subtitle practice
(42 characters a line, 2 lines, 7 seconds). A caption holds text of one segment only, except
when segments start together (see _together).
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

MAX_LINE_CHARS = 42  # PROPOSED
MAX_LINES = 2  # PROPOSED
MAX_CUE_SECONDS = 7.0  # PROPOSED
# A segment may end where it starts (B5.4); WebVTT needs end after start. A caption shorter than
# SHORTEST_CUE_SECONDS cannot be seen (or rounds to nothing), so it is given MIN_CUE_SECONDS.
MIN_CUE_SECONDS = 1.0
SHORTEST_CUE_SECONDS = 0.1  # PROPOSED

HEADER = "WEBVTT"
TIMING = re.compile(
    r"^(\d{2,}):([0-5]\d):([0-5]\d)\.(\d{3}) --> (\d{2,}):([0-5]\d):([0-5]\d)\.(\d{3})$"
)


@dataclass(frozen=True)
class Token:
    start: float
    end: float
    text: str


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    lines: tuple[str, ...]


def _share_time(start: float, end: float, pieces: list[str]) -> list[Token]:
    """Give each piece a part of start..end in proportion to its length, end to end."""
    total = sum(len(p) for p in pieces)
    tokens, done = [], 0
    for piece in pieces:
        begin = start + (end - start) * done / total
        done += len(piece)
        tokens.append(Token(begin, start + (end - start) * done / total, piece))
    return tokens


def _split_long(token: Token) -> list[Token]:
    """A word longer than a line is cut into line-sized pieces, so no line is ever too long."""
    if len(token.text) <= MAX_LINE_CHARS:
        return [token]
    pieces = [
        token.text[i : i + MAX_LINE_CHARS]
        for i in range(0, len(token.text), MAX_LINE_CHARS)
    ]
    return _share_time(token.start, token.end, pieces)


def _tokens(segment: Mapping[str, Any]) -> list[Token]:
    """Timed words: the word timings when there are any, else the text with its time shared out."""
    timed = [
        Token(w["start"], w["end"], w["word"].strip())
        for w in sorted(segment["words"], key=lambda w: w["start"])
        if w["word"].strip()
    ]
    if not timed:
        words = segment["text"].split()
        timed = _share_time(segment["start"], segment["end"], words) if words else []
    return [piece for token in timed for piece in _split_long(token)]


def _fits(lines: list[str], token: Token) -> bool:
    return bool(lines) and len(lines[-1]) + 1 + len(token.text) <= MAX_LINE_CHARS


def _cues_of(tokens: list[Token]) -> list[Cue]:
    """Fill lines word by word; start a new caption when it is full or would last too long."""
    cues: list[Cue] = []
    group: list[Token] = []
    lines: list[str] = []
    for token in tokens:
        full = not _fits(lines, token) and len(lines) == MAX_LINES
        if group and (full or token.end - group[0].start > MAX_CUE_SECONDS):
            cues.append(Cue(group[0].start, group[-1].end, tuple(lines)))
            group, lines = [], []
        if _fits(lines, token):
            lines[-1] += " " + token.text
        else:
            lines.append(token.text)
        group.append(token)
    if group:
        cues.append(Cue(group[0].start, group[-1].end, tuple(lines)))
    return cues


def _bounded(cue: Cue) -> Cue:
    """The caption long enough to be seen and no longer than the limit."""
    seen = cue.end - cue.start >= SHORTEST_CUE_SECONDS
    end = cue.end if seen else cue.start + MIN_CUE_SECONDS
    # One word (or a segment without word timings) can last longer than the limit.
    return Cue(cue.start, min(end, cue.start + MAX_CUE_SECONDS), cue.lines)


def _together(cues: list[Cue]) -> list[list[Cue]]:
    """Group captions that start together: they overlap and start less than MIN_CUE_SECONDS apart,
    so cutting the earlier one would leave it on screen too briefly to read, or not at all."""
    groups: list[list[Cue]] = []
    for cue in cues:
        group = groups[-1] if groups else []
        if (
            group
            and cue.start - group[0].start < MIN_CUE_SECONDS
            and cue.start < max(c.end for c in group)
        ):
            group.append(cue)
        else:
            groups.append([cue])
    return groups


def _one_after_another(group: list[Cue], following: float | None) -> list[Cue]:
    """Show a group's lines with no overlap and no word dropped: one caption when they fit,
    otherwise captions that share the group's time in proportion to their length."""
    lines = [line for cue in group for line in cue.lines]
    blocks = [lines[i : i + MAX_LINES] for i in range(0, len(lines), MAX_LINES)]
    start = group[0].start
    end = min(max(c.end for c in group), start + MAX_CUE_SECONDS * len(blocks))
    if following is not None:
        end = min(end, following)
    shares = _share_time(start, end, ["\n".join(block) for block in blocks])
    cues = [Cue(s.start, s.end, tuple(s.text.split("\n"))) for s in shares]
    # A share by length can pass the limit when the blocks are uneven.
    return [Cue(c.start, min(c.end, c.start + MAX_CUE_SECONDS), c.lines) for c in cues]


def build_cues(transcript: Mapping[str, Any]) -> list[Cue]:
    """Captions in time order, never overlapping. Segments may arrive in any order (B5.4); empty
    text is skipped. Segments that start together keep the order they arrived in."""
    # Sorted after splitting: captions of overlapping segments interleave in time.
    cues = sorted(
        (
            _bounded(cue)
            for seg in transcript["segments"]
            for cue in _cues_of(_tokens(seg))
        ),
        key=lambda c: c.start,
    )
    groups = _together(cues)
    fixed: list[Cue] = []
    for index, group in enumerate(groups):
        following = groups[index + 1][0].start if index + 1 < len(groups) else None
        fixed.extend(_one_after_another(group, following))
    return fixed


def _time(seconds: float) -> str:
    ms = round(seconds * 1000)
    return f"{ms // 3_600_000:02d}:{ms // 60_000 % 60:02d}:{ms // 1000 % 60:02d}.{ms % 1000:03d}"


def _escape(text: str) -> str:
    # Escaping > also means "-->" can never appear in a caption's text.
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def to_vtt(transcript: Mapping[str, Any]) -> str:
    blocks = [
        f"{_time(c.start)} --> {_time(c.end)}\n"
        + "\n".join(_escape(line) for line in c.lines)
        for c in build_cues(transcript)
    ]
    return "\n\n".join([HEADER, *blocks]) + "\n"


def _seconds(parts: tuple[str, ...]) -> float:
    hours, minutes, secs, ms = (int(p) for p in parts)
    return hours * 3600 + minutes * 60 + secs + ms / 1000


def check_vtt(text: str) -> str | None:
    """The first problem in a caption file this step writes, or None. Not a full WebVTT parser."""
    if text.split("\n", 1)[0] != HEADER:
        return f"it does not start with {HEADER}"
    for number, block in enumerate(text.strip().split("\n\n")[1:], start=1):
        lines = block.split("\n")
        match = TIMING.match(lines[0])
        if match is None:
            return f"caption {number} has no valid time line"
        if _seconds(match.groups()[4:]) <= _seconds(match.groups()[:4]):
            return f"caption {number} ends before it starts"
        if len(lines) < 2:
            return f"caption {number} has no text"
    return None
