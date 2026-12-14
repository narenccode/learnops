import hashlib
import io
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
