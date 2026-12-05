"""The services as real processes: bad settings, unknown arguments and uvicorn's own log lines.

From Shraddha's peer review of the Studio skeleton (#296), whose code this skeleton follows (OPS-02, OPS-04, OPS-05).
"""

import io
import json
import logging
import os
import socket
import subprocess
import sys
from pathlib import Path

import pytest

from video.logs import configure_logging

REPO = Path(__file__).resolve().parents[3]
MODULE = REPO / "modules" / "video"


def run(arguments: list[str], **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=MODULE,
        env={**os.environ, "VIDEO_WORKER_HEALTH_PORT": "8767", **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


def test_uvicorn_lines_are_written_as_json_and_its_access_log_is_off() -> None:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    try:
        logging.getLogger("uvicorn.error").info("Started server process [%d]", 42)
        logging.getLogger("uvicorn.error").warning("Invalid HTTP request received.")
        logging.getLogger("uvicorn.access").info("GET /x?token=secret-in-path")
        lines = [json.loads(line) for line in buffer.getvalue().splitlines()]
        assert [line["event"] for line in lines] == [
            "Started server process [42]",
            "Invalid HTTP request received.",
        ]
    finally:
        for name in ("video", "uvicorn", "uvicorn.error", "uvicorn.access"):
            logging.getLogger(name).handlers.clear()


@pytest.mark.parametrize("argument", ["--dry-run", "--check", "--token=do-not-print"])
def test_the_worker_refuses_an_argument_instead_of_starting(argument: str) -> None:
    result = run(["-m", "video.worker", argument])
    assert result.returncode == 2
    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert [line["level"] for line in lines] == ["ERROR"]
    assert "takes no arguments" in lines[0]["event"]
    # An argument can hold a secret, so its text is never repeated (OPS-04).
    assert argument not in result.stdout + result.stderr
    assert result.stderr == ""


def test_a_busy_health_port_ends_with_the_message_and_exit_code_2() -> None:
    with socket.socket() as taken:
        # Windows would otherwise let a second socket share the port.
        exclusive = getattr(socket, "SO_EXCLUSIVEADDRUSE", None)
        if exclusive is not None:
            taken.setsockopt(socket.SOL_SOCKET, exclusive, 1)
        taken.bind(("0.0.0.0", 0))  # noqa: S104 - the address the worker itself binds
        taken.listen()
        port = taken.getsockname()[1]
        result = run(["-m", "video.worker"], VIDEO_WORKER_HEALTH_PORT=str(port))
    assert result.returncode == 2
    lines = [json.loads(line) for line in result.stdout.splitlines()]
    assert [line["level"] for line in lines] == ["ERROR"]
    assert "VIDEO_WORKER_HEALTH_PORT" in lines[0]["event"]
    assert lines[0]["error_type"] == "OSError"
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize(
    "arguments",
    [
        ["-m", "video.worker"],
        ["-m", "uvicorn", "video.web:create_app", "--factory", "--port", "8768"],
    ],
    ids=["worker", "web"],
)
def test_a_bad_setting_ends_with_the_message_and_exit_code_2(
    arguments: list[str],
) -> None:
    result = run(arguments, VIDEO_LOG_LEVEL="LOUD")
    output = result.stdout + result.stderr
    assert result.returncode == 2
    assert "VIDEO_LOG_LEVEL is 'LOUD'" in output
    assert "Traceback" not in output


def test_compose_passes_the_worker_health_port_through() -> None:
    compose = (REPO / "compose.yaml").read_text(encoding="utf-8")
    assert "VIDEO_WORKER_HEALTH_PORT: ${VIDEO_WORKER_HEALTH_PORT:-8001}" in compose
    assert (
        "127.0.0.1:8001/health" not in compose
    )  # the health check reads the same variable
