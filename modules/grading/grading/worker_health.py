"""`python -m grading.worker_health <kind>`: the health check of one worker container (PRD OPS-03).

Exit 0 when this host's worker of that kind wrote its heartbeat (`grading.worker_heartbeat`) in the last
120 s, 1 when it did not or the database did not answer. Compose runs it every 30 s. It reads one row and
never reaches Moodle or the model, unlike `python -m grading.worker <kind> --check`, which does a full check
and would call Moodle every 30 s while jobs are queued. It prints one line and never the database address.
Undo: nothing to undo; it changes nothing.
"""

from __future__ import annotations

import math
import os
import socket
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any, TextIO

from . import messages
from .web.health import RECENT_S
from .worker import KINDS

TIMEOUT_S = 3  # Compose's own timeout for the check is 5 s.
RECENT = (
    "SELECT 1 FROM grading.worker_heartbeat WHERE worker = %s AND host = %s "
    "AND last_seen > now() - make_interval(secs => %s)"
)

Connect = Callable[[str], Any]


def connect_read_only(url: str) -> Any:
    import psycopg  # imported here so the tests need no driver

    return psycopg.connect(
        url,
        autocommit=True,
        connect_timeout=TIMEOUT_S,
        options=(
            "-c default_transaction_read_only=on "
            f"-c statement_timeout={TIMEOUT_S * 1000}"
        ),
    )


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    connect: Connect = connect_read_only,
    host: str | None = None,
    out: TextIO = sys.stdout,
) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    environ = os.environ if env is None else env
    if len(args) != 1 or args[0] not in KINDS:
        print(messages.WORKER_HEALTH_USAGE.format(kinds=", ".join(KINDS)), file=out)
        return 1
    kind = args[0]
    url = environ.get("GRADING_DATABASE_URL", "").strip()
    if not url:
        print(messages.WORKER_HEALTH_NO_DATABASE, file=out)
        return 1
    name = host or socket.gethostname()
    try:
        with connect(url) as conn:
            row = conn.execute(RECENT, (kind, name, math.ceil(RECENT_S))).fetchone()
    except Exception as error:  # noqa: BLE001 - its text can hold the address; only the class is shown
        error_type = type(error).__name__
        print(
            messages.WORKER_HEALTH_DATABASE_DOWN.format(error_type=error_type), file=out
        )
        return 1
    if row is None:
        print(
            messages.WORKER_HEALTH_STALE.format(kind=kind, seconds=RECENT_S), file=out
        )
        return 1
    print(messages.WORKER_HEALTH_OK.format(kind=kind, seconds=RECENT_S), file=out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
