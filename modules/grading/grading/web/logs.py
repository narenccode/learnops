"""Structured JSON logs to stdout (PRD OPS-04), for every `grading.*` and uvicorn line.

Only the fields in ALLOWED_FIELDS are written, so a caller cannot leak a header, a query string or
a file's contents by passing it as an extra field. An exception is logged by its class name only.
`user` is the LTI `sub` (pseudonymous) and `course` the LTI context id; never a name or email.
"""

from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime
from typing import IO, Final

LOGGER_NAME: Final = "grading"
ALLOWED_FIELDS: Final = (
    "request_id",
    "user",
    "course",
    "action",
    "status",
    "duration_ms",
    "error_type",
)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "event": record.getMessage(),
            "user": None,
            "course": None,
        }
        for name in ALLOWED_FIELDS:
            if hasattr(record, name):
                line[name] = getattr(record, name)
        if record.exc_info and record.exc_info[0] is not None:
            line["error_type"] = record.exc_info[0].__name__
        return json.dumps(line, separators=(",", ":"))


def configure_logging(level: str, stream: IO[str] | None = None) -> None:
    """One JSON handler for grading's and uvicorn's lines. Safe to call more than once."""
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter())
    for name in (LOGGER_NAME, "uvicorn"):
        logger = logging.getLogger(name)
        logger.handlers[:] = [handler]
        logger.setLevel(level)
        logger.propagate = False
    errors = logging.getLogger("uvicorn.error")
    errors.handlers.clear()
    errors.propagate = True
    # No handler turns uvicorn's access log off: it prints the raw path and query string.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
