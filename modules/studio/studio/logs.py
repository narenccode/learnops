"""Structured JSON logs to stdout (PRD OPS-04).

Rules this file enforces for every log line:
- only the fields on ALLOWED_FIELDS are written, so a caller cannot leak a header, a query string or
  a file's contents by passing it as an extra field;
- an exception is logged by its class name only, never its text or traceback, because the text can
  hold file contents or secrets.
`user` (LTI `sub`) and `course` (LTI context id) are always present and empty until LTI is wired.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import IO

ALLOWED_FIELDS = (
    "request_id",
    "user",
    "course",
    "build_id",
    "import_id",
    "action",
    "status",
    "duration_ms",
    "outcome",
)
LOGGER_NAME = "studio"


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
        for field in ALLOWED_FIELDS:
            if hasattr(record, field):
                line[field] = getattr(record, field)
        if record.exc_info and record.exc_info[0] is not None:
            line["error_type"] = record.exc_info[0].__name__
        elif hasattr(record, "error_type"):
            line["error_type"] = record.error_type
        return json.dumps(line, separators=(",", ":"))


def configure_logging(level: str, stream: IO[str] | None = None) -> None:
    """Send every `studio.*` and uvicorn log line to one JSON handler. Safe to call more than once."""
    logger = logging.getLogger(LOGGER_NAME)
    logger.handlers.clear()
    handler = logging.StreamHandler(stream if stream is not None else sys.stdout)
    handler.setFormatter(JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(level)
    logger.propagate = False

    # uvicorn's startup, shutdown and warning lines go through the same formatter (OPS-04).
    # "uvicorn.error" hands its records up to "uvicorn".
    server = logging.getLogger("uvicorn")
    server.handlers[:] = [handler]
    server.setLevel(level)
    server.propagate = False
    errors = logging.getLogger("uvicorn.error")
    errors.handlers.clear()
    errors.setLevel(level)
    errors.propagate = True
    # No handler at all turns uvicorn's access log off: it prints the raw path and query string.
    access = logging.getLogger("uvicorn.access")
    access.handlers.clear()
    access.propagate = False
