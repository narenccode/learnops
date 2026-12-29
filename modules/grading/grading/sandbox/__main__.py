"""`python -m grading.sandbox`: the reaper once, `--dry-run`, or `--check` (design 6, 9.2.7).

Running jobs is not here yet. There is nothing to undo, since only expired sandbox containers and volumes are removed.
"""

from __future__ import annotations

import argparse
import os
import shlex
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

import docker
from docker.errors import DockerException

from grading import messages
from grading.sandbox import check, reaper
from grading.sandbox.volumes import HelperVolumes


def _seconds(env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name, "").strip() or str(default)
    if not value.isdecimal():
        raise ValueError(name)
    return int(value)


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    connect: Callable[[], Any] = docker.from_env,
    out: TextIO | None = None,
) -> int:
    env = os.environ if environ is None else environ
    stdout = sys.stdout if out is None else out

    def say(text: str) -> None:
        print(text, file=stdout)

    parser = argparse.ArgumentParser(
        prog="python -m grading.sandbox", description=messages.SANDBOX_HELP
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    if args.dry_run and args.check:
        say(messages.SANDBOX_BOTH_MODES)
        return 2
    try:
        max_age = _seconds(env, "GRADING_SANDBOX_TIMEOUT_S", 600)
        max_age += _seconds(env, "GRADING_SANDBOX_REAPER_GRACE_S", 120)
        images = {}
        if args.check:
            listed = env.get("GRADING_SANDBOX_IMAGE_DIGESTS", "").strip()
            images = check.listed_images(Path(listed))
    except (ValueError, OSError) as error:
        name = str(error) if str(error).startswith("GRADING_") else None
        say(
            messages.SANDBOX_BAD_SETTING.format(
                name=name or "GRADING_SANDBOX_IMAGE_DIGESTS"
            )
        )
        return 2
    try:
        client = connect()
        client.ping()
        if args.check:
            network = env.get("GRADING_SANDBOX_CLONE_NETWORK", "").strip()
            passed = True
            for what, ok in check.run_checks(
                client, images, network or "grading-clone"
            ):
                line = messages.SANDBOX_PASS if ok else messages.SANDBOX_FAIL
                say(line.format(what=what))
                passed = passed and ok
            say(messages.SANDBOX_NOT_CHECKED)
            return 0 if passed else 1
        helper = shlex.split(env.get("GRADING_SANDBOX_VOLUME_HELPER", ""))
        volumes = HelperVolumes(client, helper) if helper else None
        delete_work = volumes.delete if volumes else None
        found = failed = 0
        for one in reaper.expired(client, max_age, time.time(), delete_work):
            found += 1
            if args.dry_run:
                line = messages.SANDBOX_WOULD_REMOVE
            elif reaper.remove(one):
                line = messages.SANDBOX_REMOVED
            else:
                line, failed = messages.SANDBOX_NOT_REMOVED, failed + 1
            say(line.format(kind=one.kind, name=one.name))
        if volumes:  # after Docker's own: folders Docker no longer knows, or never did
            jobs, pruned = volumes.prune(max_age, dry_run=args.dry_run)
            line = (
                messages.SANDBOX_WOULD_REMOVE
                if args.dry_run
                else messages.SANDBOX_REMOVED
            )
            for job in jobs:
                found += 1
                say(line.format(kind="work folder", name=job))
            if not pruned:
                found, failed = found + 1, failed + 1
                say(messages.SANDBOX_PRUNE_FAILED)
        else:  # never report a clean host when the folders could not even be looked at
            found, failed = found + 1, failed + 1
            say(messages.SANDBOX_FOLDERS_NOT_CHECKED)
        if not found:
            say(messages.SANDBOX_NOTHING)
        return 1 if failed else 0
    except DockerException:
        say(messages.SANDBOX_NO_DOCKER)
        return 2


if __name__ == "__main__":
    sys.exit(main())
