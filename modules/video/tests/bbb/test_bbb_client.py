import hashlib
import io
import time
from pathlib import Path
from typing import Any

import pytest

from video.bbb.client import BbbError, Client, parse

URL = "https://bbb.lab.invalid/bigbluebutton/"
ANSWER = b"""<response><returncode>SUCCESS</returncode><recordings>
<recording><recordID>abc-1</recordID><name>Intro</name><published>true</published>
<metadata><bbb-context-id>7</bbb-context-id></metadata><playback>
<format><type>presentation</type><url>https://bbb.lab.invalid/p</url></format>
<format><type>video</type><url>https://bbb.lab.invalid/video/abc-1.mp4</url></format>
</playback></recording>
<recording><recordID>abc-2</recordID><published>false</published><playback>
<format><type>video</type><url>https://bbb.lab.invalid/x.mp4</url></format></playback></recording>
</recordings></response>"""


class Opener:
    def __init__(self, body: bytes) -> None:
        self.body, self.urls = body, []  # type: ignore[var-annotated]

    def open(self, url: str, timeout: float) -> Any:
        self.urls.append(url)
        return io.BytesIO(self.body)


def test_only_the_published_video_format_is_taken() -> None:
    first, second = parse(ANSWER)
    assert first.video_url == "https://bbb.lab.invalid/video/abc-1.mp4"
    assert first.metadata == {"bbb-context-id": "7"}
    assert second.video_url is None


def test_the_call_is_signed_and_the_secret_stays_out_of_the_address() -> None:
    opener = Opener(ANSWER)
    Client(URL, "s3cret", opener).recordings()
    expected = hashlib.sha256(b"getRecordingss3cret").hexdigest()
    assert opener.urls == [f"{URL}api/getRecordings?checksum={expected}"]


@pytest.mark.parametrize(
    "body",
    [
        b"<response><returncode>FAILED</returncode></response>",
        b'<!DOCTYPE x [<!ENTITY a "b">]><response/>',
        b"not xml",
    ],
)
def test_a_bad_answer_is_refused(body: bytes) -> None:
    with pytest.raises(BbbError):
        parse(body)


@pytest.mark.parametrize(
    "url",
    [
        "http://bbb.lab.invalid/v.mp4",
        "https://other.invalid/v.mp4",
        "file:///etc/passwd",
    ],
)
def test_nothing_is_fetched_from_another_server(url: str, tmp_path: Path) -> None:
    opener = Opener(b"x")
    with pytest.raises(BbbError):
        Client(URL, "s", opener).download(url, tmp_path / "v.mp4")
    assert opener.urls == []


class Response(io.BytesIO):
    def __init__(self, body: bytes, length: str | None) -> None:
        super().__init__(body)
        self.headers = {} if length is None else {"Content-Length": length}


class Sized(Opener):
    def __init__(self, body: bytes, length: str | None) -> None:
        super().__init__(body)
        self.length = length

    def open(self, url: str, timeout: float) -> Any:
        return Response(self.body, self.length)


def test_a_video_cut_short_is_an_error_not_a_lesson(tmp_path: Path) -> None:
    with pytest.raises(BbbError, match="cut short"):
        Client(URL, "s", Sized(b"0123456789", "100000")).download(
            URL + "v.mp4", tmp_path / "v.mp4"
        )


@pytest.mark.parametrize("length", ["10", None, "not a number"])
def test_a_whole_video_or_one_with_no_usable_length_is_accepted(
    tmp_path: Path, length: str | None
) -> None:
    Client(URL, "s", Sized(b"0123456789", length)).download(
        URL + "v.mp4", tmp_path / "v.mp4"
    )
    assert (tmp_path / "v.mp4").read_bytes() == b"0123456789"


class Chunked(Opener):
    """A chunked answer the server closes early: read(n) raises IncompleteRead, which is no OSError."""

    def open(self, url: str, timeout: float) -> Any:
        import http.client

        class Cut(io.BytesIO):
            headers: dict[str, str] = {}

            def read(self, size: int | None = -1) -> bytes:
                raise http.client.IncompleteRead(b"0123456789")

        return Cut()


def test_a_chunked_answer_cut_short_is_a_failed_try_not_a_crash(tmp_path: Path) -> None:
    with pytest.raises(BbbError, match="download failed"):
        Client(URL, "s", Chunked(b"")).download(URL + "v.mp4", tmp_path / "v.mp4")


def test_a_download_that_takes_too_long_is_stopped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = iter([0.0, 5 * 3600.0, 5 * 3600.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(clock))
    with pytest.raises(BbbError, match="too slow"):
        Client(URL, "s", Opener(b"x")).download(URL + "v.mp4", tmp_path / "v.mp4")


def test_an_empty_video_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(BbbError):
        Client(URL, "s", Opener(b"")).download(URL + "v.mp4", tmp_path / "v.mp4")


def test_a_failed_request_does_not_repeat_the_signed_address() -> None:
    class Broken:
        def open(self, url: str, timeout: float) -> Any:
            raise OSError(url)

    with pytest.raises(BbbError) as seen:
        Client(URL, "s", Broken()).recordings()
    assert "checksum" not in str(seen.value)
