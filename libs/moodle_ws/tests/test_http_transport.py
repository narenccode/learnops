"""HttpTransport with an injected opener: no socket is opened (conftest), and no Moodle is reached.

These show the request is built and the answer read as Moodle's REST protocol is documented. They
show nothing about a real Moodle (lab check 1).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from email.message import Message
from io import BytesIO
from typing import Any
from urllib.error import HTTPError
from urllib.parse import parse_qsl
from urllib.request import HTTPSHandler, Request
from urllib.response import addinfourl

import pytest

from moodle_ws import (
    FunctionNotAllowed,
    HttpTransport,
    MoodleClient,
    MoodleConfigError,
    MoodleUnreachable,
    NotSupported,
    Outcome,
    PermissionDenied,
    SiteSettings,
    TokenInvalid,
    UnexpectedResponse,
    write_draft_grade,
)
from moodle_ws.http_transport import (
    TransportLimits,
    build_moodle_opener,
    encode_params,
    endpoint,
    load_limits,
)

from .conftest import FAKE_TOKEN, VALID_WRITE, WRITE_CONTEXT


class _Answer:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read1(self, amt: int = -1, /) -> bytes:
        size = len(self._body) if amt < 0 else amt
        part, self._body = self._body[:size], self._body[size:]
        return part

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *args: object) -> None:
        return None


@dataclass
class Opener:
    body: bytes = b"[]"
    failure: Exception | None = None
    requests: list[Request] = field(default_factory=list)
    timeouts: list[float] = field(default_factory=list)

    def __call__(self, request: Request, timeout: float) -> _Answer:
        self.requests.append(request)
        self.timeouts.append(timeout)
        if self.failure is not None:
            raise self.failure
        return _Answer(self.body)

    def form(self) -> list[tuple[str, str]]:
        data = self.requests[-1].data
        assert isinstance(data, bytes)
        return parse_qsl(data.decode("utf-8"), keep_blank_values=True)


def answer(value: Any) -> bytes:
    return json.dumps(value).encode("utf-8")


def test_posts_to_the_rest_endpoint_with_the_token_in_the_body(
    settings: SiteSettings,
) -> None:
    opener = Opener(answer({"assignments": []}))
    result = HttpTransport(opener).call(
        settings, "mod_assign_get_grades", {"assignmentids": [7]}
    )
    request = opener.requests[0]
    assert result == {"assignments": []}
    assert request.get_method() == "POST"
    assert request.full_url == "https://moodle45.lab.invalid/webservice/rest/server.php"
    assert FAKE_TOKEN not in request.full_url
    assert opener.form() == [
        ("wstoken", FAKE_TOKEN),
        ("wsfunction", "mod_assign_get_grades"),
        ("moodlewsrestformat", "json"),
        ("assignmentids[0]", "7"),
    ]


def test_endpoint_ignores_a_trailing_slash(settings: SiteSettings) -> None:
    with_slash = SiteSettings(settings.site, "4.5", settings.url + "/", settings.token)
    assert endpoint(with_slash) == endpoint(settings)


def test_parameters_use_moodles_array_form() -> None:
    assert encode_params(
        {
            "assignmentid": 7,
            "grade": 84.5,
            "applytoall": 0,
            "flag": True,
            "skipped": None,
            "plugindata": {"editor": {"text": "Good", "format": 1}},
            "ids": [3, 4],
        }
    ) == [
        ("assignmentid", "7"),
        ("grade", "84.5"),
        ("applytoall", "0"),
        ("flag", "1"),
        ("plugindata[editor][text]", "Good"),
        ("plugindata[editor][format]", "1"),
        ("ids[0]", "3"),
        ("ids[1]", "4"),
    ]


def test_a_set_is_refused_before_anything_is_sent(settings: SiteSettings) -> None:
    opener = Opener()
    with pytest.raises(UnexpectedResponse):
        HttpTransport(opener).call(settings, "mod_assign_get_grades", {"ids": {7}})
    assert opener.requests == []


def test_a_void_function_answers_null(settings: SiteSettings) -> None:
    assert HttpTransport(Opener(b"null")).call(settings, "f", {}) is None


@pytest.mark.parametrize(
    ("errorcode", "kind"),
    [
        ("invalidtoken", TokenInvalid),
        ("accessexception", PermissionDenied),
        ("nopermissions", PermissionDenied),
        ("requireloginerror", PermissionDenied),
        ("webservicesnotenabled", NotSupported),
        ("servicenotavailable", NotSupported),
        ("invalidparameter", UnexpectedResponse),
        ("something_new", UnexpectedResponse),
    ],
)
def test_moodle_error_answers_become_typed_errors(
    settings: SiteSettings, errorcode: str, kind: type[Exception]
) -> None:
    body = answer(
        {
            "exception": "moodle_exception",
            "errorcode": errorcode,
            "message": f"detail with {FAKE_TOKEN} and https://moodle45.lab.invalid/x?y=1",
        }
    )
    with pytest.raises(kind) as raised:
        HttpTransport(Opener(body)).call(settings, "f", {})
    assert type(raised.value) is kind
    assert FAKE_TOKEN not in str(raised.value)
    assert "https://" not in str(raised.value)


@pytest.mark.parametrize(
    "body", [b"<html>login</html>", b"\xff\xfe", b"", b"{not json"]
)
def test_an_answer_that_is_not_json_is_unexpected(
    settings: SiteSettings, body: bytes
) -> None:
    with pytest.raises(UnexpectedResponse):
        HttpTransport(Opener(body)).call(settings, "f", {})


def test_a_too_large_answer_is_refused(settings: SiteSettings) -> None:
    limits = TransportLimits(max_response_bytes=8)
    with pytest.raises(UnexpectedResponse):
        HttpTransport(Opener(b" " * 9), limits).call(settings, "f", {})


def test_an_answer_of_exactly_the_limit_is_read(settings: SiteSettings) -> None:
    limits = TransportLimits(max_response_bytes=4)
    assert HttpTransport(Opener(b"null"), limits).call(settings, "f", {}) is None


def test_the_timeout_is_passed_to_the_opener(settings: SiteSettings) -> None:
    opener = Opener()
    HttpTransport(opener, TransportLimits(timeout_s=5.0)).call(settings, "f", {})
    assert opener.timeouts == [5.0]


def test_the_timeout_never_exceeds_the_deadline(settings: SiteSettings) -> None:
    opener = Opener()
    limits = TransportLimits(timeout_s=30.0, deadline_s=7.0)
    HttpTransport(opener, limits, clock=lambda: 0.0).call(settings, "f", {})
    assert opener.timeouts == [7.0]


def test_a_slow_trickle_is_abandoned_at_the_overall_deadline(
    settings: SiteSettings,
) -> None:
    now = [0.0]

    class Trickle(_Answer):
        def read1(self, amt: int = -1, /) -> bytes:
            now[0] += 4.0  # every read is quicker than the timeout, the total is not
            return b" "

    limits = TransportLimits(timeout_s=5.0, deadline_s=10.0)
    transport = HttpTransport(
        lambda request, timeout: Trickle(b""), limits, lambda: now[0]
    )
    with pytest.raises(TimeoutError):
        transport.call(settings, "f", {})
    assert now[0] == 12.0


class _Redirecting(HTTPSHandler):
    """Stands in for the network inside the real opener: answers every request with a redirect."""

    def __init__(self) -> None:
        super().__init__()
        self.hosts: list[str] = []

    def https_open(self, req: Request) -> addinfourl:  # type: ignore[override]
        self.hosts.append(req.host)
        headers = Message()
        headers["Location"] = "https://elsewhere.invalid/collect"
        response = addinfourl(BytesIO(b""), headers, req.full_url, 302)
        response.msg = "Found"  # type: ignore[attr-defined]  # urllib reads it
        return response


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_a_redirect_is_never_followed(settings: SiteSettings, status: int) -> None:
    class Redirect(_Redirecting):
        def https_open(self, req: Request) -> addinfourl:  # type: ignore[override]
            response = super().https_open(req)
            response.code = status
            return response

    network = Redirect()
    opener = build_moodle_opener(network)
    with pytest.raises(UnexpectedResponse):
        HttpTransport(opener).call(settings, "f", {})
    assert network.hosts == ["moodle45.lab.invalid"]


@pytest.mark.parametrize(
    ("status", "expected"),
    [(302, UnexpectedResponse), (403, HTTPError), (500, HTTPError)],
)
def test_an_http_error_response_is_closed(
    settings: SiteSettings, status: int, expected: type[Exception]
) -> None:
    body = BytesIO(b"error page")
    failure = HTTPError(endpoint(settings), status, "status", Message(), body)
    with pytest.raises(expected):
        HttpTransport(Opener(failure=failure)).call(settings, "f", {})
    assert body.closed


def test_a_proxy_in_the_environment_is_not_used(
    settings: SiteSettings, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name in ("http_proxy", "https_proxy", "HTTPS_PROXY", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://proxy.invalid:3128")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    network = _Redirecting()
    with pytest.raises(UnexpectedResponse):
        HttpTransport(build_moodle_opener(network)).call(settings, "f", {})
    assert network.hosts == ["moodle45.lab.invalid"]


def test_limits_have_defaults_when_nothing_is_set() -> None:
    assert load_limits({}) == TransportLimits(30.0, 120.0, 10 * 1024 * 1024)


def test_limits_are_read_from_the_environment() -> None:
    assert load_limits(
        {
            "MOODLE_WS_TIMEOUT_S": "5",
            "MOODLE_WS_DEADLINE_S": "20.5",
            "MOODLE_WS_MAX_RESPONSE_BYTES": "1024",
        }
    ) == TransportLimits(5.0, 20.5, 1024)


@pytest.mark.parametrize(
    "variable",
    ["MOODLE_WS_TIMEOUT_S", "MOODLE_WS_DEADLINE_S", "MOODLE_WS_MAX_RESPONSE_BYTES"],
)
@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "soon", "secretvalue123"])
def test_a_bad_limit_names_the_variable_never_the_value(
    variable: str, value: str
) -> None:
    with pytest.raises(MoodleConfigError) as raised:
        load_limits({variable: value})
    assert variable in str(raised.value)
    assert "secretvalue123" not in str(raised.value)


def test_through_the_client_a_network_failure_is_unreachable_without_the_token(
    settings: SiteSettings,
) -> None:
    opener = Opener(
        failure=OSError(f"refused {FAKE_TOKEN} https://moodle45.lab.invalid/x")
    )
    client = MoodleClient(settings, HttpTransport(opener))
    with pytest.raises(MoodleUnreachable) as raised:
        client.call("mod_assign_get_grades", {"assignmentids": [7]})
    assert FAKE_TOKEN not in str(raised.value)
    assert raised.value.__context__ is None


def test_through_the_client_the_allow_list_is_checked_before_the_opener(
    settings: SiteSettings,
) -> None:
    opener = Opener()
    client = MoodleClient(settings, HttpTransport(opener))
    with pytest.raises(FunctionNotAllowed):
        client.call("core_user_delete_users", {"userids": [42]})
    assert opener.requests == []


# --- a whole draft-grade write over HTTP (B4 R16 to R18 are enforced, so writes are on) -----------


class _ScriptedMoodle:
    """Answers by wsfunction, as Moodle's REST server would; a write changes what is read back."""

    def __init__(self) -> None:
        self.functions: list[str] = []
        self.saved = False

    def __call__(self, request: Request, timeout: float) -> _Answer:
        data = request.data
        assert isinstance(data, bytes)
        form = dict(parse_qsl(data.decode("utf-8")))
        self.functions.append(form["wsfunction"])
        return _Answer(answer(self._answer(form["wsfunction"])))

    def _answer(self, function: str) -> Any:
        if function == "mod_assign_get_submission_status":
            state = "readyforrelease" if self.saved else "inmarking"
            return {
                "lastattempt": {
                    "gradingstatus": state,
                    "submission": {"attemptnumber": 0},
                }
            }
        if function == "mod_assign_get_grades":
            if not self.saved:
                warning = {"item": "assignment", "itemid": 7, "warningcode": "3"}
                return {"assignments": [], "warnings": [warning]}
            row = {"userid": 42, "attemptnumber": 0, "grade": "84.50000"}
            return {
                "assignments": [{"assignmentid": 7, "grades": [row]}],
                "warnings": [],
            }
        assert function == "mod_assign_save_grade"
        self.saved = True
        return None


def test_a_draft_grade_write_goes_over_http_after_the_checks(
    settings: SiteSettings,
) -> None:
    moodle = _ScriptedMoodle()
    client = MoodleClient(settings, HttpTransport(moodle))
    result = write_draft_grade(client, VALID_WRITE, 100, WRITE_CONTEXT)
    assert result.outcome is Outcome.VERIFIED
    assert moodle.functions == [
        "mod_assign_get_submission_status",
        "mod_assign_get_grades",  # R16, before the write
        "mod_assign_save_grade",
        "mod_assign_get_submission_status",
        "mod_assign_get_grades",
    ]
