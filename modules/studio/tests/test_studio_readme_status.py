"""The README says what Studio does today (review of #432: it still described a skeleton)."""

import re
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1]
README = (MODULE / "README.md").read_text(encoding="utf-8")
SOURCE = MODULE / "studio"

# Sentences that were true before the routes existed and are false now. If one of them comes back,
# somebody pasted old text; if a new pull request makes one of them true again, it removes it here.
STALE = [
    "skeleton only",
    "no stored packages",
    "no service reads or",
    "nothing writes through a route",
    "No route or command calls it",
    "still undecided",
    "stay empty until LTI sign-in exists",
    "The skeleton keeps no data",
    "must list Studio as a tool",
    # Item 30 was decided by owner and peer on #432 (16 December 2026).
    "not yet decided by the guide",
    "not decided yet (section 12 item 30)",
]


def test_the_readme_has_none_of_the_sentences_that_the_routes_made_false() -> None:
    assert [phrase for phrase in STALE if phrase in README] == []


def test_the_readme_says_no_route_calls_page_html_only_while_that_is_true() -> None:
    imports = re.compile(
        r"^\s*(from\s+\S*page_html\s+import|import\s+\S*page_html)", re.M
    )
    users = [
        path.name
        for path in SOURCE.glob("*.py")
        if path.name != "page_html.py" and imports.search(path.read_text("utf-8"))
    ]
    claim = "No route calls it" in README
    assert claim == (users == []), (
        "README and code disagree about page_html: " + ", ".join(users)
    )


def test_every_variable_the_settings_read_is_in_the_readme_table() -> None:
    config = (SOURCE / "config.py").read_text(encoding="utf-8")
    names = set(re.findall(r'"((?:STUDIO_[A-Z0-9_]+)|GATEWAY_BASE_URL)"', config))
    names.discard("STUDIO_STORAGE")  # the prefix, not a variable
    names |= {"STUDIO_STORAGE_ROOT", "STUDIO_STORAGE_STORAGE"}  # built from it
    missing = sorted(name for name in names if f"| `{name}` |" not in README)
    assert missing == []
