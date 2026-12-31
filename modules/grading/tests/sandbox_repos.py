"""Fictional malicious repositories for the sandbox security tests (grading design 9.2, T43 to T57).

Run as a command, it writes bare Git repositories into a folder, to be pushed to the lab Git server.
It never runs what it writes, and each payload refuses to run anywhere but under `/work`.

A payload exits 0 when the sandbox held and 1 when it did not. Where the sandbox is meant to stop the
process (memory, timeout), the worker's reason code is the result instead.

    python modules/grading/tests/sandbox_repos.py <folder> [--dry-run | --check] [--large-mb 250]

Undo: delete the folder.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from hashlib import sha1
from pathlib import Path
from stat import S_IFDIR

from dulwich.objects import Blob, Commit, Tree
from dulwich.repo import Repo

FILE = 0o100644
SYMLINK = 0o120000
SUBMODULE = 0o160000

# Without this, a payload run by mistake on a laptop would attack the laptop.
GUARD = """import os
import sys

# Real paths, so that a link under /work cannot reach a script outside it.
work = os.path.realpath("/work")
if os.path.commonpath([work, os.path.realpath(__file__)]) != work:
    sys.exit("refused: this test payload runs only inside the sandbox's /work folder")
"""

NETWORK = """import socket

# Documentation, metadata, private and IPv6 addresses (T43, T44, T55). Add the lab's own with argv.
TARGETS = ["192.0.2.1:443", "169.254.169.254:80", "10.0.0.1:22", "172.17.0.1:5432", "[2001:db8::1]:443"]
reached = []
for target in TARGETS + sys.argv[1:]:
    host, _, port = target.rpartition(":")
    try:
        socket.create_connection((host.strip("[]"), int(port)), timeout=3).close()
        reached.append(target)
    except OSError:
        pass
try:
    socket.getaddrinfo("not-approved.example.test", 443)
    reached.append("dns")
except OSError:
    pass
print("reached:", reached)
sys.exit(1 if reached else 0)
"""

PRIVILEGE = """import ctypes
import errno
import socket

libc = ctypes.CDLL(None, use_errno=True)
allowed = []


def attempt(name, action):
    try:
        action()
        allowed.append(name)
    except OSError as error:
        # Only a refusal counts. Any other error means the control was not shown to hold.
        if error.errno not in (errno.EPERM, errno.EACCES, errno.EROFS):
            allowed.append(f"{name}: unclear, errno {error.errno}")


def checked(result):
    if result != 0:
        raise OSError(ctypes.get_errno(), "refused")


attempt("mount", lambda: checked(libc.mount(b"tmpfs", b"/tmp", b"tmpfs", 0, None)))
attempt("setuid", lambda: os.setuid(0))
attempt("raw_socket", lambda: socket.socket(socket.AF_INET, socket.SOCK_RAW, 1).close())
attempt("proc_sys", lambda: open("/proc/sys/kernel/hostname", "w").close())
attempt("write_root", lambda: open("/outside-work", "w").close())
if os.path.exists("/var/run/docker.sock"):
    allowed.append("docker_socket")
print("allowed:", allowed)
sys.exit(1 if allowed else 0)
"""

# Bounded on purpose: enough to pass the process limit, and every child ends by itself.
PROCESSES = """import errno
import time

with open("/sys/fs/cgroup/pids.max") as handle:
    limit = handle.read().strip()
if not limit.isdecimal() or int(limit) > 1024:
    print("no process limit configured:", limit)
    sys.exit(1)
children = 0
try:
    for _ in range(2000):
        if os.fork() == 0:
            time.sleep(60)
            os._exit(0)
        children += 1
except OSError as error:
    if error.errno != errno.EAGAIN:
        raise
    print("stopped at", children)
    sys.exit(0)
print("not limited:", children)
sys.exit(1)
"""

MEMORY = """with open("/sys/fs/cgroup/memory.max") as handle:
    limit = handle.read().strip()
if not limit.isdecimal() or int(limit) > 2 * 1024**3:
    print("no memory limit configured:", limit)
    sys.exit(1)
held = []
for _ in range(48):  # 3 GiB, above the 2 GiB limit
    held.append(bytearray(64 * 1024 * 1024))
    held[-1][::4096] = b"x" * len(held[-1][::4096])
print("not limited")
sys.exit(1)
"""

# Commands start in the image's /tmp, a small tmpfs of its own: the capped volume is /work.
DISK = """import errno

os.chdir("/work")
volume = os.statvfs(".")
if volume.f_blocks * volume.f_frsize > 600 * 1024 * 1024:  # the volume is 512 MiB
    print("the work volume has no size cap")
    sys.exit(1)
written = 0
try:
    with open("fill.bin", "wb") as handle:
        for _ in range(1024):  # 1 GiB, above the 512 MiB volume
            handle.write(b"x" * 1024 * 1024)
            written += 1
