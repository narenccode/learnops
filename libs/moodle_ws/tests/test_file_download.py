"""Downloading a submitted file (B4 §2 "Submission files"; lab check 10; support for FR-G-01).

B4 as written: the token goes in the site's own file address. These tests use an injected opener,
so no socket is opened and no Moodle is reached. NOT VERIFIED on a lab site: the request form, the
error answer, and whether Moodle 5.3 also accepts the token outside the address (lab block L4).
"""

from __future__ import annotations

from dataclasses import replace
from email.message import Message
from io import BytesIO
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlsplit
from urllib.request import Request

import pytest

from moodle_ws import (
    InvalidParameters,
    MoodleClient,
    FileNotFound,
    MoodleUnreachable,
    PermissionDenied,
    NotSupported,
    SiteSettings,
    TokenInvalid,
    UnexpectedResponse,
)
from moodle_ws.http_transport import HttpTransport, TransportLimits, build_moodle_opener

from .conftest import FAKE_TOKEN, FAKE_URL
from .fake_transport import FakeTransport
from .test_http_transport import Opener, _Redirecting, answer

PATH = (
    "webservice/pluginfile.php/90/assignsubmission_file/submission_files/32/report.md"
)


def client(settings: SiteSettings, opener: Any, **limits: Any) -> MoodleClient:
    return MoodleClient(settings, HttpTransport(opener, TransportLimits(**limits)))


def test_a_file_is_fetched_from_the_site_with_the_token_in_the_query(
    settings: SiteSettings,
) -> None:
    opener = Opener(b"# Report\n")
    assert client(settings, opener).download(PATH, max_bytes=100) == b"# Report\n"
    [request] = opener.requests
    parts = urlsplit(request.full_url)
    assert request.get_method() == "GET"
    assert request.data is None
    assert f"{parts.scheme}://{parts.netloc}" == FAKE_URL
    assert parts.path == "/" + PATH
    assert parse_qsl(parts.query) == [("token", FAKE_TOKEN)]


def test_a_site_under_a_folder_keeps_its_folder(settings: SiteSettings) -> None:
    opener = Opener(b"x")
    client(replace(settings, url=FAKE_URL + "/moodle/"), opener).download(
        PATH, max_bytes=10
    )
    assert urlsplit(opener.requests[0].full_url).path == "/moodle/" + PATH


@pytest.mark.parametrize(
    "path",
    [
        "",
        "/" + PATH,
        "https://moodle45.lab.invalid/" + PATH,
        "//elsewhere.invalid/" + PATH,
        "webservice/rest/server.php",
        "webservice/pluginfile.php/../../admin",
        "webservice/pluginfile.php/90//x",
        "webservice/pluginfile.php/90/./x",
        PATH + "?token=other",
        PATH + "#x",
        PATH.replace("/", "\\"),
        PATH + " x",
        PATH + "\n",
        None,
        b"webservice/pluginfile.php/1",
    ],
)
def test_a_bad_path_is_refused_before_anything_is_sent(
    settings: SiteSettings, path: Any
) -> None:
    opener = Opener()
    with pytest.raises(InvalidParameters):
        client(settings, opener).download(path, max_bytes=10)
    assert opener.requests == []


@pytest.mark.parametrize("max_bytes", [0, -1, True, 1.5, None])
def test_a_bad_size_limit_is_refused(settings: SiteSettings, max_bytes: Any) -> None:
    opener = Opener()
    with pytest.raises(InvalidParameters):
        client(settings, opener).download(PATH, max_bytes=max_bytes)
    assert opener.requests == []


def test_a_file_larger_than_the_limit_is_refused(settings: SiteSettings) -> None:
    with pytest.raises(UnexpectedResponse):
        client(settings, Opener(b"x" * 11)).download(PATH, max_bytes=10)
    assert client(settings, Opener(b"x" * 10)).download(PATH, max_bytes=10) == b"x" * 10


