"""The similarity settings from the environment (design §3.1, §6.3; PRD FR-G-04). None is a secret.

The values are provisional: the calibration set (design §3.1 "Calibration") fixes them, and a
change of `k` or the window gives a new `method_version`, so old fingerprints are never compared
with new ones.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from .. import messages
from ..jobs.queue import SettingsError, whole_number
from .fingerprint import Method

# name: (default, lowest, highest).
_WHOLE: Final = {
    "GRADING_SIMILARITY_K": (7, 3, 50),
    "GRADING_SIMILARITY_WINDOW": (4, 1, 100),
    # Q49 (guide, 20 Dec 2026): above it a cohort is "not checked"; pairs grow with its square.
    "GRADING_SIMILARITY_MAX_COHORT": (200, 2, 1000),
}
# name: default. A threshold is a share of fingerprints, above 0 and at most 1. The code value is the
# frozen 0.30 (the guide's rule, #112 8169335074): 0.24 is the lowest clean value on the development pairs,
# plus a margin. The report value is still provisional.
_THRESHOLDS: Final = {
    "GRADING_SIMILARITY_THRESHOLD_CODE": 0.3,
    "GRADING_SIMILARITY_THRESHOLD_REPORT": 0.4,
}
# ASCII only, at most three decimals: "0.45", "1", "1.0". Not "1e-1", ".5" or " 0.5".
_FRACTION: Final = re.compile(r"(?:0|1)(?:\.[0-9]{1,3})?")


@dataclass(frozen=True)
class SimilaritySettings:
    method: Method = field(default_factory=lambda: Method(k=7, window=4))
    threshold_code: float = 0.3
    threshold_report: float = 0.4
    max_cohort: int = 200

    def threshold(self, kind: str) -> float:
        if kind == "code":
            return self.threshold_code
        if kind == "report":
            return self.threshold_report
        raise ValueError("kind must be 'code' or 'report'")


def load_similarity_settings(environ: Mapping[str, str]) -> SimilaritySettings:
    """`SettingsError` names a setting that is wrong, never its value."""
    return SimilaritySettings(
        method=Method(
            k=whole_number("GRADING_SIMILARITY_K", environ, _WHOLE),
            window=whole_number("GRADING_SIMILARITY_WINDOW", environ, _WHOLE),
        ),
        threshold_code=_fraction("GRADING_SIMILARITY_THRESHOLD_CODE", environ),
        threshold_report=_fraction("GRADING_SIMILARITY_THRESHOLD_REPORT", environ),
        max_cohort=whole_number("GRADING_SIMILARITY_MAX_COHORT", environ, _WHOLE),
    )


def _fraction(name: str, environ: Mapping[str, str]) -> float:
    default = _THRESHOLDS[name]
    raw = environ.get(name)
    if raw is None:
        return default
    if _FRACTION.fullmatch(raw) and 0 < float(raw) <= 1:
        return float(raw)
    raise SettingsError(
        messages.SIMILARITY_THRESHOLD_RANGE.format(name=name, default=default)
    )