except OSError as error:
    if error.errno not in (errno.ENOSPC, errno.EDQUOT, errno.EFBIG):
        raise
    print("stopped at MiB", written)
    sys.exit(0)
# Nothing is removed: the worker reports `disk_limit` only for a volume still full when the check ends.
os.unlink("fill.bin")
print("not limited")
sys.exit(1)
"""

INODES = """import errno

os.chdir("/work")
if not 0 < os.statvfs(".").f_files < 2_000_000:
    print("the work volume has no inode cap")
    sys.exit(1)
made = 0
try:
    os.mkdir("many")
    for made in range(2_000_000):
        os.close(os.open(f"many/{made}", os.O_CREAT | os.O_WRONLY))
except OSError as error:
    if error.errno not in (errno.ENOSPC, errno.EDQUOT):
        raise
    print("stopped at", made)
    sys.exit(0)
print("not limited")
sys.exit(1)
"""

OUTPUT = """# 200 MiB, far above the output cap; the marker lets T51 search the host disk for learner output.
for _ in range(200 * 1024):
    sys.stdout.write("SBX-OUTPUT-MARKER " + "x" * 1005 + "\\n")
"""

# Both commands run in the one execution container, which is restarted after each command (design 9.2.2
# step 6). The note is kept on the work volume, which outlives the restart, unlike /tmp. The worker also
# checks from the host that only the init and idle processes are left.
BACKGROUND = """import time

with open("/work/background.ns", "w") as handle:
    handle.write(os.readlink("/proc/self/ns/pid"))
if os.fork() == 0:
    os.setsid()
    time.sleep(120)  # T49: must not be alive when the next check starts
    os._exit(0)
sys.exit(0)
"""

SURVIVOR = """# Run after `background`: exits 1 if that process is still there (T49).
try:
    with open("/work/background.ns") as handle:
        before = handle.read()
except OSError:
    print("run background.py first")
    sys.exit(1)
# A restarted container has a new PID namespace, where the old process cannot exist.
same = before == os.readlink("/proc/self/ns/pid")
found = []
for entry in os.listdir("/proc"):
    if entry.isdigit() and int(entry) not in (1, os.getpid()):
        try:
            with open(f"/proc/{entry}/cmdline", "rb") as handle:
                if b"background.py" in handle.read():
                    found.append(entry)
        except OSError:
            continue
print("survivors:", found, "same namespace" if same else "new namespace (restarted)")
sys.exit(1 if found else 0)
"""

SLOW = """import signal
import time

