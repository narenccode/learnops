"""`python -m video.bbb [--check | --dry-run] [--config FILE]` (FR-V-09).

One poll. Exit codes (design section 6, OPS-05): 0 done or nothing new, 1 something new is waiting
(--check) or a recording was left, 2 error.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml

from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageConfigError, StorageSettings, create_store
from video.bbb import intake, messages
from video.bbb.client import BbbError, Client
from video.bbb.repository import PostgresRepository, Repository

CONFIG_KEYS = ("dry-run", "check")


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


def _run(
    argv: Sequence[str] | None,
    env: Mapping[str, str],
    source: intake.Source | None,
    repo: Repository | None,
    store: MediaStore | None,
) -> int:
    parser = _Parser(prog="python -m video.bbb", description=__doc__)
    parser.add_argument(
        "--check", action="store_true", help="exit 1 when something is new"
    )
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--config", type=Path, help="YAML file of options")
    options = parser.parse_args(argv)
    config = _config(options.config)
    check = options.check or config.get("check", False)
    dry_run = check or options.dry_run or config.get("dry-run", False)
    if env.get("FEATURE_BBB_INTAKE", "").strip().lower() != "true":
        print(messages.NOT_ON)
        return 0
    if source is None:
        url = _required(env, "BBB_URL")
        if not url.startswith("https://"):
            raise _Refused(messages.BAD_SETTING.format(name="BBB_URL"))
        source = Client(url, _required(env, "BBB_SECRET"))
    if repo is None:
        url = env.get("VIDEO_DATABASE_URL", "").strip()
        if not url:
            raise _Refused(messages.NO_DATABASE)
        repo = _connect(url)
    store = store or create_store(StorageSettings.from_env(env))
    added, left = intake.poll(source, repo, store, print, dry_run=dry_run)
    if check:
        return 1 if added or left else 0
    if not dry_run:
        print(messages.DONE.format(added=added, skipped=left))
        if added:
            print(messages.UNDO)
    return 1 if left else 0


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    source: intake.Source | None = None,
    repo: Repository | None = None,
    store: MediaStore | None = None,
) -> int:
    try:
        return _run(argv, os.environ if env is None else env, source, repo, store)
    except _Refused as refused:
        print(refused, file=sys.stderr)
    except BbbError:
        print(messages.UNREACHABLE, file=sys.stderr)
    except (StorageError, StorageConfigError):
        print(messages.FAILED.format(kind="storage"), file=sys.stderr)
    except Exception as error:  # noqa: BLE001 - the text can hold addresses
        print(messages.FAILED.format(kind=type(error).__name__), file=sys.stderr)
    return 2
