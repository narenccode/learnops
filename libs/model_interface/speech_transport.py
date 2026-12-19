"""The real transport to the lab speech service: whisper.cpp's HTTP server (decision 0031).

One request per call: `POST <SPEECH_LOCAL_URL>/inference`, a multipart upload with the audio file,
`response_format=verbose_json`, the language and word times switched on. Only the standard library
(`http.client`): no new dependency. The file is sent in chunks, never read whole into memory (the
97-minute audio is about 187 MB), and it goes out under a neutral name (`audio.wav`), never its own.

Two time limits, kept apart on purpose (they are different things):
- `connect_timeout_s`: how long to wait for the connection.
- `timeout_s`: the TOTAL time for the whole call, upload, inference and answer together. It is
  enforced here with a monotonic deadline. It is NOT the server's own 600-second socket timeouts,
  which say how long one read or write may wait, not how long inference may run.

There is no fallback and no retry here: a failure raises a typed error (ProviderUnavailable for a
service that cannot be reached, timed out or answered with an HTTP error; InvalidOutput for an answer
that is not the expected shape). The interface retries an invalid transcript once; nothing else is
retried. No error text holds the address, the audio path, or anything the service sent back.

Checked against a real server on 19 December 2026 (decision 0031): a 17.6 s speech clip came back as
segments with start, end, text and words, each word with start, end and word, in seconds. The parser
accepts what the B5 contract needs and ignores other fields. Not checked: a long real recording, and
the accuracy of the words. The tests still use a fake HTTP server.
"""

from __future__ import annotations

import http.client
import json
import math
import secrets
import ssl
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from urllib.parse import urlsplit

from . import messages
from .config import ConfigError
from .errors import InvalidOutput, ProviderUnavailable
from .speech_providers import SpeechReply

INFERENCE_PATH: Final = "/inference"
SENT_FILE_NAME: Final = (
    "audio.wav"  # neutral: the real file name may be a lecture title
)
CHUNK_BYTES: Final = 1024 * 1024
# The answer for 97 minutes of speech is a few MB of JSON; anything beyond this is not read.
MAX_ANSWER_BYTES: Final = 64 * 1024 * 1024
DEFAULT_TIMEOUT_S: Final = 1800.0  # the 30-minute budget of PRD G-7
DEFAULT_CONNECT_TIMEOUT_S: Final = 10.0


@dataclass(frozen=True)
class SpeechTransportSettings:
    url: str
    model: str
    timeout_s: float = DEFAULT_TIMEOUT_S
    connect_timeout_s: float = DEFAULT_CONNECT_TIMEOUT_S


def _positive(variable: str, value: float) -> float:
    if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
        raise ConfigError(
            messages.SPEECH_LOCAL_SETTING_BAD.format(
                variable=variable, reason=messages.SPEECH_LOCAL_NUMBER_REASON
            )
        )
    return float(value)


def settings_from_env(env: Mapping[str, str]) -> SpeechTransportSettings:
    """The settings from SPEECH_LOCAL_URL, SPEECH_MODEL, SPEECH_TIMEOUT_S, SPEECH_CONNECT_TIMEOUT_S."""
    url = env.get("SPEECH_LOCAL_URL", "").strip()
    model = env.get("SPEECH_MODEL", "").strip()
    if not url:
        raise ConfigError(messages.MISSING_SETTING.format(variable="SPEECH_LOCAL_URL"))
    if not model:
        raise ConfigError(messages.MISSING_SETTING.format(variable="SPEECH_MODEL"))

    def number(variable: str, default: float) -> float:
        raw = env.get(variable, "").strip()
        if not raw:
            return default
        try:
            return _positive(variable, float(raw))
        except ValueError:
            raise ConfigError(
                messages.SPEECH_LOCAL_SETTING_BAD.format(
                    variable=variable, reason=messages.SPEECH_LOCAL_NUMBER_REASON
                )
            ) from None

    return SpeechTransportSettings(
        url=url,
        model=model,
        timeout_s=number("SPEECH_TIMEOUT_S", DEFAULT_TIMEOUT_S),
        connect_timeout_s=number("SPEECH_CONNECT_TIMEOUT_S", DEFAULT_CONNECT_TIMEOUT_S),
    )