def test_the_call_size_limit_does_not_apply_to_a_file(settings: SiteSettings) -> None:
    small_calls = client(settings, Opener(b"x" * 50), max_response_bytes=8)
    assert small_calls.download(PATH, max_bytes=100) == b"x" * 50


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        (
            answer({"exception": "moodle_exception", "errorcode": "invalidtoken"}),
            TokenInvalid,
        ),
        (answer({"exception": "x", "errorcode": "something_new"}), UnexpectedResponse),
    ],
)
def test_an_error_answer_instead_of_the_file_is_a_typed_error(
    settings: SiteSettings, body: bytes, kind: type[Exception]
) -> None:
    with pytest.raises(kind) as raised:
        client(settings, Opener(body)).download(PATH, max_bytes=1000)
    assert type(raised.value) is kind


def test_a_json_file_without_an_exception_is_just_a_file(
    settings: SiteSettings,
) -> None:
    body = answer({"notes": "a learner's JSON file"})
    assert client(settings, Opener(body)).download(PATH, max_bytes=1000) == body


@pytest.mark.parametrize(
    "failure",
    [
        HTTPError(
            f"{FAKE_URL}/{PATH}?token={FAKE_TOKEN}",
            500,
            "Not found",
            Message(),
            BytesIO(b""),
        ),
        URLError(f"refused {FAKE_URL}/{PATH}?token={FAKE_TOKEN}"),
        TimeoutError(f"timed out {FAKE_TOKEN}"),
    ],
)
def test_a_failed_download_never_shows_the_address_or_the_token(
    settings: SiteSettings, failure: Exception
) -> None:
    with pytest.raises(MoodleUnreachable) as raised:
        client(settings, Opener(failure=failure)).download(PATH, max_bytes=10)
    error = raised.value
    assert FAKE_TOKEN not in str(error) and "pluginfile" not in str(error)
    assert error.__context__ is None and error.__cause__ is None


def test_the_transport_alone_never_raises_the_address(settings: SiteSettings) -> None:
    failure = HTTPError(
        f"{FAKE_URL}/{PATH}?token={FAKE_TOKEN}", 500, "x", Message(), BytesIO(b"")
    )
    with pytest.raises(OSError) as raised:
        HttpTransport(Opener(failure=failure)).download(settings, PATH, 10)
    assert FAKE_TOKEN not in repr(raised.value.args)
    assert raised.value.__context__ is None and not isinstance(raised.value, HTTPError)


def test_a_redirect_is_never_followed(settings: SiteSettings) -> None:
    network = _Redirecting()
    transport = HttpTransport(build_moodle_opener(network))
    with pytest.raises(UnexpectedResponse):
        MoodleClient(settings, transport).download(PATH, max_bytes=10)
    assert network.hosts == ["moodle45.lab.invalid"]


def test_a_slow_trickle_is_abandoned_at_the_deadline(settings: SiteSettings) -> None:
    now = [0.0]

    class Trickle:
        def read1(self, amt: int = -1, /) -> bytes:
            now[0] += 4.0
            return b" "

        def __enter__(self) -> Trickle:
            return self

        def __exit__(self, *args: object) -> None:
            return None

    transport = HttpTransport(
        lambda request, timeout: Trickle(),
        TransportLimits(deadline_s=10.0),
        lambda: now[0],
    )
    with pytest.raises(MoodleUnreachable):
        MoodleClient(settings, transport).download(PATH, max_bytes=1000)


def test_a_transport_without_download_is_not_supported(settings: SiteSettings) -> None:
    with pytest.raises(NotSupported):
        MoodleClient(settings, FakeTransport()).download(PATH, max_bytes=10)


def test_requests_are_built_from_the_settings_only(settings: SiteSettings) -> None:
    """The path cannot change the host: it is joined to the site address, never parsed alone."""
    opener = Opener(b"x")
    client(settings, opener).download(
        "webservice/pluginfile.php/1/@elsewhere.invalid/x", max_bytes=10
    )
    assert isinstance(opener.requests[0], Request)
    assert urlsplit(opener.requests[0].full_url).hostname == "moodle45.lab.invalid"


# --- found on the Moodle 5.3 lab on 8 December 2026 ----------------------------------------------

