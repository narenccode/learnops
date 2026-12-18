"""OPS-03 for the worker, and the skeleton's promise that it takes no jobs yet. Not OPS-10 evidence."""

import json
import threading
import urllib.error
import urllib.request

from video import __version__
from video.config import Settings
from video.worker import run_worker, start_health_server


def fetch(port: int, path: str) -> tuple[int, dict[str, object] | None]:
    try:
        with urllib.request.urlopen(
            f"http://127.0.0.1:{port}{path}", timeout=5
        ) as response:
            return response.status, json.loads(response.read())
    except urllib.error.HTTPError as error:
        return error.code, None


def test_the_worker_health_route_reports_status_service_and_version() -> None:
    server = start_health_server("127.0.0.1", 0)
    try:
        status, body = fetch(server.server_address[1], "/health")
        assert status == 200
        assert body == {
            "status": "ok",
            "service": "video-worker",
            "version": __version__,
        }
    finally:
        server.shutdown()
        server.server_close()


def test_the_worker_health_server_answers_only_health() -> None:
    server = start_health_server("127.0.0.1", 0)
    try:
        port = server.server_address[1]
        assert fetch(port, "/")[0] == 404
        assert fetch(port, "/health/extra")[0] == 404
        assert (
            fetch(port, "/health?token=x")[0] == 200
        )  # the query is ignored, never logged
    finally:
        server.shutdown()
        server.server_close()


def test_the_worker_stops_cleanly_when_asked() -> None:
    settings = Settings.from_env({"VIDEO_WORKER_POLL_SECONDS": "0.05"})
    stop = threading.Event()
    thread = threading.Thread(
        target=run_worker,
        args=(settings, stop),
        kwargs={"health_host": "127.0.0.1", "health_port": 0},
    )
    thread.start()
    stop.set()
    thread.join(timeout=5)
    assert not thread.is_alive()