class WhisperServerTransport:
    """Sends one audio file to the whisper.cpp server and returns a SpeechReply."""

    def __init__(self, settings: SpeechTransportSettings) -> None:
        parts = urlsplit(settings.url)
        if (
            parts.scheme not in ("http", "https")
            or not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
        ):
            raise ConfigError(
                messages.SPEECH_LOCAL_SETTING_BAD.format(
                    variable="SPEECH_LOCAL_URL",
                    reason=messages.SPEECH_LOCAL_URL_REASON,
                )
            )
        if not settings.model.strip():
            raise ConfigError(messages.MISSING_SETTING.format(variable="SPEECH_MODEL"))
        self._https = parts.scheme == "https"
        self._host: str = parts.hostname
        self._port = parts.port
        self._path = parts.path.rstrip("/") + INFERENCE_PATH
        self._model = settings.model.strip()
        self._timeout_s = _positive("SPEECH_TIMEOUT_S", settings.timeout_s)
        self._connect_timeout_s = _positive(
            "SPEECH_CONNECT_TIMEOUT_S", settings.connect_timeout_s
        )

    def transcribe(self, audio_path: Path, language: str) -> SpeechReply:
        deadline = time.monotonic() + self._timeout_s
        boundary = secrets.token_hex(16)
        head, tail = _multipart_frame(boundary, language)
        size = audio_path.stat().st_size
        connection = self._connection()
        try:
            self._upload(connection, audio_path, boundary, head, tail, size, deadline)
            body = self._answer(connection, deadline)
        except TimeoutError:
            raise ProviderUnavailable(messages.SPEECH_LOCAL_TIMEOUT) from None
        except (OSError, http.client.HTTPException):
            raise ProviderUnavailable(messages.SPEECH_LOCAL_UNREACHABLE) from None
        finally:
            connection.close()
        return _reply_from(body, self._model)

    def _connection(self) -> http.client.HTTPConnection:
        if self._https:
            return http.client.HTTPSConnection(
                self._host,
                self._port,
                timeout=self._connect_timeout_s,
                context=ssl.create_default_context(),
            )
        return http.client.HTTPConnection(
            self._host, self._port, timeout=self._connect_timeout_s
        )

    def _upload(
        self,
        connection: http.client.HTTPConnection,
        audio_path: Path,
        boundary: str,
        head: bytes,
        tail: bytes,
        size: int,
        deadline: float,
    ) -> None:
        # Opening the connection counts against the total time too: it may wait the connect timeout,
        # but never longer than what is left of the total, and not at all if that is already used up.
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError
        capped_by_total = remaining < self._connect_timeout_s
        connection.timeout = min(self._connect_timeout_s, remaining)
        try:
            connection.connect()
        except TimeoutError:
            if capped_by_total:
                raise
            raise ProviderUnavailable(messages.SPEECH_LOCAL_UNREACHABLE) from None
        _set_timeout(connection, deadline)
        connection.putrequest("POST", self._path)
        connection.putheader(
            "Content-Type", f"multipart/form-data; boundary={boundary}"
        )
        connection.putheader("Content-Length", str(len(head) + size + len(tail)))
        connection.putheader("Accept", "application/json")
        connection.endheaders()
        connection.send(head)
        sent = 0
        with audio_path.open("rb") as handle:
            while chunk := handle.read(CHUNK_BYTES):
                _set_timeout(connection, deadline)
                connection.send(chunk)
                sent += len(chunk)
        if sent != size:
            # The file changed while it was being sent; the length announced above would be wrong.
            raise OSError("audio file changed while it was sent")
        connection.send(tail)

    def _answer(self, connection: http.client.HTTPConnection, deadline: float) -> bytes:
        _set_timeout(connection, deadline)
        response = connection.getresponse()
        if response.status != 200:
            raise ProviderUnavailable(
                messages.SPEECH_LOCAL_HTTP_STATUS.format(status=response.status)
            )
        chunks: list[bytes] = []
        total = 0
        while True:
            _set_timeout(connection, deadline)
            chunk = response.read(CHUNK_BYTES)
            if not chunk:
                return b"".join(chunks)
            total += len(chunk)
            if total > MAX_ANSWER_BYTES:
                raise ProviderUnavailable(
                    messages.SPEECH_LOCAL_ANSWER_TOO_BIG.format(
                        limit_mb=MAX_ANSWER_BYTES // (1024 * 1024)
                    )
                )
            chunks.append(chunk)


def _set_timeout(connection: http.client.HTTPConnection, deadline: float) -> None:
    """Each socket operation may wait at most what is left of the total time."""
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TimeoutError
    if connection.sock is not None:
        connection.sock.settimeout(remaining)


def _multipart_frame(boundary: str, language: str) -> tuple[bytes, bytes]:
    """The bytes before and after the file part. Field values are fixed words or the language code."""
    fields = {
        "response_format": "verbose_json",
        "language": language,
        "temperature": "0.0",
        "token_timestamps": "true",
    }
    pieces: list[str] = []
    for name, value in fields.items():
        pieces.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'
        )
    pieces.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="{SENT_FILE_NAME}"\r\nContent-Type: audio/wav\r\n\r\n'
    )
    return "".join(pieces).encode("utf-8"), f"\r\n--{boundary}--\r\n".encode("ascii")


def _bad(problem: str) -> InvalidOutput:
    return InvalidOutput(messages.SPEECH_LOCAL_BAD_ANSWER.format(problem=problem))


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def _reply_from(body: bytes, model: str) -> SpeechReply:
    """Turn the server's verbose_json into a SpeechReply. The B5 schema check follows in transcribe()."""
    try:
        document = json.loads(body)
    except ValueError:
        raise _bad("not JSON") from None
    if not isinstance(document, dict) or not isinstance(document.get("segments"), list):
        raise _bad("no list of segments")
    segments: list[dict[str, Any]] = []
    for raw in document["segments"]:
        if not isinstance(raw, dict):
            raise _bad("a segment is not an object")
        start, end = _number(raw.get("start")), _number(raw.get("end"))
        if start is None or end is None or not isinstance(raw.get("text"), str):
            raise _bad("a segment has no start, end or text")
        segments.append(
            {
                "start": start,
                "end": end,
                "text": raw["text"].strip(),
                "words": _words(raw.get("words", [])),
            }
        )
    duration = _number(document.get("duration"))
    if duration is None:
        duration = max((s["end"] for s in segments), default=0.0)
    # A local model has no billed cost (decision record 0001 #2).
    return SpeechReply(
        segments=segments, model=model, duration_s=duration, cost_estimate=0.0
    )


def _words(raw_words: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_words, list):
        raise _bad("words is not a list")
    words: list[dict[str, Any]] = []
    for raw in raw_words:
        if not isinstance(raw, dict) or not isinstance(raw.get("word"), str):
            raise _bad("a word has no text")
        text = raw["word"].strip()  # the engine puts a space in front of most words
        if not text:
            continue
        start, end = _number(raw.get("start")), _number(raw.get("end"))
        if start is None or end is None:
            # Times are never invented: without them there is no usable transcript.
            raise _bad("a word has no start or end time")
        words.append({"start": start, "end": end, "word": text})
    return words
