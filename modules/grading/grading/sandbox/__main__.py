"""`python -m grading.sandbox`: the reaper once, `--dry-run`, `--check` or `--run` (design 6, 9.2).

`--run` takes check jobs until stopped; `--once` takes at most one. With `--dry-run` or `--check` it
claims nothing. There is nothing to undo for the reaper, since only expired sandbox containers and
volumes are removed; a job that is interrupted runs again when its lease ends.
"""

from __future__ import annotations

import argparse
import os
import shlex
import signal
import sys
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, TextIO

import docker
from docker.errors import DockerException

from grading import messages
from grading.sandbox import check, firewall, reaper, service
from grading.sandbox.docker_backend import DockerBackend
from grading.sandbox.volumes import HelperVolumes


def _seconds(env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name, "").strip() or str(default)
    if not value.isdecimal():
        raise ValueError(name)
    return int(value)


def _connect_database(url: str) -> Any:
    import psycopg  # only the job loop needs it

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def _run(
    args: argparse.Namespace,
    env: Mapping[str, str],
    connect: Callable[[], Any],
    database: Callable[[str], Any],
    say: Callable[[str], None],
) -> int:
    try:
        config = service.load(env, claims=not (args.dry_run or args.check))
        grace = _seconds(env, "GRADING_SANDBOX_REAPER_GRACE_S", 120)
    except ValueError as error:  # its text is the setting's name
        say(messages.SANDBOX_BAD_SETTING.format(name=error))
        return 2
    if args.dry_run:
        say(
            messages.SANDBOX_WOULD_RUN.format(
                images=", ".join(sorted(config.jobs.images)),
                hosts=len(config.docker.hosts),
            )
        )
        return 0
    try:
        client = connect()
        client.ping()
    except DockerException:
        say(messages.SANDBOX_NO_DOCKER)
        return 2
    if args.check:
        try:
            database(config.database_url).close()
        except Exception:  # the message must not carry the address or password
            say(messages.SANDBOX_FAIL.format(what="the database accepts a connection"))
            return 1
        say(messages.SANDBOX_PASS.format(what="the database accepts a connection"))
        return _checks(client, env, say, args.firewall_rules)
    path = env.get("GRADING_SANDBOX_LOCK_FILE", "").strip() or service.LOCK_FILE
    try:
        lock = service.lock_host(path)
    except OSError:
        say(messages.SANDBOX_BAD_SETTING.format(name="GRADING_SANDBOX_LOCK_FILE"))
        return 2
    if lock is None:  # held until the process ends
        say(messages.SANDBOX_ALREADY_RUNNING)
        return 2
    volumes = HelperVolumes(client, config.helper, config.work_mb)
    try:
        clean = service.clean_start(client, volumes, time.time())
    except DockerException:
        say(messages.SANDBOX_NO_DOCKER)
        return 2
    if not clean:
        say(messages.SANDBOX_NOT_CLEAN)
        return 1
    max_age = config.jobs.total_timeout_s + grace
    stop = threading.Event()
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, lambda *_: stop.set())
    return service.serve(
        lambda: database(config.database_url),
        DockerBackend(client, config.docker, volumes),
        config.jobs,
        lambda: service.reap_with(client, max_age, volumes, time.time()),
        stop,
        once=args.once,
    )


def _checks(
    client: Any,
    env: Mapping[str, str],
    say: Callable[[str], None],
    rules_from: str | None = None,
) -> int:
    images = check.listed_images(Path(env["GRADING_SANDBOX_IMAGE_DIGESTS"].strip()))
    network = env.get("GRADING_SANDBOX_CLONE_NETWORK", "").strip()
    passed = True
    network = network or "grading-clone"
    for what, ok in check.run_checks(client, images, network):
        line = messages.SANDBOX_PASS if ok else messages.SANDBOX_FAIL
        say(line.format(what=what))
        passed = passed and ok
    if rules_from is None:
        say(messages.SANDBOX_NOT_CHECKED)
        return 0 if passed else 1
    try:
        text = (
            sys.stdin.read()
            if rules_from == "-"
            else Path(rules_from).read_text("utf-8")
        )
        addresses = list(service._hosts(env).values())
    except service.SettingError as error:
        say(messages.SANDBOX_BAD_SETTING.format(name=error))
        return 2
    except (OSError, ValueError):
        say(messages.SANDBOX_NO_RULES)
        return 2
    subnets = check.clone_subnets(client, network)
    for what, ok in firewall.check_rules(text, addresses, subnets):
        line = messages.SANDBOX_PASS if ok else messages.SANDBOX_FAIL
        say(line.format(what=what))
        passed = passed and ok
    say(messages.SANDBOX_STILL_NOT_CHECKED)
    return 0 if passed else 1


def main(
    argv: Sequence[str] | None = None,
    *,
    environ: Mapping[str, str] | None = None,
    connect: Callable[[], Any] = docker.from_env,
    database: Callable[[str], Any] = _connect_database,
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
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--firewall-rules", metavar="FILE")
    args = parser.parse_args(argv)
    if args.dry_run and args.check:
        say(messages.SANDBOX_BOTH_MODES)
        return 2
    if args.run:
        return _run(args, env, connect, database, say)
    try:
        max_age = _seconds(env, "GRADING_SANDBOX_TIMEOUT_S", 600)
        max_age += _seconds(env, "GRADING_SANDBOX_REAPER_GRACE_S", 120)
        if args.check:
            listed = env.get("GRADING_SANDBOX_IMAGE_DIGESTS", "").strip()
            check.listed_images(Path(listed))  # said before Docker is touched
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
            return _checks(client, env, say, args.firewall_rules)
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
