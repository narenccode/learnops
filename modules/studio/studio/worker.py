"""Studio build worker (PRD FR-S-06, OPS-10).

It starts, answers GET /health, and takes two kinds of job from PostgreSQL: validations of stored versions
(`studio.validations`) and builds (`studio.builds`), one of each in turn; when the queue is empty it waits `STUDIO_WORKER_POLL_SECONDS`. It stops cleanly on SIGTERM
or SIGINT. Without a database and package storage it takes no jobs and says so. It accepts no request
other than /health, so it can run on another host than the web service (design section 3).

Run: `python -m studio.worker`.

OPS-03 says every service answers GET /health, so the worker has one. It is for the container's own
health check: Compose does not publish its port, so nothing outside the container can reach it.
"""

import logging
import os
import signal
import socket
import sys
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from studio import builds, import_queue, messages, validations
from studio.practice import queue as practice_queue
from studio.config import Settings, load_or_exit
from studio.db import writable_connection
from studio.health import health_payload
from studio.logs import configure_logging

SERVICE_NAME = "studio-worker"

log = logging.getLogger("studio.worker")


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


def make_work(settings: Settings) -> Callable[[], bool] | None:
    """One poll of the queue as a function: True when it handled a job, False when there was none.

    None when the database or the package storage is not set (`run_worker` says so once it has started).
    Nothing connects until the first poll, and a
    poll opens its own short connection, so a database that was away does not leave a dead one behind."""
    if not (settings.database_url and settings.storage):
        return None
    from media_storage.config import create_store

    store = create_store(settings.storage)
    url = settings.database_url
    worker_id = f"{socket.gethostname()}-{os.getpid()}"

    def work() -> bool:
        with writable_connection(
            url, timeout_seconds=settings.database_timeout_seconds
        ) as connection:
            # One of each, so that neither queue can hold back the other.
            checked = validations.process_one(
                connection, store, settings, worker_id=worker_id
            )
            built = builds.process_one(connection, store, settings, worker_id=worker_id)
            # Last: an import can take minutes, and reads the most.
            imported = import_queue.process_one(
                connection, store, settings, worker_id=worker_id
            )
            # After the imports: a draft waits on a model, and nothing else waits on it. With practice off
            # (the default) this does nothing and takes nothing.
            drafted = practice_queue.process_one(
                connection, store, settings, worker_id=worker_id
            )
            return checked or built or imported or drafted

    return work


def _poll(work: Callable[[], bool]) -> bool:
    """One poll. A failure is logged by its class only (its text can hold the database address or a
    password) and counts as "nothing to do", so a database that is down is tried again after the wait."""
    try:
        return work()
    except Exception as error:  # noqa: BLE001 - one bad poll must not end the worker
        log.error(
            "build_poll_failed",
            extra={"action": "build poll", "error_type": type(error).__name__},
        )
        return False


def run_worker(
    settings: Settings,
    stop: threading.Event,
    health_host: str = "0.0.0.0",  # noqa: S104 - inside the container only; the port is not published
    health_port: int | None = None,
    work: Callable[[], bool] | None = None,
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
    if work is None:
        # After the health port is open, so a port that is taken still ends with one line.
        log.warning(messages.WORKER_NO_WORK, extra={"action": "worker start"})
    try:
        while not stop.is_set():
            if work is not None and _poll(work):
                continue  # a job was handled: look for the next one at once
            if stop.wait(settings.worker_poll_seconds):
                break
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
    run_worker(settings, stop, work=make_work(settings))


if __name__ == "__main__":
    main()
