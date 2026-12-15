"""`python -m video.remove FOLDER [--check] [--dry-run] [--config FILE]`: remove one lesson (design
section 6, the undo of `video process`).

The folder and any waiting version move to `.trash/removed/` and the lesson is hidden. It can be restored
for 30 days with `python -m video.retention --restore FOLDER`. Exit codes: 0 done or removable, 1 cannot
be removed now (--check), 2 error.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping, Sequence
from functools import partial
from pathlib import Path

from media_storage.base import MediaStore
from media_storage.config import StorageSettings, create_store
from video.retention import actions, cli, messages
from video.retention.repository import REMOVE_ACTOR, Repository


def _parser() -> cli._Parser:
    parser = cli._Parser(prog="python -m video.remove", description=__doc__)
    parser.add_argument("folder", help="courses/<course>/<module>/<lesson>")
    parser.add_argument(
        "--check", action="store_true", help="say whether it can be removed"
    )
    parser.add_argument("--dry-run", action="store_true", help="change nothing")
    parser.add_argument("--config", type=Path, help="YAML file of options")
    return parser


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    store: MediaStore | None = None,
    connect: Callable[[str], Repository] = partial(cli._connect, actor=REMOVE_ACTOR),
    ask: Callable[[str], str] = cli._ask,
) -> int:
    values = os.environ if env is None else env

    def run() -> int:
        options = _parser().parse_args(argv)
        config = (
            cli._read_config(options.config, ("dry-run", "check"))
            if options.config
            else {}
        )
        folder, course, lesson_id = cli._folder(options.folder)
        url = values.get("VIDEO_DATABASE_URL", "").strip()
        if not url:
            raise cli._Refused(messages.NO_DATABASE)
        media = store or create_store(StorageSettings.from_env(values))
        repo = connect(url)
        try:
            lesson = repo.lesson(course, lesson_id)
            if lesson is None:
                raise cli._Refused(messages.NO_LESSON)
            check = options.check or config.get("check", False)
            if repo.is_busy(lesson.id):
                if check:
                    print(messages.BUSY)
                    return 1
                raise cli._Refused(messages.BUSY)
            if check or options.dry_run or config.get("dry-run", False):
                count = len(actions.lesson_keys(media, folder))
                print(messages.CAN_REMOVE.format(folder=folder, count=count))
                return 0
            if ask(messages.CONFIRM_REMOVE.format(folder=folder)).strip() != "yes":
                raise cli._Refused(messages.NOT_CONFIRMED)
            if not actions.remove_lesson(media, repo, lesson):
                raise cli._Refused(messages.BUSY)
            print(messages.REMOVED_DONE.format(folder=folder))
            return 0
        finally:
            repo.close()

    return cli.guarded(run)
