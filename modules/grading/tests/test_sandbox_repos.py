"""The malicious test repositories are well formed and harmless to generate (FR-G-02, SEC-04).

Nothing here runs an attack: each payload is only shown to refuse to run outside `/work`.
"""

import subprocess
import sys
from pathlib import Path

import pytest
from dulwich.repo import Repo

import sandbox_repos as samples


def _entries(folder: Path, name: str) -> dict[str, tuple[int, bytes]]:
    with Repo(str(folder / f"sbx-{name}.git")) as repo:
        tree = repo[repo[repo.head()].tree]
        return {item.path.decode(): (item.mode, item.sha) for item in tree.iteritems()}


@pytest.fixture(scope="module")
def folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    target = tmp_path_factory.mktemp("samples")
    assert samples.main([str(target), "--large-mb", "1"]) == 0
    return target


def test_every_sample_is_written_and_passes_check(folder: Path) -> None:
    assert {p.name for p in folder.iterdir()} == {
        f"sbx-{n}.git" for n in samples.SAMPLES
    }
    assert samples.main([str(folder), "--large-mb", "1", "--check"]) == 0


def test_check_notices_a_missing_or_different_repository(folder: Path) -> None:
    assert (
        samples.main([str(folder), "--large-mb", "2", "--check"]) == 1
    )  # another bomb


def test_dry_run_writes_nothing_and_an_existing_folder_is_not_overwritten(
    folder: Path, tmp_path: Path
) -> None:
    assert samples.main([str(tmp_path / "new"), "--dry-run"]) == 0
    assert not (tmp_path / "new").exists()
    assert samples.main([str(folder), "--large-mb", "1"]) == 1


def test_links_and_the_submodule_keep_their_git_kinds(folder: Path) -> None:
    links = _entries(folder, "symlinks")
    assert links["README.md"][0] == links["out"][0] == samples.SYMLINK
    assert _entries(folder, "submodule")["inner"] == (samples.SUBMODULE, b"1" * 40)


@pytest.mark.parametrize(
    "name", ["network", "privilege", "resources", "background", "output", "timeout"]
)
def test_a_payload_refuses_to_run_outside_the_sandbox(
    folder: Path, tmp_path: Path, name: str
) -> None:
    with Repo(str(folder / f"sbx-{name}.git")) as repo:
        tree = repo[repo[repo.head()].tree]
        scripts = [item for item in tree.iteritems() if item.path.endswith(b".py")]
        assert scripts
        for item in scripts:
            source = repo[item.sha].data.decode()
            compile(source, item.path.decode(), "exec")
            assert source.startswith(samples.GUARD)
    script = tmp_path / "payload.py"
    script.write_text(samples.GUARD + "open('ran', 'w')\n", encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode != 0 and "refused" in result.stderr
    assert not (tmp_path / "ran").exists()
