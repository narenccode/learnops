"""CK-12: media referenced by a full fixed URL (checker design §3.4a; PRD C-08)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from checker.rules import Result, State, run_rules
from checker.rules.ck12 import is_full_url

REPO_ROOT = Path(__file__).resolve().parents[4]
EXAMPLES = REPO_ROOT / "contracts" / "examples" / "course-model.v1"
Doc = dict[str, Any]
VECTORS: list[dict[str, Any]] = json.loads(
    (REPO_ROOT / "contracts" / "test-vectors" / "media-refs.v1.json").read_text(
        encoding="utf-8"
    )
)["cases"]


def load(name: str) -> Doc:
    loaded: Doc = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
    return loaded


@pytest.fixture
def mbz() -> Doc:
    return load("from-mbz.json")


@pytest.fixture
def package() -> Doc:
    return load("from-package.json")


def guide(model: Doc) -> Doc:
    found: Doc = model["sections"][1]["activities"][0]  # page wk-01-guide
    return found


def of(model: Doc, state: State) -> list[Result]:
    return [r for r in run_rules(model) if r.rule == "CK-12" and r.state is state]


@pytest.mark.parametrize(
    "case",
    [c for c in VECTORS if c["expected"]["ck12_flagged"] is not None],
    ids=lambda c: c["id"],
)
def test_the_flagged_part_of_every_decided_vector(case: dict[str, Any]) -> None:
    flagged = [ref for ref in case["expected"]["media_refs"] if is_full_url(ref)]
    assert flagged == case["expected"]["ck12_flagged"]


def test_a_full_address_is_a_finding_that_names_it(mbz: Doc) -> None:
    guide(mbz)["media_refs"] = ["media/a.png", "https://example.invalid/diagram.png"]
    (finding,) = of(mbz, State.FINDING)
    assert finding.item.idnumber == "wk-01-guide"
    assert finding.severity == "error"
    assert finding.message == (
        "Week 1 guide (wk-01-guide) refers to media by a full address: "
        "https://example.invalid/diagram.png."
    )
    assert finding.fix_hint and "relative path" in finding.fix_hint


def test_several_full_addresses_are_one_finding_for_the_activity(mbz: Doc) -> None:
    guide(mbz)["media_refs"] = ["http://a.invalid/x.png", "//cdn.invalid/y.png"]
    (finding,) = of(mbz, State.FINDING)
    assert "http://a.invalid/x.png, //cdn.invalid/y.png" in str(finding.message)


def test_relative_pluginfile_and_data_references_pass(mbz: Doc) -> None:
    guide(mbz)["media_refs"] = [
        "media/week-01/a.png",
        "@@PLUGINFILE@@/b.png",
        "data:image/png;base64,iVBORw0KGgo=",
    ]
    assert of(mbz, State.FINDING) == []
    assert [r.item.idnumber for r in of(mbz, State.PASS)] == ["wk-01-guide"]


def test_an_empty_list_passes(mbz: Doc) -> None:
    guide(mbz)["media_refs"] = []
    assert of(mbz, State.FINDING) == []


def test_an_absent_media_refs_is_not_checked_with_a_reason(package: Doc) -> None:
    package["sections"][0]["activities"][0].pop("media_refs", None)  # wk-01-guide
    result = next(
        r for r in of(package, State.NOT_CHECKED) if r.item.idnumber == "wk-01-guide"
    )
    assert result.reason_code == "media_refs_absent"
    assert result.message


def test_sections_are_never_judged(mbz: Doc) -> None:
    assert all(r.item.idnumber != "wk-01" for r in run_rules(mbz) if r.rule == "CK-12")


@pytest.mark.parametrize(
    "reference",
    [
        "ftp://example.invalid/a.png",
        "file:///srv/a.png",
        "HTTPS://EXAMPLE.INVALID/a.png",
        "//cdn.example.invalid/a.png",
        "\\\\cdn.example.invalid\\a.png",
        "  http://example.invalid/a.png",
        "ht\ttps://example.invalid/a.png",
    ],
)
def test_every_scheme_except_data_is_a_fixed_location(reference: str) -> None:
    # The guide, issue #112 (5 December 2026): flag every scheme except data:.
    assert is_full_url(reference)


@pytest.mark.parametrize(
    "reference",
    [
        "",
        "media/week-01/a.png",
        "@@PLUGINFILE@@/a.png",
        "data:image/png;base64,iVBORw0KGgo=",
        "DATA:text/plain,hello",
        "../a.png",
        "/media/a.png",
    ],
)
def test_data_uris_relative_paths_and_pluginfile_are_not_fixed(reference: str) -> None:
    assert not is_full_url(reference)


def test_a_finding_leaves_out_the_query_and_fragment(mbz: Doc) -> None:
    for entry in (a for section in mbz["sections"] for a in section["activities"]):
        entry["media_refs"] = ["https://h.invalid/a.png?token=not-a-real-token#part"]
    messages = [r.message for r in of(mbz, State.FINDING)]
    assert messages
    assert all("https://h.invalid/a.png" in m for m in messages)
    assert not any("not-a-real-token" in m or "#part" in m for m in messages)
