"""Role expectations are data, checked before any browser opens (FR-C-07, design 6.5)."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from checker.errors import UsageError
from checker.expectations import ROLES, SCREENS, load_expectations

SHIPPED = (
    Path(__file__).resolve().parents[1] / "expectations" / "b8-2-sample-course.yaml"
)
PACKAGE = (
    Path(__file__).resolve().parents[3]
    / "testdata/b8-2-sample-course/package/course.yaml"
)


def document() -> dict[str, Any]:
    return {
        "schema": "learnops.role-expectations/v1",
        "course": "SAMPLE-101",
        "expectations": [
            {"role": role, "must_see": ["Seen"], "must_not_see": ["Hidden"]}
            for role in ROLES
        ],
    }


def write(tmp_path: Path, content: object) -> Path:
    path = tmp_path / "roles.yaml"
    text = content if isinstance(content, str) else yaml.safe_dump(content)
    path.write_text(text, encoding="utf-8")
    return path


def refused(tmp_path: Path, content: object) -> str:
    with pytest.raises(UsageError) as error:
        load_expectations(write(tmp_path, content))
    assert "roles.yaml" in str(error.value)
    return str(error.value)


def test_the_five_roles_and_three_screen_profiles() -> None:
    assert ROLES == ("visitor", "non_member", "learner", "mentor", "administrator")
    assert SCREENS == ("phone", "laptop", "half-screen")


def test_a_valid_file_gives_every_role_on_every_screen(tmp_path: Path) -> None:
    loaded = load_expectations(write(tmp_path, document()))
    assert loaded.course == "SAMPLE-101"
    assert set(loaded.cells) == {(r, s) for r in ROLES for s in SCREENS}
    assert loaded.cells["learner", "phone"].must_see == ("Seen",)
    assert loaded.cells["learner", "phone"].must_not_see == ("Hidden",)


def test_an_entry_for_one_screen_adds_to_that_screen_only(tmp_path: Path) -> None:
    data = document()
    data["expectations"].append(
        {"role": "learner", "screens": ["phone"], "must_see": ["Menu", "Seen"]}
    )
    cells = load_expectations(write(tmp_path, data)).cells
    assert cells["learner", "phone"].must_see == ("Seen", "Menu")
    assert cells["learner", "laptop"].must_see == ("Seen",)


@pytest.mark.parametrize("missing", ["must_see", "must_not_see"])
def test_every_role_needs_both_kinds_of_check(tmp_path: Path, missing: str) -> None:
    data = document()
    del data["expectations"][2][missing]
    text = refused(tmp_path, data)
    assert "learner" in text and missing in text


def test_a_role_that_is_not_listed_is_refused(tmp_path: Path) -> None:
    data = document()
    del data["expectations"][3]
    assert "mentor" in refused(tmp_path, data)


def test_a_screen_left_uncovered_is_refused(tmp_path: Path) -> None:
    data = document()
    data["expectations"][0]["screens"] = ["phone", "laptop"]
    text = refused(tmp_path, data)
    assert "visitor" in text and "half-screen" in text


def test_the_same_text_cannot_be_both_expected_and_forbidden(tmp_path: Path) -> None:
    data = document()
    data["expectations"][1]["must_not_see"] = ["Seen"]
    assert "non_member" in refused(tmp_path, data)


@pytest.mark.parametrize(
    ("change", "field"),
    [
        (lambda d: d.update(extra=1), "extra"),
        (lambda d: d.update(schema="learnops.role-expectations/v2"), "schema"),
        (lambda d: d.update(course=""), "course"),
        (lambda d: d["expectations"][0].update(role="owner"), "expectations[0].role"),
        (lambda d: d["expectations"][0].update(note="x"), "note"),
        (lambda d: d["expectations"][0].update(screens=["tv"]), "screens"),
        (lambda d: d["expectations"][0].update(screens=[]), "screens"),
        (lambda d: d["expectations"][0].update(must_see="Log in"), "must_see"),
        (lambda d: d["expectations"][0].update(must_see=["  "]), "must_see"),
        (lambda d: d["expectations"][0].update(must_not_see=[7]), "must_not_see"),
    ],
)
def test_a_wrong_key_or_type_is_refused_by_name(
    tmp_path: Path, change: Any, field: str
) -> None:
    data = document()
    change(data)
    assert field in refused(tmp_path, data)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "- just\n- a list\n",
        "course: [unclosed\n",
        "course: a\ncourse: b\n",
        "a: &x [one]\nb: *x\n",
        "course: !!python/object/apply:os.system ['echo no']\n",
    ],
)
def test_unsafe_or_broken_yaml_is_refused(tmp_path: Path, text: str) -> None:
    refused(tmp_path, text)


def test_a_very_large_file_is_refused_unread(tmp_path: Path) -> None:
    assert "too large" in refused(tmp_path, "#" * 70_000)


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(UsageError):
        load_expectations(tmp_path / "absent.yaml")


def test_an_error_does_not_quote_the_file(tmp_path: Path) -> None:
    data = document()
    data["expectations"][0]["must_see"] = [{"password": "do-not-repeat"}]
    assert "do-not-repeat" not in refused(tmp_path, data)


def test_the_shipped_sample_file_matches_the_sample_package() -> None:
    loaded = load_expectations(SHIPPED)
    package = yaml.safe_load(PACKAGE.read_text(encoding="utf-8"))
    titles = {a["title"] for s in package["sections"] for a in s["activities"]}
    assert loaded.course == package["course"]["shortname"]
    weeks = {
        text
        for cell in loaded.cells.values()
        for text in cell.must_see + cell.must_not_see
        if text.startswith("Week ")
    }
    assert weeks and weeks <= titles


@pytest.mark.parametrize("other", ["SEEN", "Seen ", " seen"])
def test_case_and_spacing_do_not_hide_a_contradiction(
    tmp_path: Path, other: str
) -> None:
    path = tmp_path / "e.yaml"
    path.write_text(
        "schema: learnops.role-expectations/v1\ncourse: c\nexpectations:\n"
        + "".join(
            f'  - role: {role}\n    must_see: ["Seen"]\n    must_not_see: ["{other}"]\n'
            for role in ("visitor", "non_member", "learner", "mentor", "administrator")
        ),
        encoding="utf-8",
    )
    with pytest.raises(UsageError):
        load_expectations(path)


def test_a_repeated_key_is_shown_cut(tmp_path: Path) -> None:
    key = "k" * 100
    path = tmp_path / "e.yaml"
    path.write_text(f"{key}: 1\n{key}: 2\n", encoding="utf-8")
    with pytest.raises(UsageError) as refused:
        load_expectations(path)
    assert "k" * 40 in str(refused.value)
    assert "k" * 41 not in str(refused.value)
