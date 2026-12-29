#!/usr/bin/python3 -I
"""Create and delete one size-capped work folder per sandbox job (FR-G-02; design 9.2.2 step 2, Q59).

The only part of the sandbox that runs as root on the sandbox host. It takes a job id and a size,
nothing else: every path is fixed here, and it never reads what a job wrote. Undo of `create` is
`delete`.

    learnops-workvolume [--dry-run] create <job-id> [--size-mb 512]
    learnops-workvolume [--dry-run] delete <job-id>
    learnops-workvolume [--dry-run] prune --older-than <seconds>
    learnops-workvolume --check
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Sequence
from pathlib import Path

BASE = Path("/var/lib/learnops-sandbox/volumes")
# Root-owned. One line, `owner=<uid>`: the host uid that the containers' user 10001 maps to.
CONFIG = Path("/etc/learnops-sandbox/workvolume.conf")
TOOLS = {
    "mkfs": "/usr/sbin/mkfs.ext4",
    "mount": "/usr/bin/mount",
    "umount": "/usr/bin/umount",
}
JOB_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
MAX_SIZE_MB = 2048
MAX_INODES = 65536
INODES_PER_MB = 128  # one per 8 KB, so a small volume can hold its inode table

MOUNTINFO = Path("/proc/self/mountinfo")
LOOPS = Path(
    "/sys/block"
)  # loopN/loop/backing_file names the image a loop device serves

Run = Callable[[Sequence[str]], None]


class Refused(Exception):
    pass


def _run(argv: Sequence[str]) -> None:
    subprocess.run(argv, check=True, stdout=subprocess.DEVNULL, env={}, timeout=60)


def _owner(config: Path) -> int:
    try:
        text = config.read_text(encoding="ascii").strip()
    except FileNotFoundError:
        return 10001
    name, _, value = text.partition("=")
    if name != "owner" or not value.isdecimal() or int(value) == 0:
        raise Refused("the configuration file is wrong")
    return int(value)


class Volumes:
    def __init__(
        self,
        base: Path = BASE,
        config: Path = CONFIG,
        run: Run = _run,
        mounted: Callable[[Path], bool] = os.path.ismount,
        mountinfo: Path = MOUNTINFO,
        loops: Path = LOOPS,
    ) -> None:
        self.base, self.config, self.run, self.mounted = base, config, run, mounted
        self.mountinfo, self.loops = mountinfo, loops

    def _paths(self, job_id: str) -> tuple[Path, Path]:
        if not JOB_ID.fullmatch(job_id):
            raise Refused("the job id is not a UUID")
        image, folder = self.base / f"{job_id}.img", self.base / job_id
        if image.is_symlink() or folder.is_symlink() or self.base.is_symlink():
            raise Refused("a symbolic link is in the way")
        return image, folder

    def create(self, job_id: str, size_mb: int) -> Path:
        image, folder = self._paths(job_id)
        if not 1 <= size_mb <= MAX_SIZE_MB:
            raise Refused(f"the size must be 1 to {MAX_SIZE_MB} MB")
        if image.exists() or folder.exists():
            raise Refused("this job already has a volume")
        owner = _owner(self.config)
        self.base.mkdir(mode=0o711, parents=True, exist_ok=True)
        # It holds learner files, so never readable by others, not even for a moment. Outside the
        # `try`: a file that is already there is not ours to delete.
        handle = os.open(image, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(handle, "wb") as file:
                file.truncate(size_mb << 20)
            self.run(
                [
                    TOOLS["mkfs"],
                    "-q",
                    "-F",
                    "-m",
                    "0",
                    "-N",
                    str(min(MAX_INODES, size_mb * INODES_PER_MB)),
                ]
                + ["-E", f"root_owner={owner}:{owner}", str(image)]
            )
            folder.mkdir(mode=0o700)
            self.run(
                [TOOLS["mount"], "-o", "loop,nosuid,nodev", str(image), str(folder)]
            )
            folder.chmod(
                0o700
            )  # the new file system's own root, not the folder under it
        except BaseException:
            self.delete(job_id)
            raise
        return folder

    def delete(self, job_id: str) -> None:
        """Safe to repeat. Raises while the volume is still in use, and leaves it then."""
        image, folder = self._paths(job_id)
        # Asked first and always: `umount` of the folder succeeds while a bind mount (a container's
        # volume) of the same device exists, and a later call finds the folder already unmounted.
        device = self._loop_device(image) if image.exists() else None
        if device is None and folder.exists() and self.mounted(folder):
            raise Refused("the volume is mounted but its device cannot be found")
        if device is not None and self._used_elsewhere(device, folder):
            raise Refused("the volume is still in use")
        if folder.exists():
            if self.mounted(folder):
                self.run([TOOLS["umount"], str(folder)])
            folder.rmdir()  # never recursive: a folder that is not empty was not unmounted
        image.unlink(missing_ok=True)

    def _loop_device(self, image: Path) -> str | None:
        """The `major:minor` of the loop device that serves the image, or None if none does.

        Raises Refused when the kernel's list cannot be read: unknown counts as in use.
        """
        if not self.loops.is_dir():
            raise Refused("the loop devices cannot be listed")
        for backing in sorted(self.loops.glob("loop*/loop/backing_file")):
            name = backing.read_text(encoding="utf-8", errors="replace").strip()
            if name.removesuffix(" (deleted)") == str(image):
                return (
                    (backing.parent.parent / "dev").read_text(encoding="ascii").strip()
                )
        return None

    def _used_elsewhere(self, device: str, folder: Path) -> bool:
        """Is that device mounted anywhere but the job's own folder? An unreadable table raises."""
        lines = self.mountinfo.read_text(
            encoding="utf-8", errors="replace"
        ).splitlines()
        # Fields 3 and 5 of a line: the device (major:minor) and the mount point.
        mounts = [(f[2], f[4]) for f in (line.split() for line in lines) if len(f) > 4]
        return any(d == device and point != str(folder) for d, point in mounts)

    def older_than(self, seconds: int) -> list[str]:
        if not self.base.is_dir():
            return []
        limit = time.time() - seconds
        return sorted(
            image.stem
            for image in self.base.glob("*.img")
            # The change time, which a job cannot set back, of the file this helper made.
            if JOB_ID.fullmatch(image.stem) and image.lstat().st_ctime < limit
        )

    def check(self) -> list[str]:
        problems = [f"{p} is missing" for p in TOOLS.values() if not shutil.which(p)]
        if os.geteuid() != 0:
            problems.append("not running as root")
        try:
            _owner(self.config)
        except Refused as error:
            problems.append(str(error))
        return problems


