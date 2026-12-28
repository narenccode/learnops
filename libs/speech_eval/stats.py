"""The two statistics beside the pooled WER: leftover digit forms and the bootstrap interval."""

from __future__ import annotations

import random
from collections.abc import Sequence
from dataclasses import dataclass

from speech_eval.normalise import is_left_as_written

RESAMPLES = 10_000
SEED = 20261224  # fixed, so the same inputs give the same interval


@dataclass(frozen=True)
class Leftover:
    forms: tuple[str, ...]  # distinct forms, from either text, that caused an error
    errors: int


def _error_blocks(
    reference: Sequence[str], hypothesis: Sequence[str]
) -> list[tuple[int, list[str]]]:
    """Each run of consecutive errors as (error count, words of either text in it)."""
    n, m = len(reference), len(hypothesis)
    costs = list(range(m + 1))
    # One byte per cell: 0 match or substitution, 1 deletion, 2 insertion.
    moves = [bytearray([2]) * (m + 1)]
    for i in range(1, n + 1):
        previous, costs = costs, [i] + [0] * m
        row = bytearray([1]) * (m + 1)
        for j in range(1, m + 1):
            best = previous[j - 1] + (reference[i - 1] != hypothesis[j - 1])
            move = 0
            if previous[j] + 1 < best:
                best, move = previous[j] + 1, 1
            if costs[j - 1] + 1 < best:
                best, move = costs[j - 1] + 1, 2
            costs[j], row[j] = best, move
        moves.append(row)
    blocks: list[tuple[int, list[str]]] = []
    count = 0
    words: list[str] = []
    i, j = n, m
    while i or j:
        move = moves[i][j]
        if move == 0 and reference[i - 1] == hypothesis[j - 1]:
            if count:
                blocks.append((count, words[::-1]))
                count, words = 0, []
        else:
            count += 1
            if move != 1:
                words.append(hypothesis[j - 1])
            if move != 2:
                words.append(reference[i - 1])
        i -= move != 2
        j -= move != 1
    if count:
        blocks.append((count, words[::-1]))
    return blocks[::-1]


def leftover_errors(reference: Sequence[str], hypothesis: Sequence[str]) -> Leftover:
    """Errors in the runs of errors that contain a digit form left as written.

    One unconverted form stands for several spoken words, so the whole run around it is counted.
    A neighbouring ordinary error in the same run is counted with it.
    """
    if not any(is_left_as_written(word) for word in (*reference, *hypothesis)):
        return Leftover((), 0)
    forms: dict[str, None] = {}
    errors = 0
    for count, words in _error_blocks(reference, hypothesis):
        found = [word for word in words if is_left_as_written(word)]
        if found:
            errors += count
            forms.update(dict.fromkeys(found))
    return Leftover(tuple(forms), errors)


def bootstrap_interval(
    lectures: Sequence[tuple[int, int]],
    resamples: int = RESAMPLES,
    seed: int = SEED,
) -> tuple[float, float]:
    """95% percentile interval of the pooled WER, resampling lectures with replacement.

    `lectures` holds (errors, reference words) for each lecture.
    """
    if len(lectures) < 2:
        raise ValueError("an interval needs at least two lectures")
    rng = random.Random(seed)
    values = []
    for _ in range(resamples):
        sample = rng.choices(lectures, k=len(lectures))
        values.append(sum(e for e, _ in sample) / sum(w for _, w in sample))
    values.sort()
    return values[round(0.025 * (resamples - 1))], values[
        round(0.975 * (resamples - 1))
    ]
