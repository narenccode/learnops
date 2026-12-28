"""The real transport to the lab model service: llama.cpp's `llama-server` (decision 0032).

One request per call: `POST <MODEL_LOCAL_URL>/v1/chat/completions`, not streaming. The versioned
prompt is the system message and the task's inputs are the user message (JSON). `temperature` is 0
with a fixed `seed`, and `response_format` carries the task's output schema, which the server turns
into a grammar; the interface still validates the answer itself and retries once (B5.2). Only the
standard library (`http.client`): no new dependency.

Two time limits, kept apart on purpose:
- the connection may wait `CONNECT_TIMEOUT_S`, a fixed 10 seconds, never longer than what is left of
- `timeout_s`, the TOTAL time of the call: connect, send, the model's work and the whole answer. It is
  `MODEL_TIMEOUT_S` (config.py), enforced here with a monotonic deadline. It is NOT the server's own
  `-to` socket timeout, which says how long one read may wait, not how long a call may take.

No retry, no fallback and no key here (the network boundary is the protection, decision 0032): a
failure raises a TransportError whose class name is all that is kept. Its text never holds the address,
the prompt, the inputs or anything the server sent back (the provider only shows the class name).
Run against the real lab model with made-up text on 21 Dec 2026 (chapters 696 s, a 30,000-token prompt 39 min,
decision 0032); not checked with real transcripts. The tests use a fake HTTP server.
"""

from __future__ import annotations

import http.client
import json
import ssl
import time
from collections.abc import Mapping
from typing import Any, Final
from urllib.parse import urlsplit

from . import messages
from .config import ConfigError
from .providers.transport import TransportError, TransportReply

CHAT_PATH: Final = "/v1/chat/completions"
CONNECT_TIMEOUT_S: Final = 10.0
TEMPERATURE: Final = 0
SEED: Final = (
    42  # fixed, so the same input gives the same answer where the server allows it
)
# A chapter list or a summary of a 97-minute lecture is a few thousand tokens; a draft grade is shorter.
MAX_OUTPUT_TOKENS: Final = 4096
CHUNK_BYTES: Final = 64 * 1024
MAX_ANSWER_BYTES: Final = 16 * 1024 * 1024  # anything beyond this is not read
SCHEMA_NAME: Final = "answer"


class HttpStatusError(TransportError):
    """The server answered with a status other than 200."""


class BadAnswerError(TransportError):
    """The answer is not the chat-completions shape."""


class AnswerTooBigError(TransportError):
    """The answer is larger than MAX_ANSWER_BYTES."""


class LlamaServerTransport:
    """Implements `LocalTransport`: one chat-completions call, returned as a TransportReply."""

    def complete(
        self,
        *,
        url: str,
        model: str,
        prompt: str,
        inputs: Mapping[str, Any],
        output_schema: Mapping[str, Any],
        timeout_s: float,
    ) -> TransportReply:
        deadline = time.monotonic() + timeout_s
        parts = urlsplit(url)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
        ):
            raise ConfigError(messages.LOCAL_BAD_URL)
        body = json.dumps(
            _payload(model, prompt, inputs, output_schema), ensure_ascii=False
        ).encode("utf-8")
        connection = _connection(parts.scheme == "https", parts.hostname, parts.port)
        try:
            _connect(connection, deadline)
            connection.putrequest("POST", parts.path.rstrip("/") + CHAT_PATH)
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", str(len(body)))
            connection.putheader("Accept", "application/json")
            connection.endheaders()
            _set_timeout(connection, deadline)
            connection.send(body)
            answer = _read_answer(connection, deadline)
        finally:
            connection.close()
        return _reply_from(answer)


def _payload(
    model: str, prompt: str, inputs: Mapping[str, Any], output_schema: Mapping[str, Any]
) -> dict[str, Any]:
    return {
        "model": model,
        "messages": [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": json.dumps(dict(inputs), ensure_ascii=False, sort_keys=True),
            },
        ],
        "temperature": TEMPERATURE,
        "seed": SEED,
        "max_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": SCHEMA_NAME,
                "strict": True,
                "schema": dict(output_schema),
            },
        },
    }


def _connection(https: bool, host: str, port: int | None) -> http.client.HTTPConnection:
    if https:
        return http.client.HTTPSConnection(
            host, port, timeout=CONNECT_TIMEOUT_S, context=ssl.create_default_context()
        )
    return http.client.HTTPConnection(host, port, timeout=CONNECT_TIMEOUT_S)


def _connect(connection: http.client.HTTPConnection, deadline: float) -> None:
    """Opening the connection counts against the total time: at most the connect timeout, never more
    than what is left, and not at all when it is used up."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    connection.timeout = min(CONNECT_TIMEOUT_S, remaining)
    connection.connect()


def _set_timeout(connection: http.client.HTTPConnection, deadline: float) -> None:
    """Each socket operation may wait at most what is left of the total time."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    if connection.sock is not None:
        connection.sock.settimeout(remaining)


def _read_answer(connection: http.client.HTTPConnection, deadline: float) -> bytes:
    _set_timeout(connection, deadline)
    response = connection.getresponse()
    if response.status != 200:
        raise HttpStatusError(f"status {response.status}")  # the status number only
    chunks: list[bytes] = []
    total = 0
    while True:
        _set_timeout(connection, deadline)
        chunk = response.read(CHUNK_BYTES)
        if not chunk:
            return b"".join(chunks)
        total += len(chunk)
        if total > MAX_ANSWER_BYTES:
            raise AnswerTooBigError("answer too large")
        chunks.append(chunk)


def _count(usage: Any, name: str) -> int | None:
    """A token count, or None when the server did not report one: never 0 (decision record 0001 #1)."""
    value = usage.get(name) if isinstance(usage, dict) else None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def _reply_from(body: bytes) -> TransportReply:
    try:
        document = json.loads(body)
    except ValueError:
        raise BadAnswerError("not JSON") from None
    choices = document.get("choices") if isinstance(document, dict) else None
    first = choices[0] if isinstance(choices, list) and choices else None
    message = first.get("message") if isinstance(first, dict) else None
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str):
        raise BadAnswerError("no answer text")
    usage = document.get("usage")
    return TransportReply(
        text=content,
        input_tokens=_count(usage, "prompt_tokens"),
        output_tokens=_count(usage, "completion_tokens"),
    )


__all__ = ["LlamaServerTransport"]