# Moodle's answer when the service may not download files ("Can download files" off): HTTP 200 with
# this body, 125 bytes. Before this fix it was saved as the file.
LAB_ACCESS_EXCEPTION = (
    b'{"error":"Access control exception","errorcode":"accessexception",'
    b'"stacktrace":null,"debuginfo":null,"reproductionlink":null}'
)


def test_the_labs_access_exception_is_an_error_never_the_file(
    settings: SiteSettings,
) -> None:
    assert len(LAB_ACCESS_EXCEPTION) == 125
    with pytest.raises(PermissionDenied) as raised:
        client(settings, Opener(LAB_ACCESS_EXCEPTION)).download(PATH, max_bytes=1000)
    assert type(raised.value) is PermissionDenied


@pytest.mark.parametrize(
    ("body", "kind"),
    [
        (answer({"error": "Invalid token", "errorcode": "invalidtoken"}), TokenInvalid),
        (answer({"errorcode": "something_new"}), UnexpectedResponse),
        (b'  {"errorcode": "accessexception"}', PermissionDenied),
    ],
)
def test_an_errorcode_answer_is_moodles_error(
    settings: SiteSettings, body: bytes, kind: type[Exception]
) -> None:
    with pytest.raises(kind):
        client(settings, Opener(body)).download(PATH, max_bytes=1000)


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (404, FileNotFound),
        (401, PermissionDenied),
        (403, PermissionDenied),
        (400, UnexpectedResponse),
        (500, MoodleUnreachable),
        (503, MoodleUnreachable),
    ],
)
def test_an_http_status_gives_its_own_error_without_the_address(
    settings: SiteSettings, status: int, kind: type[Exception]
) -> None:
    failure = HTTPError(
        f"{FAKE_URL}/{PATH}?token={FAKE_TOKEN}", status, "x", Message(), BytesIO(b"")
    )
    with pytest.raises(kind) as raised:
        client(settings, Opener(failure=failure)).download(PATH, max_bytes=10)
    error = raised.value
    assert type(error) is kind
    assert FAKE_TOKEN not in str(error) and "pluginfile" not in str(error)
    assert error.__context__ is None and error.__cause__ is None


def test_a_missing_file_is_not_retryable() -> None:
    assert FileNotFound.retryable is False


def test_an_expected_size_that_differs_is_refused(settings: SiteSettings) -> None:
    with pytest.raises(UnexpectedResponse):
        client(settings, Opener(b"x" * 125)).download(
            PATH, max_bytes=1000, expected_size=66
        )
    data = client(settings, Opener(b"x" * 66)).download(
        PATH, max_bytes=1000, expected_size=66
    )
    assert len(data) == 66


@pytest.mark.parametrize("expected", [-1, True, 1.5, "66"])
def test_a_bad_expected_size_is_refused_before_sending(
    settings: SiteSettings, expected: Any
) -> None:
    opener = Opener()
    with pytest.raises(InvalidParameters):
        client(settings, opener).download(PATH, max_bytes=1000, expected_size=expected)
    assert opener.requests == []


# --- review on #322 (8 Dec): a cut-off answer, broken HTTP, one shared path rule -----------------


class _Cut:
    """What http.client leaves when the body ends before its Content-Length: read1 returns b""
    and `length` still counts the missing bytes."""

    def __init__(self, body: bytes, declared: int) -> None:
        self._body = body
        self.length = declared

    def read1(self, amt: int = -1, /) -> bytes:
        part, self._body = self._body[:amt], self._body[amt:]
        self.length -= len(part)
        return part

    def __enter__(self) -> _Cut:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_a_cut_off_file_is_unreachable_not_returned(settings: SiteSettings) -> None:
    transport = HttpTransport(lambda request, timeout: _Cut(b"x" * 10, 100))
    with pytest.raises(MoodleUnreachable):
        MoodleClient(settings, transport).download(PATH, max_bytes=1000)


def test_a_cut_off_call_answer_is_unreachable_too(settings: SiteSettings) -> None:
    transport = HttpTransport(lambda request, timeout: _Cut(b"[1,2]", 100))
    with pytest.raises(MoodleUnreachable):
        MoodleClient(settings, transport).call(
            "core_course_get_contents", {"courseid": 6}
        )


