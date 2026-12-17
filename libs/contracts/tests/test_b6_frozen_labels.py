"""B6 status in freeze form (decision 0023): each of the four B6 schemas says it is frozen and how a
change is made. Wording only; no rule of any schema changes."""

import json
from pathlib import Path

import pytest

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
B6_SCHEMAS = (
    "lesson-manifest.v1.schema.json",
    "chapters.v1.schema.json",
    "cues.v1.schema.json",
    "slides.v1.schema.json",
)


@pytest.mark.parametrize("name", B6_SCHEMAS)
def test_b6_schema_says_it_is_frozen_and_how_to_change_it(name: str) -> None:
    description = json.loads((CONTRACTS / name).read_text(encoding="utf-8"))[
        "description"
    ]
    assert description.startswith("FROZEN for Release 0 (decision 0023")
    assert "/contract-change" in description
    assert "additive, optional fields" in description
