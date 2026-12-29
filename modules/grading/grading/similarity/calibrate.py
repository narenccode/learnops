"""`python -m grading.similarity.calibrate` (design §3.1): score the calibration pairs and report.

    PAIRS_FOLDER [--split dev|test] [--k 5,7,9] [--window 4] [--threshold-code T] [--marker FILE]
                 [--config FILE] [--check | --dry-run]

PAIRS_FOLDER is what `testdata/b8-7-code-similarity/make_pairs.py` wrote. It fingerprints each pair's two
repositories with the real code fingerprint library and prints one JSON report, and never runs any code.

* `dev` (the default) scores the development pairs for each k and says, per k, the lowest threshold at which
  no unrelated pair and no boilerplate pair (the starter file listed) is flagged, and the share of copied
  pairs (renamed, reordered, partial) found at that threshold and at the current default.
* `test` is for once, after the thresholds are frozen: it needs `--threshold-code`, uses one k and the
  current window, reports the share of copies found and the false flags, and writes the marker file. A second
  run is refused while the marker exists. The guide decides whether to run it again.

`--dry-run` lists what would be read and writes nothing; `--check` only sees that the index and the pair
folders can be read. The only file ever written is the marker of a test run; undo: delete the marker (the
refusal then lifts, so a deletion should be explained to the guide).
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .. import messages
from ..config import load_config
from ..errors import UsageError
from .code_fingerprint import fingerprint_tree
from .fingerprint import FingerprintError, Method, containment
from .settings import SimilaritySettings

EXIT_OK, EXIT_PROBLEMS, EXIT_ERROR = 0, 1, 2
COPY_CLASSES = ("renamed", "reordered", "partial")
NEGATIVE_CLASSES = ("unrelated", "boilerplate")
DEFAULT_KS = (5, 7, 9)
MARKER_NAME = "test-split-used.json"
CONFIG_KEYS = {
    "split": str,
    "k": str,
    "window": str,
    "threshold-code": str,
    "marker": str,
    "dry-run": bool,
    "check": bool,
}


class CalibrationError(Exception):
    """A problem with the pairs folder; the text is the user-facing message."""


def read_index(folder: Path) -> dict[str, Any]:
    try:
        index = json.loads((folder / "index.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CalibrationError(
            messages.CALIBRATE_NO_INDEX.format(path=folder)
        ) from None
    try:
        for pair in index["pairs"]:
            if (
                pair["class"] not in (*COPY_CLASSES, *NEGATIVE_CLASSES)
                or pair["split"] not in ("dev", "test")
                or not all(isinstance(pair[key], str) for key in ("id", "a", "b"))
            ):
                raise ValueError("a pair is wrong")
        if not all(isinstance(h, str) for h in index["starter_hashes"]):
            raise ValueError("starter_hashes")
    except (KeyError, TypeError, ValueError) as error:
        raise CalibrationError(
            messages.CALIBRATE_BAD_INDEX.format(path=folder, why=type(error).__name__)
        ) from None
    for pair in index["pairs"]:
        for side in ("a", "b"):
            target = (folder / pair[side]).resolve()
            if not target.is_dir() or folder.resolve() not in target.parents:
                raise CalibrationError(
                    messages.CALIBRATE_MISSING_FOLDER.format(folder=pair[side])
                )
    return index  # type: ignore[no-any-return]


def _score(
    folder: Path, pair: dict[str, Any], method: Method, starters: frozenset[str]
) -> float | None:
    """The pair's score, or None when a side could not be fingerprinted (never read as zero)."""
    try:
        a = fingerprint_tree(
            folder / pair["a"], method, starter_hashes=starters
        ).fingerprint
        b = fingerprint_tree(
            folder / pair["b"], method, starter_hashes=starters
        ).fingerprint
    except FingerprintError:
        return None
    return containment(a, b)


def _summary(scores: list[float | None]) -> dict[str, Any]:
    real = [s for s in scores if s is not None]
    if not real:
        return {"n": len(scores), "not_checked": len(scores)}
    return {
        "n": len(scores),
        "not_checked": len(scores) - len(real),
        "min": round(min(real), 3),
        "median": round(statistics.median(real), 3),
        "max": round(max(real), 3),
    }


def _share(scores: list[float | None], threshold: float) -> float:
    """The share of pairs flagged at `threshold`; a pair that was not checked counts as not found."""
    return round(
        sum(1 for s in scores if s is not None and s >= threshold) / len(scores), 3
    )


def lowest_clean_threshold(negatives: list[float]) -> float:
    """The lowest threshold (to two places) that flags none of `negatives`: one step above the highest."""
    highest = max(negatives, default=0.0)
    return round(
        (int(round(highest * 100, 6)) + 1) / 100, 2
    )  # round() first: 0.29 * 100 is 28.999...


def _by_class(
    folder: Path, pairs: list[dict[str, Any]], method: Method, starters: frozenset[str]
) -> dict[str, list[float | None]]:
    out: dict[str, list[float | None]] = {}
    for pair in pairs:
        out.setdefault(pair["class"], []).append(_score(folder, pair, method, starters))
    return out


