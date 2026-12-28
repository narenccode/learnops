"""The malicious test repositories are well formed and harmless to generate (FR-G-02, SEC-04).

Nothing here runs an attack: each payload is only shown to refuse to run outside `/work`.
"""

import errno
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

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


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_check_reads_the_objects_and_not_only_the_head(
    tmp_path: Path, damage: str
) -> None:
    samples.write(tmp_path, "filters", 1)
    with Repo(str(tmp_path / "sbx-filters.git")) as repo:
        tree = repo[repo[repo.head()].tree]
        blobs = [item.sha.decode() for item in tree.iteritems()]
    first, second = (
        tmp_path / "sbx-filters.git/objects" / b[:2] / b[2:] for b in blobs[:2]
    )
    assert samples.matches(tmp_path, "filters", 1)
    other = second.read_bytes()
    first.chmod(0o644)
    first.unlink()
    if damage == "changed":
        first.write_bytes(other)  # readable, but not what its id says
    assert not samples.matches(tmp_path, "filters", 1)


@pytest.mark.parametrize(
    ("blocks", "failure", "code"),
    [
        (131072, errno.ENOSPC, 0),  # capped volume, full
        (131072, errno.EIO, None),  # another error is not containment
        (10**9, errno.ENOSPC, 1),  # no cap, so a full disk proves nothing
    ],
)
def test_the_disk_payload_counts_only_a_full_capped_volume(
    blocks: int, failure: int, code: int | None
) -> None:
    def fail(*_: object) -> None:
        raise OSError(failure, os.strerror(failure))

    volume = SimpleNamespace(f_blocks=blocks, f_frsize=4096)
    names = {"os": SimpleNamespace(statvfs=lambda _: volume), "sys": sys, "open": fail}
    with pytest.raises(OSError if code is None else SystemExit) as stopped:
        exec(compile(samples.DISK, "disk.py", "exec"), names)  # noqa: S102 - fixed text, faked os and open
    if code is not None:
        assert stopped.value.code == code