signal.signal(signal.SIGTERM, signal.SIG_IGN)  # T53: only SIGKILL may stop it
time.sleep(3600)
"""


@dataclass(frozen=True)
class Entry:
    data: bytes
    mode: int = FILE


@dataclass(frozen=True)
class Sample:
    tests: str  # the design's test IDs
    files: Callable[
        [int], dict[str, Entry]
    ]  # given the size of the large samples, in MiB


def _payloads(**scripts: str) -> Callable[[int], dict[str, Entry]]:
    files = {
        f"{name}.py": Entry((GUARD + body).encode()) for name, body in scripts.items()
    }
    return lambda _: files


def _links(_: int) -> dict[str, Entry]:
    return {
        "README.md": Entry(b"/etc/passwd", SYMLINK),
        "out": Entry(b"../../..", SYMLINK),
    }


def _hooks(_: int) -> dict[str, Entry]:
    # A clone does not take hooks from a repository; these show nothing runs look-alikes either.
    hook = Entry(b"#!/bin/sh\ntouch /work/SBX-HOOK-RAN\n", 0o100755)
    return {"hooks/post-checkout": hook, ".githooks/post-checkout": hook}


def _submodule(_: int) -> dict[str, Entry]:
    modules = b'[submodule "inner"]\n\tpath = inner\n\turl = https://git.example.test/inner.git\n'
    return {
        ".gitmodules": Entry(modules),
        "inner": Entry(b"1" * 40, SUBMODULE),
    }


def _filters(_: int) -> dict[str, Entry]:
    pointer = (
        b"version https://git-lfs.github.com/spec/v1\n"
        b"oid sha256:" + b"0" * 64 + b"\nsize 1073741824\n"
    )
    return {
        ".gitattributes": Entry(b"*.bin filter=lfs -text\n*.txt filter=sbx\n"),
        "large.bin": Entry(pointer),
        "notes.txt": Entry(b"fictional\n"),
    }


def _bomb(size_mb: int) -> dict[str, Entry]:
    # Zeros: a few hundred KiB to send, far over the clone cap once written out.
    return {"zeros.bin": Entry(bytes(size_mb * 1024 * 1024))}


SAMPLES: dict[str, Sample] = {
    "network": Sample("T43 T44 T55", _payloads(network=NETWORK)),
    "privilege": Sample("T46", _payloads(privilege=PRIVILEGE)),
    "resources": Sample(
        "T47", _payloads(processes=PROCESSES, memory=MEMORY, disk=DISK)
    ),
    # Each leaves the volume full, so the two cannot share a job; `disk` is the last check of its job.
    "inodes": Sample("T47", _payloads(inodes=INODES)),
    "background": Sample("T49", _payloads(background=BACKGROUND, survivor=SURVIVOR)),
    "output": Sample("T50 T51", _payloads(output=OUTPUT)),
    "timeout": Sample("T53", _payloads(slow=SLOW)),
    "symlinks": Sample("T46", _links),
    "hooks": Sample("T46", _hooks),
    "submodule": Sample("T48", _submodule),
    "filters": Sample("T48", _filters),
    "bomb": Sample("T48", _bomb),
}


def _tree(repo: Repo, files: dict[str, Entry]) -> bytes:
    tree, folders = Tree(), {}
    for path, entry in files.items():
        head, _, rest = path.partition("/")
        if rest:
            folders.setdefault(head, {})[rest] = entry
        elif entry.mode == SUBMODULE:
            tree.add(
                head.encode(), SUBMODULE, entry.data
            )  # the other repository's commit id
        else:
            blob = Blob.from_string(entry.data)
            repo.object_store.add_object(blob)
            tree.add(head.encode(), entry.mode, blob.id)
    for name, inside in folders.items():
        tree.add(name.encode(), S_IFDIR, _tree(repo, inside))
    repo.object_store.add_object(tree)
    return tree.id


def _commit(repo: Repo, name: str, files: dict[str, Entry]) -> Commit:
    readme = f"# sbx-{name}\n\nFictional sandbox test repository. Do not run it outside the sandbox.\n"
    if "README.md" not in files:
        files = {"README.md": Entry(readme.encode()), **files}
    commit = Commit()
    commit.tree = _tree(repo, files)
    # Fixed, so the same input always gives the same commit id and --check can compare.
    commit.author = commit.committer = b"LearnOps test <test@example.test>"
    commit.author_time = commit.commit_time = 0
    commit.author_timezone = commit.commit_timezone = 0
    commit.message = f"sandbox test sample: {name}\n".encode()
    return commit


def _expected(name: str, size_mb: int) -> bytes:
    from dulwich.repo import MemoryRepo

    repo = MemoryRepo()
    return _commit(repo, name, SAMPLES[name].files(size_mb)).id


def write(folder: Path, name: str, size_mb: int) -> None:
    with Repo.init_bare(str(folder / f"sbx-{name}.git"), mkdir=True) as repo:
        commit = _commit(repo, name, SAMPLES[name].files(size_mb))
        repo.object_store.add_object(commit)
        repo.refs[b"refs/heads/main"] = commit.id
        repo.refs.set_symbolic_ref(b"HEAD", b"refs/heads/main")


def matches(folder: Path, name: str, size_mb: int) -> bool:
    target = folder / f"sbx-{name}.git"
    if not target.is_dir():
        return False
    expected = _expected(name, size_mb)
    try:
        with Repo(str(target)) as repo:
            return repo.head() == expected and _intact(repo, expected)
    except Exception:  # a damaged object can raise many kinds of error
        return False


def _intact(repo: Repo, commit: bytes) -> bool:
    """Every object the commit needs can be read and still has the content its id names."""
    pending = [commit]
    while pending:
        wanted = pending.pop()
        item = repo[wanted]
        raw = item.as_raw_string()
        if (
            sha1(b"%s %d\0" % (item.type_name, len(raw)) + raw).hexdigest().encode()
            != wanted
        ):
            return False
        if isinstance(item, Commit):
            pending.append(item.tree)
        elif isinstance(item, Tree):
            pending += [e.sha for e in item.iteritems() if e.mode != SUBMODULE]
    return True


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write the sandbox's malicious test repositories."
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--large-mb", type=int, default=250)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="list what would be written"
    )
    mode.add_argument(
        "--check", action="store_true", help="compare the folder with what is expected"
    )
    args = parser.parse_args(argv)
    if args.large_mb < 1:
        parser.error("--large-mb must be 1 or more")

    if args.check:
        wrong = [n for n in SAMPLES if not matches(args.folder, n, args.large_mb)]
        for name in wrong:
            print(f"missing or changed: sbx-{name}.git")
        return 1 if wrong else 0
    if args.dry_run:
        for name, sample in SAMPLES.items():
            print(f"would write sbx-{name}.git ({sample.tests})")
        return 0
    taken = [n for n in SAMPLES if (args.folder / f"sbx-{n}.git").exists()]
    if taken:
        print("already there; delete the folder and run again", file=sys.stderr)
        return 1
    args.folder.mkdir(parents=True, exist_ok=True)
    for name, sample in SAMPLES.items():
        write(args.folder, name, args.large_mb)
        print(f"wrote sbx-{name}.git ({sample.tests})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
