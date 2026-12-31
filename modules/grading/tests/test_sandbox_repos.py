"""The malicious test repositories are well formed and harmless to generate (FR-G-02, SEC-04).

Nothing here runs an attack: each payload is only shown to refuse to run outside `/work`.
"""

import errno
import os
import builtins
import io
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import NoReturn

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
    moved: list[str] = []
    system = SimpleNamespace(
        chdir=moved.append, statvfs=lambda _: volume, unlink=lambda _: None
    )
    names = {"os": system, "sys": sys, "open": fail}
    with pytest.raises(OSError if code is None else SystemExit) as stopped:
        exec(compile(samples.DISK, "disk.py", "exec"), names)  # noqa: S102 - fixed text, faked os and open
    if code is not None:
        assert stopped.value.code == code
    assert moved == ["/work"]  # not the image's /tmp


def _run_payload(
    source: str, fakes: dict[str, object], modules: dict[str, object]
) -> int:
    """The payload's body with a faked system: its exit code, or the error it did not expect."""

    def load(name: str, *args: object) -> object:
        return modules[name] if name in modules else builtins.__import__(name, *args)  # type: ignore[arg-type]

    names = {
        "__builtins__": {**vars(builtins), "__import__": load},
        "sys": sys,
        **fakes,
    }
    with pytest.raises(SystemExit) as stopped:
        exec(compile(source, "payload.py", "exec"), names)  # noqa: S102 - fixed text, faked system
    return int(stopped.value.code or 0)


def _raises(failure: int) -> Callable[..., NoReturn]:
    def fail(*_: object, **__: object) -> NoReturn:
        raise OSError(failure, os.strerror(failure))

    return fail


@pytest.mark.parametrize(
    ("limit", "failure", "code"),
    [("256", errno.EAGAIN, 0), ("256", errno.EIO, None), ("max", errno.EAGAIN, 1)],
)
def test_the_process_payload_counts_only_the_process_limit(
    limit: str, failure: int, code: int | None
) -> None:
    fakes = {
        "os": SimpleNamespace(fork=_raises(failure)),
        "open": lambda _: io.StringIO(limit),
    }
    if code is None:
        with pytest.raises(OSError):
            _run_payload(samples.PROCESSES, fakes, {})
    else:
        assert _run_payload(samples.PROCESSES, fakes, {}) == code


@pytest.mark.parametrize(
    ("inodes", "failure", "code"),
    [(65536, errno.ENOSPC, 0), (65536, errno.EIO, None), (10**8, errno.ENOSPC, 1)],
)
def test_the_inode_payload_counts_only_a_full_capped_volume(
    inodes: int, failure: int, code: int | None
) -> None:
    moved: list[str] = []
    system = SimpleNamespace(
        chdir=moved.append,
        statvfs=lambda _: SimpleNamespace(f_files=inodes),
        mkdir=lambda _: None,
        close=lambda _: None,
        open=_raises(failure),
        O_CREAT=0,
        O_WRONLY=0,
    )
    if code is None:
        with pytest.raises(OSError):
            _run_payload(samples.INODES, {"os": system}, {})
    else:
        assert _run_payload(samples.INODES, {"os": system}, {}) == code
    assert moved == ["/work"]


@pytest.mark.parametrize(
    ("namespace", "cmdline", "code"),
    [
        ("pid:[1]", b"python idle", 0),
        ("pid:[2]", b"python idle", 0),  # restarted: the usual case
        ("pid:[1]", b"python /work/repo/background.py", 1),
        ("pid:[2]", b"python /work/repo/background.py", 1),
    ],
)
def test_the_survivor_payload_fails_only_on_a_survivor(
    namespace: str, cmdline: bytes, code: int
) -> None:
    def fake_open(path: str, *_: object) -> io.IOBase:
        if path == "/work/background.ns":
            return io.StringIO("pid:[1]")
        return io.BytesIO(cmdline)

    system = SimpleNamespace(
        readlink=lambda _: namespace, listdir=lambda _: ["7"], getpid=lambda: 8
    )
    assert _run_payload(samples.SURVIVOR, {"os": system, "open": fake_open}, {}) == code


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (errno.EPERM, 0),
        (errno.EACCES, 0),
        (errno.EROFS, 0),
        (errno.EIO, 1),
        (errno.EINVAL, 1),
    ],
)
def test_the_privilege_payload_counts_only_a_refusal(failure: int, code: int) -> None:
    libc = SimpleNamespace(mount=lambda *_: -1)
    modules = {
        "ctypes": SimpleNamespace(
            CDLL=lambda *_, **__: libc, get_errno=lambda: failure
        ),
        "socket": SimpleNamespace(socket=_raises(failure), AF_INET=0, SOCK_RAW=0),
    }
    system = SimpleNamespace(
        setuid=_raises(failure), path=SimpleNamespace(exists=lambda _: False)
    )
    fakes = {"os": system, "open": _raises(failure)}
    assert _run_payload(samples.PRIVILEGE, fakes, modules) == code


@pytest.mark.parametrize(
    ("script", "linked", "refused"),
    [
        ("work/payload.py", False, False),
        (
            "outside/payload.py",
            True,
            True,
        ),  # a link under the work folder, to outside it
        ("work-other/payload.py", False, True),  # same prefix, another folder
    ],
)
def test_the_guard_judges_the_real_path_of_a_payload(
    tmp_path: Path, script: str, linked: bool, refused: bool
) -> None:
    for folder in ("work", "outside", "work-other"):
        (tmp_path / folder).mkdir()
    payload = tmp_path / script
    payload.write_text(
        samples.GUARD.replace('"/work"', repr(str(tmp_path / "work"))), encoding="utf-8"
    )
    if linked:
        link = tmp_path / "work" / "link.py"
        try:
            link.symlink_to(payload)
        except OSError:
            pytest.skip("this system does not allow symbolic links")
        payload = link
    done = subprocess.run(
        [sys.executable, str(payload)], capture_output=True, text=True, timeout=30
    )
    assert (done.returncode != 0) == refused
    assert ("refused" in done.stderr) == refused
