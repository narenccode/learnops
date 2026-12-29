"""FR-V-06, FR-V-07, B6.2, OPS-01: the worker gets the feature flags and the step time limit from `.env`, so a
plain install can change them. Unset or empty means the code's own default: an empty FEATURE_LOWRES_360P
would fail the transcode step, and an empty FEATURE_SLIDE_INDEX would make the worker skip the slides."""

from pathlib import Path

import pytest
import yaml

from video.config import DEFAULT_STEP_TIMEOUT_SECONDS
from video.jobs.pipeline import FLAGS

REPO = Path(__file__).resolve().parents[3]

DEFAULTS = {
    "FEATURE_SUMMARIES": FLAGS["summary"][1],
    "FEATURE_SLIDE_INDEX": FLAGS["slides"][1],
    "FEATURE_LOWRES_360P": "false",  # transcode/config.py, `_flag`
    "VIDEO_STEP_TIMEOUT_SECONDS": f"{DEFAULT_STEP_TIMEOUT_SECONDS:.0f}",
    "FEATURE_CHECKPOINTS": "false",  # checkpoints/drafting.py `enabled`: only "true" turns it on (FR-V-14)
}


@pytest.mark.parametrize("name", DEFAULTS)
def test_the_worker_passes_the_setting_with_the_codes_default(name: str) -> None:
    document = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    env = document["services"]["video-worker"]["environment"]
    # `:-` (not `-`): an empty value in .env gets the default too.
    assert env.get(name) == f"${{{name}:-{DEFAULTS[name]}}}"


@pytest.mark.parametrize(
    "name", ["VIDEO_CHECKPOINT_QUESTIONS", "VIDEO_CHECKPOINT_INPUT_BUDGET"]
)
def test_the_worker_passes_the_checkpoint_settings_empty_so_the_code_default_applies(
    name: str,
) -> None:
    document = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    env = document["services"]["video-worker"]["environment"]
    assert env.get(name) == f"${{{name}:-}}"
