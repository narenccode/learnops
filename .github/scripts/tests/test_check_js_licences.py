import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_js_licences as c  # noqa: E402


def lock(
    tmp_path: Path, packages: dict[str, dict[str, object]], folder: str = "web"
) -> Path:
    path = tmp_path / folder / "package-lock.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = {"lockfileVersion": 3, "packages": {"": {"name": "app"}, **packages}}
    path.write_text(json.dumps(body), encoding="utf-8")
    return path


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("MIT", "ok"),
        ("(MIT OR Apache-2.0)", "ok"),
        ("MIT AND BSD-3-Clause", "ok"),
        ("MPL-2.0", "weak"),
        ("(GPL-3.0-only OR MIT)", "ok"),  # a choice: MIT is taken
        ("(MIT AND GPL-3.0-only)", "bad"),  # both apply
        ("GPL-3.0-or-later", "bad"),
        ("AGPL-3.0-only", "bad"),
        ("LGPL-3.0-only OR GPL-3.0-only", "weak"),
        ("UNLICENSED", "bad"),
        ("SEE LICENSE IN LICENSE.txt", "bad"),
        ("MIT WITH Classpath-exception-2.0", "bad"),
        ("MIT OR", "bad"),
        ("(MIT", "bad"),
        ("", "bad"),
        ("mit", "bad"),  # SPDX names are exact; a person decides
        ("CC-BY-4.0", "bad"),  # data licences pass only for a named data-only package
        ("CC0-1.0", "bad"),
    ],
)
def test_the_verdict_of_a_licence_expression(expression: str, expected: str) -> None:
    assert c.verdict(expression) == expected


def test_no_lock_file_is_nothing_to_check(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert c.main(tmp_path) == 0
    assert "No package-lock.json" in capsys.readouterr().out


def test_allowed_licences_pass(tmp_path: Path) -> None:
    lock(tmp_path, {"node_modules/vite": {"version": "5.0.0", "license": "MIT"}})
    assert c.main(tmp_path) == 0


def test_a_missing_licence_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock(tmp_path, {"node_modules/odd": {"version": "1.0.0"}})
    assert c.main(tmp_path) == 1
    assert "odd@1.0.0: no licence" in capsys.readouterr().out


@pytest.mark.parametrize(
    "licence", ["GPL-2.0-only", "AGPL-3.0-or-later", "Custom", "  "]
)
def test_a_forbidden_or_unclear_licence_fails(tmp_path: Path, licence: str) -> None:
    lock(tmp_path, {"node_modules/x": {"version": "1.0.0", "license": licence}})
    assert c.main(tmp_path) == 1


def test_a_weak_copyleft_licence_passes_and_is_listed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    lock(tmp_path, {"node_modules/lib": {"version": "2.0.0", "license": "MPL-2.0"}})
    assert c.main(tmp_path) == 0
    assert "lib@2.0.0: MPL-2.0" in capsys.readouterr().out


def test_every_lock_file_is_checked_and_node_modules_is_not(tmp_path: Path) -> None:
    lock(tmp_path, {"node_modules/a": {"version": "1", "license": "MIT"}}, "one")
    lock(
        tmp_path, {"node_modules/b": {"version": "1", "license": "GPL-3.0-only"}}, "two"
    )
    assert c.main(tmp_path) == 1
    lock(tmp_path, {"x": {"version": "1"}}, "two/node_modules/inner")  # not ours
    assert [p.parent.name for p in c.lock_files(tmp_path)] == ["one", "two"]


def test_a_data_licence_passes_only_for_a_data_only_package(tmp_path: Path) -> None:
    lock(
        tmp_path,
        {"node_modules/caniuse-lite": {"version": "1.0.1", "license": "CC-BY-4.0"}},
    )
    assert c.main(tmp_path) == 0
    lock(
        tmp_path,
        {"node_modules/some-code": {"version": "1.0.0", "license": "CC0-1.0"}},
        "two",
    )
    assert c.main(tmp_path) == 1


def test_mdn_data_passes_as_a_checked_data_only_package(tmp_path: Path) -> None:
    # CSS reference data (JSON and four small loader files), checked by the Video owner on 16 Dec 2026.
    lock(
        tmp_path,
        {"node_modules/mdn-data": {"version": "2.27.1", "license": "CC0-1.0"}},
    )
    assert c.main(tmp_path) == 0
    assert "mdn-data" in c.DATA_ONLY_PACKAGES


def test_a_data_licence_is_not_allowed_by_name_in_a_nested_package(
    tmp_path: Path,
) -> None:
    lock(
        tmp_path,
        {"node_modules/x/node_modules/other": {"version": "1", "license": "CC-BY-4.0"}},
    )
    assert c.main(tmp_path) == 1


def test_a_package_json_without_a_lock_file_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "web").mkdir()
    (tmp_path / "web" / "package.json").write_text("{}", encoding="utf-8")
    assert c.main(tmp_path) == 1
    assert "web/package.json: no package-lock.json" in capsys.readouterr().out.replace(
        "\\", "/"
    )


def test_a_lock_file_in_a_parent_folder_covers_a_package_json(tmp_path: Path) -> None:
    lock(tmp_path, {"node_modules/a": {"version": "1", "license": "MIT"}}, "web")
    inner = tmp_path / "web" / "inner"
    inner.mkdir()
    (inner / "package.json").write_text("{}", encoding="utf-8")
    assert c.main(tmp_path) == 0


def test_a_package_json_inside_node_modules_is_not_ours(tmp_path: Path) -> None:
    folder = tmp_path / "node_modules" / "dep"
    folder.mkdir(parents=True)
    (folder / "package.json").write_text("{}", encoding="utf-8")
    assert c.main(tmp_path) == 0


@pytest.mark.parametrize("name", ["yarn.lock", "pnpm-lock.yaml"])
def test_a_yarn_or_pnpm_lock_file_fails(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_text("", encoding="utf-8")
    assert c.main(tmp_path) == 1


def test_a_link_to_this_repository_is_not_a_package(tmp_path: Path) -> None:
    lock(tmp_path, {"node_modules/shared": {"resolved": "../shared", "link": True}})
    assert c.main(tmp_path) == 0


@pytest.mark.parametrize("text", ["not json", "[]", json.dumps({"lockfileVersion": 1})])
def test_an_unreadable_lock_file_is_exit_2(tmp_path: Path, text: str) -> None:
    (tmp_path / "package-lock.json").write_text(text, encoding="utf-8")
    assert c.main(tmp_path) == 2
