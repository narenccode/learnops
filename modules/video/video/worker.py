"""Video worker (skeleton).

It starts, answers GET /health, and on each wake-up runs the jobs that are due (`video.jobs`), until
SIGTERM or SIGINT. Without VIDEO_DATABASE_URL it has no queue and only waits. Heavy work never runs
in the web service (PRD OPS-10); it runs here.

Run: `python -m video.worker`.

OPS-03 says every service answers GET /health, so the worker has one. It is for the container's own
health check: Compose does not publish its port, so nothing outside the container can reach it.
"""

import logging
import os
import signal
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from video import messages
from video.config import Settings, load_or_exit
from video.health import health_payload
from video.jobs.poll import make_poll
from video.logs import configure_logging

SERVICE_NAME = "video-worker"

log = logging.getLogger("video.worker")


class _HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 - name fixed by the standard library
        # The query string is ignored and never logged.
        if urlsplit(self.path).path != "/health":
            self.send_error(404)
            return
        body = health_payload(SERVICE_NAME).model_dump_json().encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        """Silence the default access line: it would print the raw path (OPS-04)."""


def start_health_server(host: str, port: int) -> ThreadingHTTPServer:
    server = ThreadingHTTPServer((host, port), _HealthHandler)
    threading.Thread(
        target=server.serve_forever, name="worker-health", daemon=True
    ).start()
    return server


def run_worker(
    settings: Settings,
    stop: threading.Event,
    health_host: str = "0.0.0.0",  # noqa: S104 - inside the container only; the port is not published
    health_port: int | None = None,
    poll: Callable[[], None] | None = None,
) -> None:
    port = settings.worker_health_port if health_port is None else health_port
    try:
        server = start_health_server(health_host, port)
    except OSError:
        # The class name only: the error text comes from the operating system.
        log.error(
            messages.WORKER_HEALTH_PORT_UNAVAILABLE.format(port=port),
            extra={"action": "worker start", "error_type": "OSError"},
        )
        raise SystemExit(2) from None
    log.info("worker_started", extra={"action": "worker start"})
    try:
        while not stop.wait(settings.worker_poll_seconds):
            if poll is None:
                continue
            try:
                poll()
            except Exception as error:
                # The class name only: a database error's text can hold the address.
                log.error(
                    messages.WORKER_POLL_FAILED,
                    extra={"action": "job run", "error_type": type(error).__name__},
                )
    finally:
        server.shutdown()
        server.server_close()
        log.info("worker_stopped", extra={"action": "worker stop"})


def main(arguments: list[str] | None = None) -> None:
    arguments = sys.argv[1:] if arguments is None else arguments
    if arguments:
        # Never start when something else was asked for: `--dry-run` must not run the worker.
        configure_logging("INFO")
        log.error(
            messages.WORKER_NO_ARGUMENTS.format(count=len(arguments)),
            extra={"action": "worker start"},
        )
        raise SystemExit(2)
    settings = load_or_exit(os.environ)
    configure_logging(settings.log_level)
    stop = threading.Event()
    for signum in (signal.SIGTERM, signal.SIGINT):
        signal.signal(signum, lambda *_: stop.set())
    run_worker(settings, stop, poll=make_poll(os.environ, settings, stop))


if __name__ == "__main__":
    main()
