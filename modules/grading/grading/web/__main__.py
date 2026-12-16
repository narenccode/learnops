"""`python -m grading.web`: serve on GRADING_WEB_PORT (default 8030). A bad setting ends the
start with one log line and exit code 2."""

from __future__ import annotations

import logging
import os

import uvicorn

from .app import create_app
from .config import ConfigError, WebSettings
from .logs import configure_logging


def main() -> int:
    try:
        settings = WebSettings.from_env(os.environ)
    except ConfigError as error:
        configure_logging("INFO")
        logging.getLogger("grading.web").error(str(error), extra={"action": "start"})
        return 2
    configure_logging(settings.log_level)
    # Inside a container the port is published on 127.0.0.1 only (as Studio and Video do).
    uvicorn.run(
        create_app(settings), host="0.0.0.0", port=settings.port, log_config=None
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
