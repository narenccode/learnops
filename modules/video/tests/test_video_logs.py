"""OPS-04: structured JSON logs; no secrets, no file contents, no raw exception text."""

import io
import json
import logging
from collections.abc import Iterator

import pytest

from video.logs import configure_logging


@pytest.fixture
def stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("video").handlers.clear()


def lines(stream: io.StringIO) -> list[dict[str, object]]:
    return [json.loads(line) for line in stream.getvalue().splitlines() if line]


def test_each_line_is_one_json_object_with_the_required_fields(
    stream: io.StringIO,
) -> None:
    logging.getLogger("video.test").info(
        "something_happened", extra={"request_id": "req-12345678", "action": "demo"}
    )
    (line,) = lines(stream)
    assert line["event"] == "something_happened"
    assert line["level"] == "INFO"
    assert line["request_id"] == "req-12345678"
    assert line["action"] == "demo"
    # user (LTI sub) and course (LTI context id) exist but stay empty until LTI is wired (PRD OPS-04)
    assert line["user"] is None
    assert line["course"] is None
    assert "ts" in line


def test_fields_that_are_not_on_the_allow_list_are_dropped(stream: io.StringIO) -> None:
    logging.getLogger("video.test").info(
        "x", extra={"password": "hunter2-secret", "path": "/media/a.mp4", "action": "a"}
    )
    assert "hunter2-secret" not in stream.getvalue()
    assert "/media/a.mp4" not in stream.getvalue()


def test_an_exception_logs_its_class_only_never_its_text(stream: io.StringIO) -> None:
    try:
        raise ValueError("file contents: very-secret-text")
    except ValueError:
        logging.getLogger("video.test").exception("failed")
    (line,) = lines(stream)
    assert line["error_type"] == "ValueError"
    assert "very-secret-text" not in stream.getvalue()
    assert "Traceback" not in stream.getvalue()


def test_the_level_filters_lines() -> None:
    buffer = io.StringIO()
    configure_logging("WARNING", stream=buffer)
    try:
        logging.getLogger("video.test").info("quiet")
        logging.getLogger("video.test").warning("loud")
        assert [line["event"] for line in lines(buffer)] == ["loud"]
    finally:
        logging.getLogger("video").handlers.clear()


def test_configuring_twice_does_not_duplicate_lines() -> None:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    configure_logging("INFO", stream=buffer)
    try:
        logging.getLogger("video.test").info("once")
        assert len(lines(buffer)) == 1
    finally:
        logging.getLogger("video").handlers.clear()