def main(argv: Sequence[str] | None = None, volumes: Volumes | None = None) -> int:
    parser = argparse.ArgumentParser(prog="learnops-workvolume")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("action", nargs="?", choices=("create", "delete", "prune"))
    parser.add_argument("job_id", nargs="?")
    parser.add_argument("--size-mb", type=int, default=512)
    parser.add_argument("--older-than", type=int)
    args = parser.parse_args(argv)
    volumes = volumes or Volumes()
    try:
        if args.check:
            problems = volumes.check()
            print("\n".join(problems) or "ready")
            return 1 if problems else 0
        if args.action == "prune":
            # A young volume may belong to a running job.
            if args.older_than is None or args.older_than < 600:
                raise Refused("prune needs --older-than of at least 600 seconds")
            failed = 0
            for job_id in volumes.older_than(args.older_than):
                if args.dry_run:
                    print(f"would delete {job_id}")
                    continue
                try:
                    volumes.delete(job_id)
                    print(f"deleted {job_id}")
                except (Refused, OSError, subprocess.SubprocessError):
                    print(f"could not delete {job_id}", file=sys.stderr)
                    failed = 1
            return failed
        if args.action is None or args.job_id is None:
            parser.error("give create, delete or prune")
        if args.dry_run:
            volumes._paths(args.job_id)
            print(f"would {args.action} {args.job_id}")
        elif args.action == "create":
            print(volumes.create(args.job_id, args.size_mb))
        else:
            volumes.delete(args.job_id)
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except (OSError, subprocess.SubprocessError) as error:
        print(f"failed: {type(error).__name__}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
