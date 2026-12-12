"""OPS-06: the writer inserts one parameterised row, refuses bad input before touching the database,
and never repeats a value or a credential in an error."""

import json
from pathlib import Path
from typing import Any

import pytest

from audit_log import AuditEntry, AuditError, InvalidEntryError, messages, record

from .fakes import FakeConnection

MARKER = "marker-value-123"


def person(**changes: Any) -> AuditEntry:
    values: dict[str, Any] = {
        "module": "video",
        "actor": "sub-of-a-mentor",
        "action": "lesson.approve",
        "iss": "https://moodle.lab.invalid",
        "lti_context_id": "42",
        "object_ids": {"lesson_id": 7, "slug": "intro-01"},
    }
    values.update(changes)
    return AuditEntry(**values)


def test_a_person_entry_is_one_parameterised_insert() -> None:
    connection = FakeConnection()
    record(connection, person())
    assert len(connection.calls) == 1
    query, params = connection.calls[0]
    assert query.lstrip().startswith("INSERT INTO shared.audit_log")
    assert query.count("%s") == 6
    assert params is not None and len(params) == 6
    assert params[:5] == (
        "video",
        "sub-of-a-mentor",
        "lesson.approve",
        "https://moodle.lab.invalid",
        "42",
    )
    assert json.loads(params[5]) == {"lesson_id": 7, "slug": "intro-01"}


def test_no_value_is_written_into_the_sql_text() -> None:
    connection = FakeConnection()
    record(connection, person(actor=MARKER))
    query, params = connection.calls[0]
    assert MARKER not in query
    assert params is not None and MARKER in params


def test_the_time_is_the_databases_not_the_callers() -> None:
    connection = FakeConnection()
    record(connection, person())
    assert "occurred_at" not in connection.calls[0][0]


def test_a_system_entry_may_have_no_issuer_and_no_course() -> None:
    connection = FakeConnection()
    record(
        connection,
        AuditEntry(module="video", actor="system:worker-1", action="job.run"),
    )
    _, params = connection.calls[0]
    assert params is not None
    assert params[3] is None and params[4] is None
    assert json.loads(params[5]) == {}


def test_a_system_entry_may_name_a_course() -> None:
    entry = AuditEntry(
        module="video",
        actor="system:retention",
        action="lesson.remove",
        iss="https://moodle.lab.invalid",
        lti_context_id="9",
    )
    record(FakeConnection(), entry)


@pytest.mark.parametrize(
    "changes",
    [
        {"module": ""},
        {"module": "Video"},
        {"module": "v" * 101},
        {"module": 5},
        {"actor": ""},
        {"actor": 5},
        {"actor": "x" * 256},
        {"actor": "line\nbreak"},
        {"actor": "system:"},
        {"actor": "system:with space"},
        {"action": ""},
        {"action": "Lesson Approve"},
        {"action": "a" * 101},
        {"iss": None},  # a person needs the issuer of their sub
        {"iss": ""},
        {"iss": "i" * 2049},
        {"lti_context_id": ""},
        {"lti_context_id": "c" * 256},
        {"lti_context_id": "42", "iss": None},  # a course needs its issuer
    ],
)
def test_a_bad_entry_is_refused_before_the_database(changes: dict[str, Any]) -> None:
    connection = FakeConnection()
    with pytest.raises(InvalidEntryError):
        record(connection, person(**changes))
    assert connection.calls == []


@pytest.mark.parametrize(
    "object_ids",
    [
        "not a mapping",
        [("lesson_id", 1)],
        {1: "x"},
        {"Lesson": 1},
        {"lesson id": 1},
        {"": 1},
        {"k" + str(n): n for n in range(21)},
        {"lesson_id": 1.5},
        {"lesson_id": True},
        {"lesson_id": None},
        {"lesson_id": ["a"]},
        {"lesson_id": {"a": 1}},
        {"lesson_id": 2**63},
        {"lesson_id": "has a space"},
        {"lesson_id": "new\nline"},
        {"lesson_id": ""},
        {"lesson_id": "x" * 129},
        {"title": "Ana Gómez asked a question"},
    ],
)
def test_object_ids_hold_only_short_identifiers(object_ids: Any) -> None:
    connection = FakeConnection()
    with pytest.raises(InvalidEntryError):
        record(connection, person(object_ids=object_ids))
    assert connection.calls == []


def test_object_ids_accept_integers_and_identifier_strings() -> None:
    ids = {"lesson_id": 7, "idnumber": "week1.page-2", "course": "a:b/c_d", "n": -3}
    connection = FakeConnection()
    record(connection, person(object_ids=ids))
    params = connection.calls[0][1]
    assert params is not None and json.loads(params[5]) == ids


def test_a_refusal_never_repeats_the_value() -> None:
    for changes in (
        {"actor": MARKER + "\n"},
        {"module": MARKER},
        {"object_ids": {"lesson_id": MARKER + " x"}},
        {"iss": None, "actor": MARKER},
    ):
        with pytest.raises(InvalidEntryError) as error:
            record(FakeConnection(), person(**changes))
        assert MARKER not in str(error.value)


def test_a_database_failure_is_an_audit_error_with_only_the_error_type() -> None:
    failing = FakeConnection(error=RuntimeError("connection detail " + MARKER))
    with pytest.raises(AuditError) as error:
        record(failing, person())
    assert not isinstance(error.value, InvalidEntryError)
    assert "RuntimeError" in str(error.value)
    assert MARKER not in str(error.value)
    assert error.value.__cause__ is None and error.value.__suppress_context__


def test_every_message_says_what_to_do_next() -> None:
    texts = [
        value
        for name, value in vars(messages).items()
        if name.isupper() and isinstance(value, str)
    ]
    assert texts
    for text in texts:
        assert text.rstrip().endswith(".") and len(text) > 40


def test_the_writer_reads_no_environment_and_makes_no_connection() -> None:
    # Credentials stay with the caller's own *_DATABASE_URL (decision 0024 item 4).
    source = "\n".join(
        path.read_text(encoding="utf-8")
        for path in Path(__file__).resolve().parents[1].glob("*.py")
    )
    for forbidden in ("os.environ", "getenv", "psycopg.connect", "DATABASE_URL"):
        assert forbidden not in source, forbidden