def develop(
    folder: Path, index: dict[str, Any], ks: Sequence[int], window: int, default: float
) -> dict[str, Any]:
    pairs = [p for p in index["pairs"] if p["split"] == "dev"]
    starters = frozenset(index["starter_hashes"])
    results = []
    for k in ks:
        method = Method(k, window)
        scored = _by_class(folder, pairs, method, starters)
        unlisted = _by_class(
            folder,
            [p for p in pairs if p["class"] == "boilerplate"],
            method,
            frozenset(),
        )
        negatives = [
            s for c in NEGATIVE_CLASSES for s in scored.get(c, []) if s is not None
        ]
        threshold = lowest_clean_threshold(negatives)
        results.append(
            {
                "k": k,
                "window": window,
                "classes": {c: _summary(v) for c, v in scored.items()},
                "boilerplate_starter_not_listed": _summary(
                    unlisted.get("boilerplate", [])
                ),
                "lowest_clean_threshold": threshold,
                "found_at_lowest_clean": {
                    c: _share(scored[c], threshold) for c in COPY_CLASSES if c in scored
                },
                "found_at_default": {
                    c: _share(scored[c], default) for c in COPY_CLASSES if c in scored
                },
                "false_flags_at_default": sum(
                    1
                    for c in NEGATIVE_CLASSES
                    for s in scored.get(c, [])
                    if s is not None and s >= default
                ),
            }
        )
    return {"split": "dev", "default_threshold": default, "methods": results}


def test_once(
    folder: Path,
    index: dict[str, Any],
    k: int,
    window: int,
    threshold: float,
    marker: Path,
) -> dict[str, Any]:
    pairs = [p for p in index["pairs"] if p["split"] == "test"]
    starters = frozenset(index["starter_hashes"])
    scored = _by_class(folder, pairs, Method(k, window), starters)
    report = {
        "split": "test",
        "k": k,
        "window": window,
        "threshold_code": threshold,
        "classes": {c: _summary(v) for c, v in scored.items()},
        "found": {c: _share(scored[c], threshold) for c in COPY_CLASSES if c in scored},
        "false_flags": sum(
            1
            for c in NEGATIVE_CLASSES
            for s in scored.get(c, [])
            if s is not None and s >= threshold
        ),
        "not_checked": sum(_summary(v).get("not_checked", 0) for v in scored.values()),
    }
    marker.write_text(
        json.dumps(
            {"used_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), **report},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return report


def _apply_config(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    try:
        settings = load_config(args.config, CONFIG_KEYS)
    except UsageError as error:
        parser.error(str(error))
    for name in ("split", "k", "window", "threshold-code", "marker"):
        attribute = name.replace("-", "_")
        if getattr(args, attribute) is None and name in settings:
            setattr(args, attribute, str(settings[name]))
    chosen = args.dry_run or args.check
    if args.dry_run is None:
        args.dry_run = not chosen and bool(settings.get("dry-run"))
    if args.check is None:
        args.check = not chosen and bool(settings.get("check"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score the code-similarity calibration pairs."
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--split", choices=("dev", "test"))
    parser.add_argument(
        "--k",
        help="k values, comma separated (development default 5,7,9; test: one value, default 7)",
    )
    parser.add_argument("--window", help="winnowing window (default 4)")
    parser.add_argument(
        "--threshold-code", help="the frozen threshold to test (test split only)"
    )
    parser.add_argument(
        "--marker",
        help=f"where a test run is recorded (default <folder>/{MARKER_NAME})",
    )
    switch = argparse.BooleanOptionalAction
    parser.add_argument(
        "--dry-run", action=switch, help="list what would be read, write nothing"
    )
    parser.add_argument(
        "--check",
        action=switch,
        help="see that the index and the pair folders can be read",
    )
    parser.add_argument(
        "--config", type=Path, help="YAML file with these options as keys"
    )
    args = parser.parse_args(argv)
    if args.config is not None:
        _apply_config(parser, args)
    if args.dry_run and args.check:
        parser.error("use --dry-run or --check, not both")
    split = args.split or "dev"
    defaults = SimilaritySettings()
    try:
        window = int(args.window) if args.window is not None else defaults.method.window
        ks = (
            [int(part) for part in args.k.split(",")]
            if args.k
            else ([defaults.method.k] if split == "test" else list(DEFAULT_KS))
        )
        for k in ks:
            Method(k, window)
        threshold = (
            float(args.threshold_code) if args.threshold_code is not None else None
        )
    except ValueError:
        parser.error(messages.CALIBRATE_BAD_K)
    if threshold is not None and not 0 < threshold <= 1:
        parser.error("--threshold-code must be above 0 and at most 1")
    if split == "dev" and threshold is not None:
        parser.error(messages.CALIBRATE_DEV_REFUSES_THRESHOLD)
    if split == "test" and threshold is None:
        parser.error(messages.CALIBRATE_TEST_NEEDS_THRESHOLD)
    if split == "test" and len(ks) != 1:
        parser.error(messages.CALIBRATE_TEST_ONE_METHOD)
    folder = args.folder
    marker = Path(args.marker) if args.marker else folder / MARKER_NAME
    try:
        index = read_index(folder)
    except CalibrationError as error:
        print(str(error), file=sys.stderr)
        return EXIT_ERROR
    chosen = [p for p in index["pairs"] if p["split"] == split]
    if args.check:
        print(json.dumps({"ok": True, "pairs": len(chosen), "split": split}))
        return EXIT_OK
    if split == "test" and marker.exists():
        print(messages.CALIBRATE_TEST_USED.format(marker=marker), file=sys.stderr)
        return EXIT_PROBLEMS
    if args.dry_run:
        print(
            json.dumps(
                {
                    "ok": True,
                    "would_score": len(chosen),
                    "split": split,
                    "k": ks,
                    "window": window,
                    "would_write": str(marker) if split == "test" else None,
                }
            )
        )
        return EXIT_OK
    report = (
        test_once(folder, index, ks[0], window, threshold or 0.0, marker)
        if split == "test"
        else develop(folder, index, ks, window, defaults.threshold_code)
    )
    print(json.dumps(report, indent=2))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
