"""`python -m video.bbb [--check | --dry-run | --watch] [--config FILE]` (FR-V-09).

One poll; with --watch, a poll every `VIDEO_BBB_POLL_SECONDS` until stopped, waiting longer each time
BigBlueButton cannot be read. Exit codes (design section 6, OPS-05): 0 done or nothing new, 1 something new is waiting
(--check) or a recording was left, 2 error.
"""

from __future__ import annotations

import argparse
import os
import signal
import sys
import threading
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml

from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageConfigError, StorageSettings, create_store
from video.bbb import intake, messages
from video.bbb.client import BbbError, Client
from video.bbb.repository import STUCK_AFTER_HOURS, PostgresRepository, Repository

CONFIG_KEYS = ("dry-run", "check")
DEFAULT_POLL_SECONDS = 300
LONGEST_WAIT_SECONDS = 3600  # the back-off stops growing here (PRD C4.8)


class _Refused(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Refused(messages.BAD_OPTIONS)


def _config(path: Path | None) -> dict[str, Any]:
    if path is None:
        return {}
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, yaml.YAMLError):
        raise _Refused(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict) or not all(
        k in CONFIG_KEYS and isinstance(v, bool) for k, v in loaded.items()
    ):
        raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _required(env: Mapping[str, str], name: str) -> str:
    value = env.get(name, "").strip()
    if not value or value == "CHANGE_ME":
        raise _Refused(messages.BAD_SETTING.format(name=name))
    return value


def _connect(url: str) -> Repository:
    import psycopg  # only a real run needs the driver

    return PostgresRepository(psycopg.connect(url, autocommit=True, connect_timeout=10))


def _seconds(env: Mapping[str, str]) -> int:
    raw = env.get("VIDEO_BBB_POLL_SECONDS", "").strip() or str(DEFAULT_POLL_SECONDS)
    if not (
        raw.isascii() and raw.isdigit() and len(raw) < 6 and 30 <= int(raw) <= 86400
    ):
        raise _Refused(messages.BAD_SECONDS)
    return int(raw)


def _watch(one_poll: Callable[[], object], seconds: int, stop: threading.Event) -> int:
    print(messages.WATCHING.format(seconds=seconds))
    wait = 0
    while not stop.wait(wait):
        try:
            one_poll()
            wait = seconds
        except Exception as error:  # noqa: BLE001 - keep polling; the text can hold addresses
            _report(error)
            wait = min(max(wait, seconds) * 2, max(seconds, LONGEST_WAIT_SECONDS))
            print(messages.RETRY_IN.format(seconds=wait), file=sys.stderr)
    return 0


def _report_problems(repo: Repository) -> int:
    """For --check: recordings given up on, and lessons left uploading. Returns how many."""
    given_up, stuck = repo.given_up(), repo.stuck()
    for record, folder in given_up:
        print(messages.CHECK_GIVEN_UP.format(record=record, folder=folder))
    for record, folder in stuck:
        print(
            messages.CHECK_STUCK.format(
                hours=STUCK_AFTER_HOURS, record=record, folder=folder
            )
        )
    return len(given_up) + len(stuck)


def _report(error: Exception) -> None:
    if isinstance(error, BbbError):
        message = messages.UNREACHABLE
    elif isinstance(error, StorageError | StorageConfigError):
        message = messages.FAILED.format(kind="storage")
    else:
        message = messages.FAILED.format(kind=type(error).__name__)
    print(message, file=sys.stderr)


def _stop_on_signals() -> threading.Event:
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    return stop


def _run(
    argv: Sequence[str] | None,
    env: Mapping[str, str],
    source: intake.Source | None,
    repo: Repository | None,
    store: MediaStore | None,
    stop: threading.Event | None,
) -> int:
    parser = _Parser(prog="python -m video.bbb", description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="exit 1 when something is new"
    )
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--watch", action="store_true", help="poll until stopped")
    parser.add_argument("--config", type=Path, help="YAML file of options")
    options = parser.parse_args(argv)
    config = _config(options.config)
    check = options.check or config.get("check", False)
    dry_run = check or options.dry_run or config.get("dry-run", False)
    if options.watch and dry_run:
        raise _Refused(messages.BAD_OPTIONS)
    if env.get("FEATURE_BBB_INTAKE", "").strip().lower() != "true":
        print(messages.NOT_ON)
        return 0
    if source is None:
        url = _required(env, "BBB_URL")
        if not url.startswith("https://"):
            raise _Refused(messages.BAD_SETTING.format(name="BBB_URL"))
        source = Client(url, _required(env, "BBB_SECRET"))
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if repo is None and not url:
        raise _Refused(messages.NO_DATABASE)
    store = store or create_store(StorageSettings.from_env(env))

    def one_poll() -> tuple[int, int]:
        # A new connection each time, so a dropped one does not end the watcher.
        current = repo or _connect(url)
        try:
            if check:
                last = current.last_poll()
                print(
                    messages.LAST_POLL.format(when=last)
                    if last
                    else messages.NEVER_POLLED
                )
            added, left = intake.poll(source, current, store, print, dry_run=dry_run)
            if check:
                left += _report_problems(current)
            if not dry_run:
                current.poll_succeeded()
                print(messages.DONE.format(added=added, skipped=left))
                if added:
                    print(messages.UNDO)
            return added, left
        finally:
            if repo is None:
                current.close()

    if options.watch:
        seconds = _seconds(env)
        return _watch(one_poll, seconds, stop or _stop_on_signals())
    added, left = one_poll()
    if check:
        return 1 if added or left else 0
    return 1 if left else 0


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    source: intake.Source | None = None,
    repo: Repository | None = None,
    store: MediaStore | None = None,
    stop: threading.Event | None = None,
) -> int:
    try:
        return _run(argv, os.environ if env is None else env, source, repo, store, stop)
    except _Refused as refused:
        print(refused, file=sys.stderr)
    except BbbError:
        print(messages.UNREACHABLE, file=sys.stderr)
    except (StorageError, StorageConfigError):
        print(messages.FAILED.format(kind="storage"), file=sys.stderr)
    except Exception as error:  # noqa: BLE001 - the text can hold addresses
        print(messages.FAILED.format(kind=type(error).__name__), file=sys.stderr)
    return 2