def test_a_whole_answer_with_its_length_is_returned(settings: SiteSettings) -> None:
    transport = HttpTransport(lambda request, timeout: _Cut(b"x" * 10, 10))
    assert MoodleClient(settings, transport).download(PATH, max_bytes=1000) == b"x" * 10


def test_a_real_server_that_stops_early_is_caught(
    settings: SiteSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A local server sends Content-Length: 100, then 10 bytes, and closes (the review's case).
    The conftest blocks sockets, so this test lifts the block for one loopback server only."""
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from urllib.request import HTTPHandler

    monkeypatch.undo()

    class Short(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", "100")
            self.end_headers()
            self.wfile.write(b"0123456789")
            self.close_connection = True

        def log_message(self, *args: object) -> None:
            pass

    server = HTTPServer(("127.0.0.1", 0), Short)
    threading.Thread(target=server.handle_request, daemon=True).start()
    local = replace(
        settings, url=f"http://127.0.0.1:{server.server_port}", allow_plain_http=True
    )
    transport = HttpTransport(build_moodle_opener(HTTPHandler()))
    try:
        with pytest.raises(MoodleUnreachable):
            MoodleClient(local, transport).download(PATH, max_bytes=1000)
    finally:
        server.server_close()


@pytest.mark.parametrize(
    "failure",
    [
        __import__("http.client").client.IncompleteRead(b"x", 5),
        __import__("http.client").client.BadStatusLine("x"),
    ],
)
def test_broken_http_never_leaves_the_transport_as_itself(
    settings: SiteSettings, failure: Exception
) -> None:
    with pytest.raises(ConnectionError) as raised:
        HttpTransport(Opener(failure=failure)).download(settings, PATH, 10)
    assert raised.value.__context__ is None


@pytest.mark.parametrize(
    "path",
    [
        "webservice/pluginfile.php/1/a/%2e%2e/%2e%2e/x",
        "webservice/pluginfile.php/1/a%2F..%2Fx",
        "webservice/pluginfile.php/1/..%5cx",
        "webservice/pluginfile.php/1/%2E/x",
        "webservice/pluginfile.php/1/a%2fb",
    ],
)
def test_encoded_dot_and_slash_parts_are_refused_before_sending(
    settings: SiteSettings, path: str
) -> None:
    opener = Opener()
    with pytest.raises(InvalidParameters):
        client(settings, opener).download(path, max_bytes=10)
    assert opener.requests == []


def test_the_download_and_the_submission_read_share_one_path_rule() -> None:
    import inspect

    from moodle_ws import assignments
    from moodle_ws.client import is_file_path, is_site_relative_path

    assert "is_site_relative_path(" in inspect.getsource(is_file_path)
    assert is_site_relative_path("a/b") and not is_site_relative_path("a/%2e%2e/b")
    assert "is_site_relative_path(" in inspect.getsource(assignments._site_path)


# --- review on #403 (14 Dec): a learner's file that looks like Moodle's error ------------------


@pytest.mark.parametrize(
    "body",
    [
        b'{"errorcode": "x"}',
        b'{"exception": "my notes"}',
        b'{"errorcode": "invalidtoken"}',
        LAB_ACCESS_EXCEPTION,  # even Moodle's own words, pasted by a learner as the report
    ],
)
def test_a_file_of_the_listed_size_is_the_file_even_when_it_looks_like_an_error(
    settings: SiteSettings, body: bytes
) -> None:
    """A learner's report.md holding JSON stopped the fetch of the whole course. Moodle's error
    answer has its own length (125 bytes on the lab for a 66-byte file), so an answer of exactly
    the listed size is the file."""
    data = client(settings, Opener(body)).download(
        PATH, max_bytes=1000, expected_size=len(body)
    )
    assert data == body


def test_an_error_answer_of_another_length_than_listed_is_still_moodles_error(
    settings: SiteSettings,
) -> None:
    """The lab's case: "Can download files" off, a 66-byte file, a 125-byte answer."""
    with pytest.raises(PermissionDenied):
        client(settings, Opener(LAB_ACCESS_EXCEPTION)).download(
            PATH, max_bytes=1000, expected_size=66
        )
