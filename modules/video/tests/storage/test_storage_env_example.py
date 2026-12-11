"""OPS-02: every MEDIA_ variable the shared storage adapter reads for Video is listed in .env.example,
and the two S3 keys hold only a placeholder there."""

import re
from pathlib import Path

from media_storage.config import variable_names

REPO = Path(__file__).resolve().parents[4]


def listed() -> dict[str, str]:
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    return {
        m.group(1): m.group(2).split("#")[0].strip()
        for m in re.finditer(r"^(MEDIA_[A-Z0-9_]+)=(.*)$", text, re.MULTILINE)
    }


def test_the_adapter_reads_the_media_variables_for_video() -> None:
    assert {"MEDIA_STORAGE", "MEDIA_ROOT", "MEDIA_S3_BUCKET"} <= set(
        variable_names("MEDIA")
    )


def test_every_variable_the_adapter_reads_is_in_env_example() -> None:
    missing = set(variable_names("MEDIA")) - set(listed())
    assert not missing, f"Add these to .env.example: {sorted(missing)}"


def test_the_secret_variables_hold_a_placeholder_only() -> None:
    values = listed()
    for name in ("MEDIA_S3_ACCESS_KEY", "MEDIA_S3_SECRET_KEY"):
        assert values[name] in ("", "CHANGE_ME"), name
