"""The check config loader (FR-G-02, design 4.3(c), Q33): the file for one course on one site, from
`GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml`. The format itself is tested in test_check_config.py."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from grading.check_config import MAX_BYTES, CheckConfigError
from grading.check_config_loader import load_course_check_config

VALID = Path(__file__).parent / "check_config_examples" / "valid" / "full.yaml"


def put(root: Path, site: str, name: str, data: bytes) -> Path:
    folder = root / site
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name}.yaml"
    path.write_bytes(data)
    return path


def test_the_file_of_the_course_is_read(tmp_path: Path) -> None:
    put(tmp_path, "moodle53", "DEMO-1", VALID.read_bytes())
    config = load_course_check_config(tmp_path, "moodle53", "DEMO-1")
    assert config is not None
    assert config.image == "python312"
    assert set(config.commands) == {"setup", "tests"}
    assert len(config.starter_hashes) == 2


def test_the_site_and_the_shortname_pick_the_file(tmp_path: Path) -> None:
    put(tmp_path, "moodle53", "DEMO", VALID.read_bytes())
    assert load_course_check_config(tmp_path, "moodle53", "OTHER") is None
    assert load_course_check_config(tmp_path, "other-site", "DEMO") is None


def test_no_file_and_no_folder_mean_no_config(tmp_path: Path) -> None:
    assert load_course_check_config(tmp_path, "moodle53", "DEMO") is None
    assert load_course_check_config(tmp_path / "missing", "moodle53", "DEMO") is None


def test_a_broken_file_says_which_field_to_fix(tmp_path: Path) -> None:
    put(tmp_path, "moodle53", "DEMO", b"schema: learnops.checks/v1\nimage: 5\n")
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", "DEMO")
    assert "image" in str(caught.value)


@pytest.mark.parametrize(
    "name",
    [
        "../x",
        "a/b",
        "a\\b",
        ".hidden",
        "..",
        "a..b",
        "",
        "a" * 101,
        "a b",
        "a\x00b",
        "é",
    ],
)
def test_a_shortname_that_is_not_a_plain_file_name_is_refused(
    tmp_path: Path, name: str
) -> None:
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", name)
    assert "shortname" in str(caught.value)


@pytest.mark.parametrize("site", ["../x", "a/b", ".hidden", "", "a b"])
def test_a_site_that_is_not_a_plain_file_name_is_refused(
    tmp_path: Path, site: str
) -> None:
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, site, "DEMO")
    assert "site" in str(caught.value)


def test_a_name_is_refused_before_any_file_is_looked_at(tmp_path: Path) -> None:
    secret = tmp_path / "outside.yaml"
    secret.write_bytes(VALID.read_bytes())
    inside = tmp_path / "root"
    inside.mkdir()
    with pytest.raises(CheckConfigError):
        load_course_check_config(inside, "..", "outside")


def test_a_link_is_not_followed(tmp_path: Path) -> None:
    target = tmp_path / "elsewhere.yaml"
    target.write_bytes(VALID.read_bytes())
    folder = tmp_path / "moodle53"
    folder.mkdir()
    try:
        os.symlink(target, folder / "DEMO.yaml")
    except (OSError, NotImplementedError):
        pytest.skip("this machine does not allow links")
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", "DEMO")
    assert "plain file" in str(caught.value)


def test_a_folder_with_the_file_name_is_not_read(tmp_path: Path) -> None:
    (tmp_path / "moodle53" / "DEMO.yaml").mkdir(parents=True)
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", "DEMO")
    assert "plain file" in str(caught.value)


def test_a_file_over_the_limit_is_refused_without_reading_it(tmp_path: Path) -> None:
    put(tmp_path, "moodle53", "DEMO", b"#" * (MAX_BYTES + 1))
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", "DEMO")
    assert "larger than" in str(caught.value)


def test_a_file_that_is_not_utf8_is_refused(tmp_path: Path) -> None:
    put(tmp_path, "moodle53", "DEMO", b"schema: \xff\xfe\n")
    with pytest.raises(CheckConfigError) as caught:
        load_course_check_config(tmp_path, "moodle53", "DEMO")
    assert "UTF-8" in str(caught.value)
