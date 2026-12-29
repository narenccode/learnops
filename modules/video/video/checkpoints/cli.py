"""`python -m video.checkpoints <lesson> [--chapter N] [--dry-run | --check | --remove] [--config FILE]`.

Drafts checkpoint questions for an approved lesson (FR-V-14, design 15.5). It never approves.
Exit codes (design section 6, OPS-05): 0 done or OK, 1 a chapter was not drafted or --check found
problems, 2 error. `<lesson>` is `courses/<course>/<module>/<lesson>`. --config is a YAML file of
non-secret options; the command line wins over it (decision 0020).
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, NoReturn

import yaml
from media_storage.base import MediaStore, StorageError
from media_storage.config import StorageConfigError, StorageSettings, create_store
from model_interface import ModelError
from model_interface.config import ConfigError as ModelConfigError

from video.chapters import step as chapters_step
from video.checkpoints import draft_messages as messages
from video.checkpoints import drafting, step
from video.model_calls import CallLogError, model_calls_logged

CONFIG_TYPES: dict[str, type] = {
    "lesson": str,
    "chapter": int,
    "dry-run": bool,
    "check": bool,
    "remove": bool,
}


class _Refused(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        # argparse's own text can repeat what was typed, which may be a secret pasted by mistake.
        raise _Refused(messages.BAD_OPTIONS)


def _parser() -> _Parser:
    parser = _Parser(prog="python -m video.checkpoints", description=__doc__)
    parser.add_argument("lesson", nargs="?", help="courses/<course>/<module>/<lesson>")
    parser.add_argument("--chapter", help="draft only this chapter (a number)")
    parser.add_argument(
        "--dry-run", action="store_true", help="show the plan, change nothing"
    )
    parser.add_argument(
        "--check", action="store_true", help="say which chapters have questions"
    )
    parser.add_argument(
        "--remove", action="store_true", help="undo: delete the lesson's checkpoints"
    )
    parser.add_argument("--config", type=Path, help="YAML file of these options")
    return parser


def _read_config(path: Path) -> dict[str, Any]:
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - a YAML error can quote the file
        raise _Refused(messages.CONFIG_FAILED) from None
    if not isinstance(loaded, dict):
        raise _Refused(messages.CONFIG_FAILED)
    for key, value in loaded.items():
        wanted = CONFIG_TYPES.get(key)
        # bool is an int in Python, so a number option must refuse it explicitly.
        if wanted is None or not isinstance(value, wanted):
            raise _Refused(messages.CONFIG_FAILED)
        if wanted is int and isinstance(value, bool):
            raise _Refused(messages.CONFIG_FAILED)
    return loaded


def _chapter_number(value: object) -> int | None:
    if value is None:
        return None
    text = str(value)
    if not (text.isascii() and text.isdigit()):
        raise _Refused(messages.NO_SUCH_CHAPTER.format(count="the lesson's"))
    return int(text)


def _connect(url: str) -> Any:
    import psycopg  # only a real run needs the driver

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def _repository(env: Mapping[str, str], connect: Callable[[str], Any]) -> Any:
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        raise _Refused(messages.NO_DATABASE)
    from video.checkpoints.repository import PostgresRepository

    return PostgresRepository(connect(url))


def _plan(env: Mapping[str, str], chapters: list[drafting.Chapter], kept: int) -> int:
    print(
        messages.DRY_RUN.format(
            count=len(chapters),
            questions=step.question_count(env),
            revision="the current",
            kept=kept,
        )
    )
    return 0


def _check(chapters: list[drafting.Chapter], rows: list[drafting.Row]) -> int:
    revision = drafting.revision_for(rows)
    by_chapter = {r.chapter: r.state for r in rows if r.revision == revision}
    problems = 0
    for chapter in chapters:
        state = by_chapter.get(chapter.number)
        if state is None:
            print(messages.CHECK_MISSING.format(number=chapter.number))
            problems += 1
        elif state == "stale":
            print(messages.CHECK_STALE.format(number=chapter.number))
            problems += 1
    if not problems:
        states = ", ".join(sorted(set(by_chapter.values())))
        print(messages.CHECK_OK.format(count=len(chapters), states=states))
    return 1 if problems else 0


def main(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    store: MediaStore | None = None,
    repository: drafting.Repository | None = None,
    connect: Callable[[str], Any] = _connect,
    log_calls: bool | None = None,
) -> int:
    env = os.environ if env is None else env
    try:
        options = _parser().parse_args(argv)
        config = _read_config(options.config) if options.config else {}
        lesson = options.lesson or config.get("lesson")
        chapter_option = (
            options.chapter if options.chapter is not None else config.get("chapter")
        )
        dry_run = options.dry_run or bool(config.get("dry-run"))
        check = options.check or bool(config.get("check"))
        remove = options.remove or bool(config.get("remove"))
        if check and remove:
            raise _Refused(messages.CONFLICT)
        if not drafting.enabled(env):
            raise _Refused(messages.OFF)
        if not lesson:
            raise drafting.DraftError(messages.NOT_A_LESSON)
        course, lesson_id = drafting.split_folder(lesson)
        only = _chapter_number(chapter_option)
        repo = repository if repository is not None else _repository(env, connect)
        if remove:
            # Removal only needs the lesson to exist: it must work after the lesson stopped being
            # approved or ready, and it never reads the media store.
            record = drafting.find_lesson(repo, course, lesson_id)
            count = repo.remove(record, dry_run=dry_run)
            print(
                (messages.REMOVE_DRY if dry_run else messages.REMOVED).format(
                    count=count
                )
            )
            return 0
        record = drafting.check_lesson(repo, course, lesson_id)
        if store is None:
            store = create_store(StorageSettings.from_env(os.environ))
        chapters = drafting.read_chapters(store, lesson)
        chosen = drafting.targets(chapters, only)
        rows = repo.rows_of(record)
        if check:
            return _check(chapters, rows)
        if dry_run:
            kept = drafting.approved_in(rows, drafting.revision_for(rows))
            return _plan(env, chosen, len([c for c in chosen if c.number in kept]))
        # The call is logged to shared.model_calls (PRD B5.3); without a logger no model is called.
        with model_calls_logged(env, connect, enabled=log_calls):
            outcome = drafting.draft_lesson(
                store, repo, record, lesson, lesson_id, chapters, only, env
            )
        return _report(outcome, len(chosen))
    except (
        _Refused,
        drafting.DraftError,
        step.StepError,
        chapters_step.StepError,
    ) as error:
        print(str(error), file=sys.stderr)
    except (StorageConfigError, CallLogError) as error:
        print(str(error), file=sys.stderr)
    except StorageError:
        # The error's text can hold paths or bucket details, so it is not shown.
        print(messages.STORE_FAILED, file=sys.stderr)
    except (ModelError, ModelConfigError) as error:
        print(
            f"The model could not be used ({type(error).__name__}): {error}",
            file=sys.stderr,
        )
    except Exception as error:  # noqa: BLE001 - a crash would exit 1, which means "--check found problems"
        print(messages.FAILED.format(kind=type(error).__name__), file=sys.stderr)
    return 2


def _report(outcome: drafting.Outcome, total: int) -> int:
    for number, count in outcome.drafted:
        print(
            messages.DRAFTED.format(
                number=number, count=count, revision=outcome.revision
            )
        )
    for number in outcome.kept:
        print(messages.KEPT.format(number=number))
    for number, reason in outcome.failed:
        print(messages.FAILED_CHAPTER.format(number=number, reason=reason))
    print(messages.SUMMARY.format(drafted=len(outcome.drafted), total=total))
    if outcome.drafted:
        print(messages.UNDO)
    return 1 if outcome.failed else 0
