"""The course lookup helper (PRD B4 course structure; B4 §2b).

The answers here follow the shape of core_course_get_courses_by_field in the Moodle 5.3 SOURCE
(`course/externallib.php`, MOODLE_503_STABLE at 236a9d702e62). They are NOT recorded from a site
and NOT lab-verified.
"""

from __future__ import annotations

import dataclasses
from typing import Any

import pytest

from moodle_ws import (
    Course,
    InvalidParameters,
    MoodleClient,
    MoodleUnreachable,
    PermissionDenied,
    SiteSettings,
    UnexpectedResponse,
    find_course,
    messages,
)

from .fake_transport import FakeTransport

FUNCTION = "core_course_get_courses_by_field"
ROW: dict[str, Any] = {"id": 12, "shortname": "DEMO-AI-101", "fullname": "Demo course"}


def answer(*rows: Any) -> dict[str, Any]:
    return {"courses": list(rows), "warnings": []}


def client_for(settings: SiteSettings, transport: FakeTransport) -> MoodleClient:
    return MoodleClient(settings, transport)


def test_lookup_by_id_sends_field_and_value(settings: SiteSettings) -> None:
    transport = FakeTransport(answer=answer(ROW))
    found = find_course(client_for(settings, transport), course_id=12)
    assert found == Course(id=12, shortname="DEMO-AI-101", fullname="Demo course")
    assert transport.calls == [(FUNCTION, {"field": "id", "value": 12})]


def test_lookup_by_shortname_sends_field_and_value(settings: SiteSettings) -> None:
    transport = FakeTransport(answer=answer(ROW))
    found = find_course(client_for(settings, transport), shortname="DEMO-AI-101")
    assert found == Course(id=12, shortname="DEMO-AI-101", fullname="Demo course")
    assert transport.calls == [
        (FUNCTION, {"field": "shortname", "value": "DEMO-AI-101"})
    ]


@pytest.mark.parametrize(
    "keys",
    [
        {},
        {"course_id": 12, "shortname": "DEMO-AI-101"},
        {"course_id": 0},
        {"course_id": -1},
        {"course_id": True},
        {"course_id": 12.0},
        {"course_id": "12"},
        {"shortname": ""},
        {"shortname": "   "},
        {"shortname": 12},
    ],
)
def test_bad_arguments_are_refused_before_anything_is_sent(
    settings: SiteSettings, keys: dict[str, Any]
) -> None:
    transport = FakeTransport(answer=answer(ROW))
    with pytest.raises(InvalidParameters) as caught:
        find_course(client_for(settings, transport), **keys)
    assert str(caught.value) == messages.COURSE_LOOKUP_ARGUMENTS
    assert transport.calls == []


@pytest.mark.parametrize("keys", [{"course_id": 12}, {"shortname": "DEMO-AI-101"}])
def test_a_well_formed_empty_answer_is_none(
    settings: SiteSettings, keys: dict[str, Any]
) -> None:
    transport = FakeTransport(answer=answer())
    assert find_course(client_for(settings, transport), **keys) is None


def test_unknown_fields_are_ignored(settings: SiteSettings) -> None:
    row = {**ROW, "idnumber": "ignored", "visible": 1}
    transport = FakeTransport(answer={**answer(row), "extra": "ignored"})
    found = find_course(client_for(settings, transport), course_id=12)
    assert found is not None
    assert [field.name for field in dataclasses.fields(found)] == [
        "id",
        "shortname",
        "fullname",
    ]


def without(key: str) -> dict[str, Any]:
    return {name: value for name, value in ROW.items() if name != key}


@pytest.mark.parametrize(
    "bad",
    [
        pytest.param(None, id="no answer"),
        pytest.param([], id="not a mapping"),
        pytest.param({"warnings": []}, id="courses absent"),
        pytest.param({"courses": None, "warnings": []}, id="courses is None"),
        pytest.param({"courses": {}, "warnings": []}, id="courses is not a list"),
        pytest.param({"courses": []}, id="warnings absent"),
        pytest.param({"courses": [], "warnings": None}, id="warnings is None"),
        pytest.param(
            {"courses": [], "warnings": [{"warningcode": "1"}]}, id="warning, empty"
        ),
        pytest.param(
            {"courses": [ROW], "warnings": [{"warningcode": "1"}]}, id="warning"
        ),
        pytest.param(answer(ROW, ROW), id="two courses"),
        pytest.param(answer(None), id="row is None"),
        pytest.param(answer(without("id")), id="id absent"),
        pytest.param(answer({**ROW, "id": "12"}), id="id is text"),
        pytest.param(answer({**ROW, "id": True}), id="id is bool"),
        pytest.param(answer({**ROW, "id": 0}), id="id is zero"),
        pytest.param(answer(without("shortname")), id="shortname absent"),
        pytest.param(answer({**ROW, "shortname": ""}), id="shortname empty"),
        pytest.param(answer({**ROW, "shortname": None}), id="shortname is None"),
        pytest.param(answer(without("fullname")), id="fullname absent"),
        pytest.param(answer({**ROW, "fullname": 5}), id="fullname is a number"),
    ],
)
def test_a_malformed_answer_is_never_a_course_or_none(
    settings: SiteSettings, bad: Any
) -> None:
    transport = FakeTransport(answer=bad)
    with pytest.raises(UnexpectedResponse) as caught:
        find_course(client_for(settings, transport), course_id=12)
    assert str(caught.value) == messages.COURSE_ANSWER_INVALID


def test_a_course_with_another_id_is_refused(settings: SiteSettings) -> None:
    transport = FakeTransport(answer=answer({**ROW, "id": 13}))
    with pytest.raises(UnexpectedResponse):
        find_course(client_for(settings, transport), course_id=12)


@pytest.mark.parametrize(
    ("asked", "returned"),
    [
        ("DEMO-AI-101", "DEMO-AI-102"),
        ("DEMO-AI-101", "demo-ai-101"),
        ("DEMO-AI-101", "DEMO-AI-101 "),
        # The 5.3 source formats the returned shortname, so "&" may come back as an entity.
        # It is refused rather than decoded on a guess.
        ("R&D", "R&amp;D"),
    ],
)
def test_a_course_with_another_shortname_is_refused(
    settings: SiteSettings, asked: str, returned: str
) -> None:
    transport = FakeTransport(answer=answer({**ROW, "shortname": returned}))
    with pytest.raises(UnexpectedResponse) as caught:
        find_course(client_for(settings, transport), shortname=asked)
    assert asked not in str(caught.value)
    assert returned not in str(caught.value)


@pytest.mark.parametrize(
    ("failure", "expected"),
    [
        (PermissionDenied("raw"), PermissionDenied),
        (TimeoutError("raw"), MoodleUnreachable),
    ],
)
def test_client_errors_pass_through(
    settings: SiteSettings, failure: Exception, expected: type[Exception]
) -> None:
    transport = FakeTransport(failure=failure)
    with pytest.raises(expected) as caught:
        find_course(client_for(settings, transport), course_id=12)
    assert "raw" not in str(caught.value)
