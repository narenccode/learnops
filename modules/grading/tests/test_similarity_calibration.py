"""The code-similarity calibration set and script (design §3.1; PRD B8.7; test data only).

The set is made by `testdata/b8-7-code-similarity/make_pairs.py` from fictional programs; `calibrate` scores it.
Nothing here reads real submissions or runs any program.
"""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

from grading.similarity import calibrate
from grading.similarity.code_fingerprint import fingerprint_tree
from grading.similarity.fingerprint import Method, containment

ROOT = Path(__file__).resolve().parents[3]
SET = ROOT / "testdata" / "b8-7-code-similarity"


def _load(name: str) -> ModuleType:
    sys.path.insert(0, str(SET))  # make_pairs imports `references` from its own folder
    try:
        spec = importlib.util.spec_from_file_location(f"b87_{name}", SET / f"{name}.py")
        assert spec and spec.loader
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SET))


make_pairs = _load("make_pairs")
references = sys.modules["references"]


@pytest.fixture(scope="module")
def made(tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("set") / "pairs"
    make_pairs.make(out, make_pairs.SEED)
    return out


def index_of(folder: Path) -> dict:
    return json.loads((folder / "index.json").read_text(encoding="utf-8"))


def run(capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[int, str, str]:
    try:
        code = calibrate.main(list(argv))
    except SystemExit as stop:  # argparse errors exit 2
        code = int(stop.code or 0)
    out, err = capsys.readouterr()
    return code, out, err


# --- the generator ------------------------------------------------------------------------------


def test_the_set_is_the_one_in_the_manifest_digest(made: Path) -> None:
    manifest = yaml.safe_load((SET / "manifest.yaml").read_text(encoding="utf-8"))
    assert make_pairs.digest(made) == manifest["digest"]
    assert manifest["seed"] == make_pairs.SEED


def test_the_same_seed_gives_the_same_files_and_another_seed_does_not(
    made: Path, tmp_path: Path
) -> None:
    make_pairs.make(tmp_path / "again", make_pairs.SEED)
    make_pairs.make(tmp_path / "other", make_pairs.SEED + 1)
    assert make_pairs.digest(tmp_path / "again") == make_pairs.digest(made)
    assert make_pairs.digest(tmp_path / "other") != make_pairs.digest(made)


def test_each_class_has_25_pairs_15_development_and_10_test(made: Path) -> None:
    pairs = index_of(made)["pairs"]
    assert len({p["id"] for p in pairs}) == len(pairs) == 125
    for cls in make_pairs.CLASSES:
        members = [p for p in pairs if p["class"] == cls]
        assert len(members) == 25
        assert sorted(p["split"] for p in members).count("dev") == 15
        assert sorted(p["split"] for p in members).count("test") == 10


def test_the_split_follows_the_seed_only(made: Path, tmp_path: Path) -> None:
    make_pairs.make(tmp_path / "other", make_pairs.SEED + 1)
    mine = {p["id"]: p["split"] for p in index_of(made)["pairs"]}
    other = {p["id"]: p["split"] for p in index_of(tmp_path / "other")["pairs"]}
    assert mine != other


def test_every_reference_is_valid_and_lists_only_identifiers_it_uses() -> None:
    for name, ref in references.REFERENCES.items():
        text = make_pairs.program(name)
        if ref["ext"] == "py":
            ast.parse(text)
        for old in ref["names"]:
            assert re.search(rf"(?<![\w-]){re.escape(old)}(?![\w-])", text), (name, old)


def test_a_renamed_copy_keeps_none_of_the_original_identifiers() -> None:
    for name, ref in references.REFERENCES.items():
        text = make_pairs.renamed(name, 1, "t")
        if ref["ext"] == "py":
            ast.parse(text)
        for old in ref["names"]:
            assert not re.search(rf"(?<![\w-]){re.escape(old)}(?![\w-])", text), (
                name,
                old,
            )


def test_a_reordered_copy_has_the_same_blocks_in_another_order() -> None:
    for name, ref in references.REFERENCES.items():
        for tag in range(5):
            text = make_pairs.reordered(name, 7, tag)
            assert text != make_pairs.program(name)
            assert all(block.strip() in text for block in ref["blocks"])


def test_the_classes_are_built_as_they_are_defined(made: Path) -> None:
    def files(folder: str) -> dict[str, bytes]:
        return {
            p.name: p.read_bytes() for p in (made / folder).rglob("*") if p.is_file()
        }

    starter = references.STARTER["text"].encode()
    for pair in index_of(made)["pairs"]:
        a, b = files(pair["a"]), files(pair["b"])
        shared = set(a.values()) & set(b.values())
        if pair["class"] == "unrelated":
            assert not shared
        elif pair["class"] == "boilerplate":
            assert shared == {starter} and len(a) == len(b) == 2
        elif pair["class"] == "partial":
            assert len(shared) == 1 and len(a) == len(b) == 2
        else:
            assert not shared and len(a) == len(b) == 2


def test_the_index_lists_the_starter_files_hash(made: Path) -> None:
    expected = hashlib.sha256(references.STARTER["text"].encode()).hexdigest()
    assert index_of(made)["starter_hashes"] == [expected]


def test_the_generator_refuses_an_existing_folder_and_dry_run_and_check_write_nothing(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        make_pairs.main([str(made)])
    target = tmp_path / "never"
    assert make_pairs.main([str(target), "--dry-run"]) == 0
    assert make_pairs.main([str(target), "--check"]) == 0
    assert not target.exists()
    assert str(make_pairs.digest(made)) in capsys.readouterr().out


# --- the scores ----------------------------------------------------------------------------------


def test_what_each_class_means_in_scores(made: Path) -> None:
    index = index_of(made)
    starters = frozenset(index["starter_hashes"])
    scores: dict[str, list[float]] = {}
    for pair in index["pairs"]:
        a = fingerprint_tree(
            made / pair["a"], Method(7, 4), starter_hashes=starters
        ).fingerprint
        b = fingerprint_tree(
            made / pair["b"], Method(7, 4), starter_hashes=starters
        ).fingerprint
        scores.setdefault(pair["class"], []).append(containment(a, b))
    assert all(s == 1.0 for s in scores["renamed"])  # only identifiers changed
    assert min(scores["reordered"]) > 0.7
    assert max(scores["unrelated"]) < 0.3 and max(scores["boilerplate"]) < 0.3
    assert min(scores["partial"]) > max(scores["unrelated"])


def test_a_starter_file_that_is_not_listed_scores_as_a_copy(made: Path) -> None:
    boilerplate = [p for p in index_of(made)["pairs"] if p["class"] == "boilerplate"]
    listed, unlisted = [], []
    for pair in boilerplate:
        for kept, hashes in (
            (listed, frozenset(index_of(made)["starter_hashes"])),
            (unlisted, frozenset()),
        ):
            a = fingerprint_tree(
                made / pair["a"], Method(7, 4), starter_hashes=hashes
            ).fingerprint
            b = fingerprint_tree(
                made / pair["b"], Method(7, 4), starter_hashes=hashes
            ).fingerprint
            kept.append(containment(a, b))
    assert max(listed) < 0.3 < min(unlisted)


# --- the calibration script ----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("negatives", "expected"),
    [
        ([], 0.01),
        ([0.0], 0.01),
        ([0.154], 0.16),
        ([0.29], 0.3),
        ([0.1, 0.23], 0.24),
        ([0.99], 1.0),
    ],
)
def test_the_lowest_clean_threshold_is_one_step_above_the_highest_negative(
    negatives: list[float], expected: float
) -> None:
    assert calibrate.lowest_clean_threshold(negatives) == expected


def test_the_development_report_flags_no_negative_pair_at_its_threshold(
    made: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = run(capsys, str(made), "--k", "7")
    assert code == 0
    report = json.loads(out)
    (method,) = report["methods"]
    assert report["split"] == "dev" and (method["k"], method["window"]) == (7, 4)
    assert method["classes"]["unrelated"]["n"] == 15  # the development pairs only
    clean = method["lowest_clean_threshold"]
    for cls in calibrate.NEGATIVE_CLASSES:
        assert method["classes"][cls]["max"] < clean
    assert set(method["found_at_lowest_clean"]) == set(calibrate.COPY_CLASSES)
    assert method["false_flags_at_default"] == 0
    assert (
        method["boilerplate_starter_not_listed"]["min"]
        > method["classes"]["boilerplate"]["max"]
    )


def test_the_development_default_reports_three_values_of_k(
    made: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, out, _ = run(capsys, str(made))
    assert [m["k"] for m in json.loads(out)["methods"]] == [5, 7, 9]


def test_the_test_split_needs_a_threshold_and_one_k_and_writes_a_marker_once(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    marker = tmp_path / "used.json"
    assert run(capsys, str(made), "--split", "test", "--marker", str(marker))[0] == 2
    assert (
        run(
            capsys,
            str(made),
            "--split",
            "test",
            "--threshold-code",
            "0.3",
            "--k",
            "5,7",
        )[0]
        == 2
    )
    assert not marker.exists()
    code, out, _ = run(
        capsys,
        str(made),
        "--split",
        "test",
        "--threshold-code",
        "0.3",
        "--marker",
        str(marker),
    )
    report = json.loads(out)
    assert (
        code == 0
        and report["split"] == "test"
        and report["classes"]["partial"]["n"] == 10
    )
    assert report["false_flags"] == 0 and report["found"]["renamed"] == 1.0
    assert json.loads(marker.read_text(encoding="utf-8"))["threshold_code"] == 0.3
    code, out, err = run(
        capsys,
        str(made),
        "--split",
        "test",
        "--threshold-code",
        "0.3",
        "--marker",
        str(marker),
    )
    assert code == 1 and out == "" and "used once" in err


def test_the_development_split_refuses_a_threshold(
    made: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = run(capsys, str(made), "--threshold-code", "0.3")
    assert code == 2 and "test split" in err


def test_dry_run_and_check_write_and_score_nothing(
    made: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    marker = tmp_path / "used.json"

    def boom(*_a: object, **_k: object) -> None:
        raise AssertionError("fingerprinted")

    monkeypatch.setattr(calibrate, "fingerprint_tree", boom)
    for mode in ("--dry-run", "--check"):
        code, out, _ = run(
            capsys,
            str(made),
            "--split",
            "test",
            "--threshold-code",
            "0.3",
            "--marker",
            str(marker),
            mode,
        )
        assert code == 0 and json.loads(out)["ok"] is True
    assert not marker.exists()
    assert run(capsys, str(made), "--dry-run", "--check")[0] == 2


def test_check_sees_a_missing_pair_folder(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken"
    broken.mkdir()
    document = index_of(made)
    document["pairs"][0]["a"] = "pairs/nowhere/a"
    (broken / "index.json").write_text(json.dumps(document), encoding="utf-8")
    code, _, err = run(capsys, str(broken), "--check")
    assert code == 2 and "missing" in err


@pytest.mark.parametrize(
    "text", ["not json", "{}", '{"pairs": [{"class": "x"}], "starter_hashes": []}']
)
def test_a_wrong_index_is_a_usage_error_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], text: str
) -> None:
    (tmp_path / "index.json").write_text(text, encoding="utf-8")
    code, _, err = run(capsys, str(tmp_path), "--check")
    assert code == 2 and "Make the pairs" in err


def test_a_folder_without_an_index_says_how_to_make_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, err = run(capsys, str(tmp_path))
    assert code == 2 and "make_pairs.py" in err


def test_a_pair_folder_outside_the_folder_is_refused(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "escape"
    (broken / "pairs" / "x" / "b").mkdir(
        parents=True
    )  # `b` is fine; only `a` leaves the folder
    document = index_of(made)
    document["pairs"][0]["a"] = ".."
    document["pairs"][0]["b"] = "pairs/x/b"
    document["pairs"] = document["pairs"][:1]
    (broken / "index.json").write_text(json.dumps(document), encoding="utf-8")
    code, _, err = run(capsys, str(broken), "--check")
    assert code == 2 and "missing" in err


def test_the_config_file_supplies_the_options_and_the_command_line_wins(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = tmp_path / "c.yaml"
    config.write_text('k: "9"\nwindow: "4"\n', encoding="utf-8")
    _, out, _ = run(capsys, str(made), "--config", str(config))
    assert [m["k"] for m in json.loads(out)["methods"]] == [9]
    _, out, _ = run(capsys, str(made), "--config", str(config), "--k", "5")
    assert [m["k"] for m in json.loads(out)["methods"]] == [5]
    config.write_text("nonsense: 1\n", encoding="utf-8")
    assert run(capsys, str(made), "--config", str(config))[0] == 2


@pytest.mark.parametrize("bad", ["x", "2", "60", "5,,7", "5.5"])
def test_a_bad_k_is_a_usage_error(
    made: Path, capsys: pytest.CaptureFixture[str], bad: str
) -> None:
    assert run(capsys, str(made), "--k", bad)[0] == 2


def test_the_script_only_reads_and_writes_the_marker(made: Path) -> None:
    before = {p: p.stat().st_mtime_ns for p in made.rglob("*") if p.is_file()}
    calibrate.main([str(made), "--k", "7"])
    assert {p: p.stat().st_mtime_ns for p in made.rglob("*") if p.is_file()} == before
    assert not (made / calibrate.MARKER_NAME).exists()


def test_a_pair_that_could_not_be_fingerprinted_is_not_checked_and_never_counts_as_found(
    made: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert calibrate._share([None, 1.0], 0.5) == 0.5  # one of two, not both
    assert calibrate._summary([None, None]) == {"n": 2, "not_checked": 2}
    folder = tmp_path / "set"
    document = index_of(made)
    document["pairs"] = [p for p in document["pairs"] if p["split"] == "dev"][:0]
    (folder / "pairs" / "x" / "a").mkdir(parents=True)
    (folder / "pairs" / "x" / "b").mkdir(parents=True)  # nothing to read: not checked
    document["pairs"] = [
        {
            "id": "renamed-01",
            "class": "renamed",
            "split": "dev",
            "a": "pairs/x/a",
            "b": "pairs/x/b",
        }
    ]
    (folder / "index.json").write_text(json.dumps(document), encoding="utf-8")
    code, out, _ = run(capsys, str(folder), "--k", "7")
    method = json.loads(out)["methods"][0]
    assert code == 0 and method["classes"]["renamed"] == {"n": 1, "not_checked": 1}
    assert method["found_at_lowest_clean"]["renamed"] == 0.0
    assert method["found_at_default"]["renamed"] == 0.0
