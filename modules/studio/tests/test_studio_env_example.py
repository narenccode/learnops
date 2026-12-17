"""OPS-02: every STUDIO_ variable that the code or the Compose file reads is listed in .env.example."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VARIABLE = re.compile(
    r"\bSTUDIO_[A-Z0-9_]*[A-Z0-9]\b"
)  # no trailing underscore: that is a prefix
# The prefix libs/media_storage builds its variable names from (STUDIO_STORAGE_ROOT and the rest). It is
# not a variable itself; test_storage_config.py checks the variables that Studio uses are listed.
PREFIXES = {"STUDIO_STORAGE"}


def listed_in_env_example() -> set[str]:
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    return {
        m.group(1) for m in re.finditer(r"^(STUDIO_[A-Z0-9_]+)=", text, re.MULTILINE)
    }


def read_by_the_module() -> set[str]:
    found: set[str] = set()
    for path in (REPO / "modules/studio/studio").glob("*.py"):
        found |= set(VARIABLE.findall(path.read_text(encoding="utf-8")))
    compose = REPO / "compose.yaml"
    if compose.exists():
        found |= set(VARIABLE.findall(compose.read_text(encoding="utf-8")))
    return found - PREFIXES


def test_the_module_reads_at_least_one_variable() -> None:
    assert (
        read_by_the_module()
    ), "the scan found nothing, so the test below would prove nothing"


def test_every_variable_the_module_reads_is_in_env_example() -> None:
    missing = read_by_the_module() - listed_in_env_example()
    assert not missing, f"Add these to .env.example: {sorted(missing)}"
