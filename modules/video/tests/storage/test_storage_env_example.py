"""OPS-02: every MEDIA_ variable the storage code reads is listed in .env.example, without a real secret."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
VARIABLE = re.compile(r"\bMEDIA_[A-Z0-9_]+\b")


def listed() -> dict[str, str]:
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    return {
        m.group(1): m.group(2).split("#")[0].strip()
        for m in re.finditer(r"^(MEDIA_[A-Z0-9_]+)=(.*)$", text, re.MULTILINE)
    }


def read_by_the_code() -> set[str]:
    found: set[str] = set()
    for path in (REPO / "modules/video/video/storage").glob("*.py"):
        found |= set(VARIABLE.findall(path.read_text(encoding="utf-8")))
    return found


def test_the_scan_finds_the_variables_the_code_reads() -> None:
    assert {"MEDIA_STORAGE", "MEDIA_ROOT", "MEDIA_S3_BUCKET"} <= read_by_the_code()


def test_every_variable_the_code_reads_is_in_env_example() -> None:
    missing = read_by_the_code() - set(listed())
    assert not missing, f"Add these to .env.example: {sorted(missing)}"


def test_the_secret_variables_hold_a_placeholder_only() -> None:
    values = listed()
    for name in ("MEDIA_S3_ACCESS_KEY", "MEDIA_S3_SECRET_KEY"):
        assert values[name] in ("", "CHANGE_ME"), name
