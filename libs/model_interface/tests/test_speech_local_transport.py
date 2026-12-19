"""The real transport to the lab speech service (decision 0031), tested against a fake HTTP server.

The server is a few lines of http.server on 127.0.0.1 in a thread: CI never needs a real speech
service, and no audio here is a recording (a few synthetic bytes, CLAUDE.md rule 4).
"""

from __future__ import annotations

import json
import socket
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from model_interface.call_log import InMemoryCallLogger
from model_interface.config import ConfigError
from model_interface.errors import InvalidOutput, ProviderUnavailable
from model_interface.speech import transcribe
from model_interface.speech_providers import (
    LocalSpeechProvider,
    create_speech_provider,
)
from model_interface.speech_transport import (
    SpeechTransportSettings,
    WhisperServerTransport,
    settings_from_env,
)

GOOD_ANSWER = {
    "task": "transcribe",
    "language": "en",
    "duration": 4.5,
    "text": " Hello world.",
    "segments": [
        {
            "id": 0,
            "text": " Hello world.",
            "start": 0.0,
            "end": 2.0,
            "tokens": [1, 2],
            "words": [
                {"word": " Hello", "start": 0.1, "end": 0.9, "probability": 0.9},
                {"word": " world.", "start": 1.0, "end": 1.9, "probability": 0.8},
            ],
        }
    ],
}
SERVER_SECRET_TEXT = "TEXT-THE-SERVER-SENT-BACK"


class Fake:
    """What the fake server does and what it saw."""

    def __init__(self) -> None:
        self.status = 200
        self.body: bytes = json.dumps(GOOD_ANSWER).encode()
        self.delay_s = 0.0
        self.seen: list[dict[str, Any]] = []


def make_handler(fake: Fake) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 (name fixed by http.server)
            length = int(self.headers["Content-Length"])
            data = self.rfile.read(length)
            fake.seen.append(
                {
                    "path": self.path,
                    "type": self.headers["Content-Type"],
                    "length": length,
                    "data": data,
                }
            )
            time.sleep(fake.delay_s)
            self.send_response(fake.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(fake.body)))
            self.end_headers()
            try:
                self.wfile.write(fake.body)
            except OSError:
                pass  # the client gave up (timeout test)

        def log_message(self, *args: object) -> None:
            return

    return Handler


@pytest.fixture
def fake() -> Iterator[tuple[Fake, str]]:
    state = Fake()
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield state, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


