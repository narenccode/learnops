"""OPS-02: every VIDEO_ variable that the code or the Compose file reads is listed in .env.example."""

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
VARIABLE = re.compile(r"\bVIDEO_[A-Z0-9_]+\b")


def listed_in_env_example() -> set[str]:
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    return {
        m.group(1) for m in re.finditer(r"^(VIDEO_[A-Z0-9_]+)=", text, re.MULTILINE)
    }


def read_by_the_module() -> set[str]:
    found: set[str] = set()
    for path in (REPO / "modules/video/video").glob("*.py"):
        found |= set(VARIABLE.findall(path.read_text(encoding="utf-8")))
    compose = REPO / "compose.yaml"
    if compose.exists():
        found |= set(VARIABLE.findall(compose.read_text(encoding="utf-8")))
    return found


def test_the_module_reads_at_least_one_variable() -> None:
    assert (
        read_by_the_module()
    ), "the scan found nothing, so the test below would prove nothing"


def test_every_variable_the_module_reads_is_in_env_example() -> None:
    missing = read_by_the_module() - listed_in_env_example()
    assert not missing, f"Add these to .env.example: {sorted(missing)}"


def test_env_example_holds_no_secret_for_this_module() -> None:
    # OPS-02 / C-06: nothing the skeleton reads is a secret, so no value may look like one.
    text = (REPO / ".env.example").read_text(encoding="utf-8")
    for line in text.splitlines():
        if line.startswith("VIDEO_"):
            name = line.split("=", 1)[0]
            assert not re.search(r"KEY|SECRET|TOKEN|PASSWORD", name), name
