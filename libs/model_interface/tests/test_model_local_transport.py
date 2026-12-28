"""The real transport to the lab model service (decision 0032), tested against a fake HTTP server.

The server is a few lines of http.server on 127.0.0.1 in a thread: CI never needs a real model, and
every text here is made up (CLAUDE.md rule 4).
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

import pytest

from model_interface.config import ConfigError, model_timeout_from_env
from model_interface.errors import ProviderUnavailable
from model_interface.providers import create_provider
from model_interface.providers.base import ProviderRequest
from model_interface.providers.local import LocalProvider
from model_interface.model_transport import LlamaServerTransport

SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}
GOOD = {
    "choices": [
        {"index": 0, "message": {"role": "assistant", "content": '{"title": "Intro"}'}}
    ],
    "usage": {"prompt_tokens": 45, "completion_tokens": 7, "total_tokens": 52},
}
PROMPT = "You write one chapter title. Reply only with JSON."
SECRET_WORDS = "zebrafruit committee"


class Fake:
    def __init__(self) -> None:
        self.status = 200
        self.body: bytes = json.dumps(GOOD).encode()
        self.delay_s = 0.0  # before the headers
        self.dribble_s = 0.0  # headers first, then this wait, then the body
        self.seen: list[dict[str, Any]] = []


def make_handler(fake: Fake) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802 (name fixed by http.server)
            data = self.rfile.read(int(self.headers["Content-Length"]))
            fake.seen.append(
                {
                    "path": self.path,
                    "type": self.headers["Content-Type"],
                    "auth": self.headers.get("Authorization"),
                    "json": json.loads(data),
                }
            )
            time.sleep(fake.delay_s)
            self.send_response(fake.status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(fake.body)))
            self.end_headers()
            self.wfile.flush()
            time.sleep(fake.dribble_s)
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
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield state, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def request() -> ProviderRequest:
    return ProviderRequest(
        task="video_chapters",
        prompt=PROMPT,
        prompt_version="video_chapters/v1",
        inputs={"transcript": SECRET_WORDS, "language": "en"},
        output_schema=SCHEMA,
    )


def provider(url: str, timeout_s: float = 30.0) -> LocalProvider:
    return LocalProvider(
        url=url,
        model="qwen-test",
        transport=LlamaServerTransport(),
        timeout_s=timeout_s,
    )


def test_one_post_to_the_chat_endpoint_with_the_decided_fields(
    fake: tuple[Fake, str],
) -> None:
    state, url = fake
    answer = provider(url + "/").complete(
        request()
    )  # a trailing slash in the setting is fine
    assert answer.text == '{"title": "Intro"}'
    assert (answer.input_tokens, answer.output_tokens, answer.cost_estimate) == (
        45,
        7,
        0.0,
    )
    assert len(state.seen) == 1  # one POST: the transport never retries
    seen = state.seen[0]
    assert seen["path"] == "/v1/chat/completions" and seen["type"] == "application/json"
    assert (
        seen["auth"] is None
    )  # no key: the network boundary is the protection (decision 0032)
    body = seen["json"]
    assert body["model"] == "qwen-test" and body["stream"] is False
    assert body["temperature"] == 0 and isinstance(body["seed"], int)
    assert isinstance(body["max_tokens"], int) and body["max_tokens"] > 0
    assert body["messages"][0] == {"role": "system", "content": PROMPT}
    assert body["messages"][1]["role"] == "user"
    assert json.loads(body["messages"][1]["content"]) == {
        "transcript": SECRET_WORDS,
        "language": "en",
    }
    assert body["response_format"]["type"] == "json_schema"
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert body["response_format"]["json_schema"]["strict"] is True


def test_a_reply_without_usage_has_none_for_the_counts_never_zero(
    fake: tuple[Fake, str],
) -> None:
    state, url = fake
    state.body = json.dumps({"choices": GOOD["choices"]}).encode()
    answer = provider(url).complete(request())
    assert answer.input_tokens is None and answer.output_tokens is None


def test_the_timeout_is_the_total_time_of_the_call(fake: tuple[Fake, str]) -> None:
    state, url = fake
    state.delay_s = 2.0
    started = time.monotonic()
    with pytest.raises(ProviderUnavailable, match="TimeoutError"):
        provider(url, timeout_s=0.4).complete(request())
    assert time.monotonic() - started < 1.5


def test_a_slow_body_after_quick_headers_still_runs_into_the_total_time(
    fake: tuple[Fake, str],
) -> None:
    state, url = fake
    state.dribble_s = 2.0
    started = time.monotonic()
    with pytest.raises(ProviderUnavailable, match="TimeoutError"):
        provider(url, timeout_s=0.4).complete(request())
    assert time.monotonic() - started < 1.5


def test_a_service_that_is_not_running_is_unavailable() -> None:
    with pytest.raises(ProviderUnavailable, match="did not answer"):
        provider("http://127.0.0.1:9").complete(request())


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        b"{}",
        b'{"choices": []}',
        b'{"choices": [{"message": {"content": 5}}]}',
    ],
)
def test_an_answer_of_the_wrong_shape_is_unavailable(
    fake: tuple[Fake, str], body: bytes
) -> None:
    state, url = fake
    state.body = body
    with pytest.raises(ProviderUnavailable):
        provider(url).complete(request())


def test_an_http_error_is_unavailable_and_the_error_holds_no_text_or_address(
    fake: tuple[Fake, str],
) -> None:
    state, url = fake
    state.status = 400
    state.body = json.dumps(
        {"error": {"message": f"too long: {SECRET_WORDS}"}}
    ).encode()
    with pytest.raises(ProviderUnavailable) as caught:
        provider(url).complete(request())
    shown = str(caught.value) + repr(caught.value)
    assert (
        SECRET_WORDS not in shown and PROMPT not in shown and "127.0.0.1" not in shown
    )


def test_an_answer_over_the_size_limit_is_not_read(
    fake: tuple[Fake, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    import model_interface.model_transport as module

    state, url = fake
    monkeypatch.setattr(module, "MAX_ANSWER_BYTES", 50)
    state.body = json.dumps(GOOD).encode()
    with pytest.raises(ProviderUnavailable):
        provider(url).complete(request())


def test_the_url_must_be_a_plain_http_address() -> None:
    for bad in ("ftp://x", "http://u:p@host:1", "http://host:1/?q=1", "nothing"):
        with pytest.raises(ConfigError):
            LlamaServerTransport().complete(
                url=bad,
                model="m",
                prompt="p",
                inputs={},
                output_schema=SCHEMA,
                timeout_s=5,
            )


# --- the one total-time setting, MODEL_TIMEOUT_S --------------------------------------------


def test_the_setting_defaults_to_the_interface_default_and_reads_a_number() -> None:
    assert model_timeout_from_env({}) == 120.0
    assert model_timeout_from_env({"MODEL_TIMEOUT_S": " 1800 "}) == 1800.0
    assert model_timeout_from_env({"MODEL_TIMEOUT_S": "2.5"}) == 2.5


@pytest.mark.parametrize("bad", ["0", "-5", "abc", "nan", "inf", "1e999"])
def test_a_bad_setting_is_refused_with_its_name(bad: str) -> None:
    with pytest.raises(ConfigError, match="MODEL_TIMEOUT_S"):
        model_timeout_from_env({"MODEL_TIMEOUT_S": bad})


def test_create_provider_builds_the_real_local_provider_with_the_setting(
    fake: tuple[Fake, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    state, url = fake
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    monkeypatch.setenv("MODEL_LOCAL_URL", url)
    monkeypatch.setenv("MODEL_NAME", "qwen-test")
    monkeypatch.setenv("MODEL_TIMEOUT_S", "0.4")
    chosen = create_provider()  # no transport passed: the real one is used
    assert chosen.complete(request()).text == '{"title": "Intro"}'
    state.delay_s = 2.0
    with pytest.raises(ProviderUnavailable, match="TimeoutError"):
        chosen.complete(request())  # the setting reached the transport


def test_a_bad_timeout_setting_stops_the_start_not_the_first_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    monkeypatch.setenv("MODEL_LOCAL_URL", "http://model.invalid:8080")
    monkeypatch.setenv("MODEL_NAME", "qwen-test")
    monkeypatch.setenv("MODEL_TIMEOUT_S", "soon")
    with pytest.raises(ConfigError, match="MODEL_TIMEOUT_S"):
        create_provider()