@pytest.fixture
def test_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Passing a provider and a logger to transcribe() is allowed in a test run only."""
    monkeypatch.setenv("LEARNOPS_ENV", "test")


@pytest.fixture
def audio(tmp_path: Path) -> Path:
    path = tmp_path / "Lecture 01 - private title.wav"
    path.write_bytes(b"RIFF\x00\x00\x00\x00WAVE" + bytes(range(256)) * 12000)
    return path


def transport(url: str, **kwargs: float) -> WhisperServerTransport:
    return WhisperServerTransport(
        SpeechTransportSettings(url=url, model="small.en", **kwargs)
    )


def test_a_good_answer_becomes_a_valid_transcript(
    fake: tuple[Fake, str], audio: Path, test_run: None
) -> None:
    _, url = fake
    logger = InMemoryCallLogger()
    result = transcribe(
        audio,
        "en",
        provider=LocalSpeechProvider(transport(url)),
        logger=logger,
    )
    assert result.segments == [
        {
            "start": 0.0,
            "end": 2.0,
            "text": "Hello world.",
            "words": [
                {"start": 0.1, "end": 0.9, "word": "Hello"},
                {"start": 1.0, "end": 1.9, "word": "world."},
            ],
        }
    ]
    assert result.meta["provider"] == "local"
    assert result.meta["model"] == "small.en"
    assert result.meta["duration_s"] == 4.5
    assert result.meta["cost_estimate"] == 0.0
    assert len(logger.records) == 1 and logger.records[0].outcome == "ok"


def test_the_request_is_the_inference_upload_with_a_neutral_file_name(
    fake: tuple[Fake, str], audio: Path
) -> None:
    state, url = fake
    transport(url + "/").transcribe(audio, "en")
    seen = state.seen[0]
    assert seen["path"] == "/inference"
    assert seen["type"].startswith("multipart/form-data; boundary=")
    data: bytes = seen["data"]
    assert b'name="response_format"\r\n\r\nverbose_json' in data
    assert b'name="language"\r\n\r\nen' in data
    assert b'name="token_timestamps"\r\n\r\ntrue' in data
    assert b'filename="audio.wav"' in data
    # Neither the file's own name nor its folder is sent.
    assert b"private title" not in data and audio.parent.name.encode() not in data
    body = audio.read_bytes()
    assert body in data  # every byte of the file arrived, unchanged
    assert seen["length"] == len(data)


def test_an_empty_transcript_is_allowed(fake: tuple[Fake, str], audio: Path) -> None:
    state, url = fake
    state.body = json.dumps({"duration": 3.0, "segments": []}).encode()
    reply = transport(url).transcribe(audio, "en")
    assert reply.segments == [] and reply.duration_s == 3.0


def test_the_duration_falls_back_to_the_last_segment_end(
    fake: tuple[Fake, str], audio: Path
) -> None:
    state, url = fake
    answer = dict(GOOD_ANSWER)
    del answer["duration"]
    state.body = json.dumps(answer).encode()
    assert transport(url).transcribe(audio, "en").duration_s == 2.0


def test_the_total_deadline_is_enforced_even_though_the_socket_is_alive(
    fake: tuple[Fake, str], audio: Path
) -> None:
    state, url = fake
    state.delay_s = 3.0
    started = time.monotonic()
    with pytest.raises(ProviderUnavailable) as raised:
        transport(url, timeout_s=0.4).transcribe(audio, "en")
    assert time.monotonic() - started < 2.5
    assert "SPEECH_TIMEOUT_S" in str(raised.value)


def test_a_service_that_is_not_running_is_unavailable(audio: Path) -> None:
    with pytest.raises(ProviderUnavailable) as raised:
        transport("http://127.0.0.1:9").transcribe(audio, "en")
    assert "127.0.0.1" not in str(raised.value)


@pytest.mark.parametrize("status", [400, 500, 503])
def test_an_http_error_is_unavailable_and_shows_nothing_the_server_said(
    fake: tuple[Fake, str], audio: Path, status: int
) -> None:
    state, url = fake
    state.status = status
    state.body = json.dumps({"error": SERVER_SECRET_TEXT}).encode()
    with pytest.raises(ProviderUnavailable) as raised:
        transport(url).transcribe(audio, "en")
    message = str(raised.value)
    assert str(status) in message and SERVER_SECRET_TEXT not in message


@pytest.mark.parametrize(
    "body",
    [
        b"not json " + SERVER_SECRET_TEXT.encode(),
        b'{"text": "no segments"}',
        b'{"segments": [{"start": 0, "end": 1}]}',
        b'{"segments": [{"start": 0, "end": 1, "text": "x", "words": [{"word": "x"}]}]}',
        b'{"segments": [{"start": "a", "end": 1, "text": "x"}]}',
        b"[]",
    ],
)
def test_an_answer_that_is_not_the_expected_shape_is_invalid_output(
    fake: tuple[Fake, str], audio: Path, body: bytes
) -> None:
    state, url = fake
    state.body = body
    with pytest.raises(InvalidOutput) as raised:
        transport(url).transcribe(audio, "en")
    assert SERVER_SECRET_TEXT not in str(raised.value)


def test_a_failure_is_logged_without_text_and_raised_with_no_retry(
    fake: tuple[Fake, str], audio: Path, test_run: None
) -> None:
    state, url = fake
    state.status = 500
    logger = InMemoryCallLogger()
    with pytest.raises(ProviderUnavailable):
        transcribe(
            audio, "en", provider=LocalSpeechProvider(transport(url)), logger=logger
        )
    assert len(state.seen) == 1  # no retry, no fallback
    assert [r.outcome for r in logger.records] == ["provider_error"]
    assert "private title" not in repr(logger.records)


@pytest.mark.parametrize(
    "url",
    [
        "ftp://host/",
        "host-only",
        "http://",
        "http://user:pw@host:8080/",
        "http://host/?a=b",
        "",
    ],
)
def test_a_bad_address_is_a_config_error(url: str) -> None:
    with pytest.raises(ConfigError) as raised:
        transport(url)
    assert "pw" not in str(raised.value)


@pytest.mark.parametrize("seconds", [0.0, -1.0, float("nan"), float("inf")])
def test_a_bad_time_limit_is_a_config_error(seconds: float) -> None:
    with pytest.raises(ConfigError):
        transport("http://127.0.0.1:1", timeout_s=seconds)


def test_the_settings_come_from_the_environment_with_defaults() -> None:
    settings = settings_from_env(
        {"SPEECH_LOCAL_URL": "http://video-speech:8080", "SPEECH_MODEL": "small.en"}
    )
    assert settings.url == "http://video-speech:8080"
    assert settings.timeout_s == 1800.0 and settings.connect_timeout_s == 10.0
    custom = settings_from_env(
        {
            "SPEECH_LOCAL_URL": "http://a",
            "SPEECH_MODEL": "m",
            "SPEECH_TIMEOUT_S": "60",
            "SPEECH_CONNECT_TIMEOUT_S": "2.5",
        }
    )
    assert custom.timeout_s == 60.0 and custom.connect_timeout_s == 2.5


@pytest.mark.parametrize(
    "env",
    [
        {"SPEECH_MODEL": "m"},
        {"SPEECH_LOCAL_URL": "http://a"},
        {"SPEECH_LOCAL_URL": "http://a", "SPEECH_MODEL": "m", "SPEECH_TIMEOUT_S": "x"},
        {"SPEECH_LOCAL_URL": "http://a", "SPEECH_MODEL": "m", "SPEECH_TIMEOUT_S": "0"},
    ],
)
def test_a_missing_or_bad_setting_is_a_config_error_and_names_the_variable(
    env: dict[str, str],
) -> None:
    with pytest.raises(ConfigError) as raised:
        settings_from_env(env)
    assert "SPEECH_" in str(raised.value)


def test_speech_provider_local_builds_the_real_transport_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, fake: tuple[Fake, str], audio: Path
) -> None:
    _, url = fake
    monkeypatch.setenv("SPEECH_PROVIDER", "local")
    monkeypatch.setenv("SPEECH_LOCAL_URL", url)
    monkeypatch.setenv("SPEECH_MODEL", "small.en")
    provider = create_speech_provider()
    assert isinstance(provider, LocalSpeechProvider)
    reply = provider.transcribe(audio, "en")
    assert reply.model == "small.en"


def test_speech_provider_local_without_its_settings_refuses_before_sending(
    monkeypatch: pytest.MonkeyPatch, audio: Path
) -> None:
    monkeypatch.setenv("SPEECH_PROVIDER", "local")
    with pytest.raises(ConfigError):
        transcribe(audio)


def _slow_connect(monkeypatch: pytest.MonkeyPatch, calls: list[float | None]) -> None:
    def create_connection(
        address: object, timeout: float | None = None, *args: object, **kwargs: object
    ) -> socket.socket:
        calls.append(timeout)
        raise TimeoutError  # a connection that never completes within its timeout

    monkeypatch.setattr(socket, "create_connection", create_connection)


def test_opening_the_connection_counts_against_the_total_time(
    monkeypatch: pytest.MonkeyPatch, audio: Path
) -> None:
    # The connect timeout (30 s) is longer than the total (0.5 s): the connection may wait only what is left.
    calls: list[float | None] = []
    _slow_connect(monkeypatch, calls)
    with pytest.raises(ProviderUnavailable) as raised:
        transport(
            "http://127.0.0.1:9", timeout_s=0.5, connect_timeout_s=30.0
        ).transcribe(audio, "en")
    assert len(calls) == 1 and calls[0] is not None and calls[0] <= 0.5
    assert "SPEECH_TIMEOUT_S" in str(raised.value)


def test_a_slow_connection_within_the_total_is_the_unreachable_error(
    monkeypatch: pytest.MonkeyPatch, audio: Path
) -> None:
    calls: list[float | None] = []
    _slow_connect(monkeypatch, calls)
    with pytest.raises(ProviderUnavailable) as raised:
        transport(
            "http://127.0.0.1:9", timeout_s=60.0, connect_timeout_s=2.0
        ).transcribe(audio, "en")
    assert calls == [2.0]
    assert "SPEECH_TIMEOUT_S" not in str(raised.value)


def test_a_total_time_already_used_up_means_no_connection_is_tried(
    monkeypatch: pytest.MonkeyPatch, audio: Path
) -> None:
    calls: list[float | None] = []
    _slow_connect(monkeypatch, calls)
    clock = iter(
        [0.0] + [100.0] * 50
    )  # the deadline is set at 0 s; every later look is at 100 s
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    with pytest.raises(ProviderUnavailable) as raised:
        transport("http://127.0.0.1:9", timeout_s=5.0).transcribe(audio, "en")
    assert calls == []
    assert "SPEECH_TIMEOUT_S" in str(raised.value)
