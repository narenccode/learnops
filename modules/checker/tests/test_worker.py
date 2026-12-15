"""The check worker (FR-C-09, OPS-10). The queue is faked: the SQL itself is tested in test_runs."""

from __future__ import annotations

import contextlib
import dataclasses
import datetime
import json
import threading
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import psycopg
import pytest

from builders.test_mbz_builder import course_files, write  # reuse the backup maker
from checker import messages, runs, worker
from test_runs import db, needs_database  # noqa: F401 - db is a fixture

DAY = datetime.date(2026, 12, 12)


class Connection:
    """Takes the audit entry the worker writes with each result."""

    def __init__(self) -> None:
        self.statements: list[tuple[str, Any]] = []

    @contextlib.contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def execute(self, query: str, params: Any = None) -> None:
        self.statements.append((query, params))


class Queue:
    """Stands in for `runs.claim_next` and `runs.end`."""

    def __init__(self, *sources: runs.Source) -> None:
        self.waiting = [
            runs.Run(
                uuid.uuid4(), source, "running", "0", DAY, None, None,
                datetime.datetime.now(datetime.UTC),
            )
            for source in sources
        ]  # fmt: skip
        self.ended: list[tuple[str, dict[str, Any]]] = []

    def claim_next(self, connection: object) -> runs.Run | None:
        return self.waiting.pop(0) if self.waiting else None

    def end(
        self, connection: object, run_id: uuid.UUID, status: str, results: Any
    ) -> None:
        json.dumps(results, allow_nan=False)  # as the real one requires
        self.ended.append((status, results))


@pytest.fixture
def queue(monkeypatch: pytest.MonkeyPatch) -> Any:
    def make(*sources: runs.Source) -> Queue:
        fake = Queue(*sources)
        monkeypatch.setattr(runs, "claim_next", fake.claim_next)
        monkeypatch.setattr(runs, "end", fake.end)
        return fake

    return make


def backup(name: str = "c.mbz", upload: str = "u1.mbz") -> runs.Source:
    return runs.Source("mbz", name, upload)


def test_a_queued_backup_is_checked_stored_and_deleted(
    tmp_path: Path, queue: Any
) -> None:
    write(tmp_path / "u1.mbz", course_files())
    fake = queue(backup("My course.mbz"))
    assert worker.process_next(Connection(), tmp_path) is True  # type: ignore[arg-type]
    [(status, report)] = fake.ended
    assert status == "succeeded"
    assert report["input"] == {
        "kind": "mbz",
        "name": "My course",
        "run_date": "2026-12-12",
    }
    assert not (tmp_path / "u1.mbz").exists()


def test_an_unreadable_upload_fails_with_the_reason_and_is_deleted(
    tmp_path: Path, queue: Any
) -> None:
    (tmp_path / "u1.mbz").write_bytes(b"junk")
    fake = queue(backup())
    worker.process_next(Connection(), tmp_path)  # type: ignore[arg-type]
    assert fake.ended == [("failed", {"error": messages.BACKUP_UNREADABLE})]
    assert not (tmp_path / "u1.mbz").exists()


@pytest.mark.parametrize("source", [backup(), runs.Source("mbz", "c.mbz", None)])
def test_a_missing_upload_fails(
    tmp_path: Path, queue: Any, source: runs.Source
) -> None:
    fake = queue(source)
    worker.process_next(Connection(), tmp_path)  # type: ignore[arg-type]
    assert fake.ended == [("failed", {"error": messages.WORKER_NO_UPLOAD})]


def test_a_link_in_the_upload_folder_is_never_followed(
    tmp_path: Path, queue: Any
) -> None:
    outside = write(tmp_path / "outside.mbz", course_files())
    folder = tmp_path / "uploads"
    folder.mkdir()
    try:
        (folder / "u1.mbz").symlink_to(outside)
    except OSError:  # Windows without the right to make links
        pytest.skip("links cannot be made here")
    fake = queue(backup())
    worker.process_next(Connection(), folder)  # type: ignore[arg-type]
    assert fake.ended[0][0] == "failed"
    assert outside.exists() and not (folder / "u1.mbz").is_symlink()


def test_a_package_run_says_it_is_not_built(tmp_path: Path, queue: Any) -> None:
    fake = queue(runs.Source("package", "course.zip", "u1.zip"))
    worker.process_next(Connection(), tmp_path)  # type: ignore[arg-type]
    assert fake.ended == [("failed", {"error": messages.WORKER_NO_PACKAGES})]


def test_an_unexpected_error_fails_the_run_and_the_worker_goes_on(
    tmp_path: Path,
    queue: Any,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for name in ("u1.mbz", "u2.mbz"):
        write(tmp_path / name, course_files())
    fake = queue(backup(), backup("secret name.mbz", "u2.mbz"))

    def boom(*args: object, **kwargs: object) -> None:
        raise KeyError("course content")

    monkeypatch.setattr(worker, "check_backup", boom)
    done = worker.serve(Connection(), tmp_path, once=True, stop=threading.Event())  # type: ignore[arg-type]
    assert done == 2
    assert [status for status, _ in fake.ended] == ["failed", "failed"]
    logged = capsys.readouterr().out
    assert (
        "KeyError" in logged
        and "course content" not in logged
        and "secret" not in logged
    )


def test_a_stop_request_ends_the_loop(tmp_path: Path, queue: Any) -> None:
    fake = queue(backup())
    stop = threading.Event()
    stop.set()
    assert worker.serve(Connection(), tmp_path, once=False, stop=stop) == 0  # type: ignore[arg-type]
    assert len(fake.waiting) == 1


def test_dry_run_needs_no_setting(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("CHECKER_DATABASE_URL", raising=False)
    assert worker.main(["--dry-run"]) == 0
    assert capsys.readouterr().out.startswith("Dry run:")


@pytest.mark.parametrize("missing", ["CHECKER_DATABASE_URL", "CHECKER_UPLOAD_DIR"])
def test_a_missing_setting_is_exit_2(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    missing: str,
) -> None:
    monkeypatch.setenv("CHECKER_DATABASE_URL", "postgresql://u:pw@nowhere.invalid/db")
    monkeypatch.setenv("CHECKER_UPLOAD_DIR", str(tmp_path))
    monkeypatch.delenv(missing)
    assert worker.main(["--check"]) == 2
    assert missing in capsys.readouterr().err


def test_a_database_failure_never_prints_the_address(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(
        "CHECKER_DATABASE_URL", "postgresql://u:pw@nowhere.invalid/db?connect_timeout=1"
    )
    monkeypatch.setenv("CHECKER_UPLOAD_DIR", str(tmp_path))
    assert worker.main(["--check"]) == 2
    err = capsys.readouterr().err
    assert "OperationalError" in err
    assert "nowhere" not in err and "pw" not in err


def test_a_report_the_database_refuses_ends_the_run_as_failed(
    tmp_path: Path, queue: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(tmp_path / "u1.mbz", course_files())
    fake = queue(backup())

    def refusing(
        connection: object, run_id: uuid.UUID, status: str, results: Any
    ) -> None:
        if status == "succeeded":
            raise psycopg.DataError("unsupported Unicode escape sequence")
        fake.end(connection, run_id, status, results)

    monkeypatch.setattr(runs, "end", refusing)
    assert worker.process_next(Connection(), tmp_path) is True  # type: ignore[arg-type]
    assert fake.ended == [("failed", {"error": messages.WORKER_UNEXPECTED})]
    assert not (tmp_path / "u1.mbz").exists()


@needs_database
def test_a_queued_run_goes_through_the_real_table(
    db: Any,  # noqa: F811 - the fixture imported above
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    owner = runs.Owner(iss="https://moodle.invalid", context_id="7", sub="mentor-1")

    def stored(run_id: uuid.UUID) -> runs.Run | None:
        return runs.get_for_course(
            db, run_id, iss=owner.iss, context_id=owner.context_id
        )

    write(tmp_path / "u1.mbz", course_files())
    first = runs.create(db, backup(), DAY, owner)
    assert worker.process_next(db, tmp_path) is True
    done = stored(first)
    assert done is not None and done.status == "succeeded"
    assert done.results is not None and done.results["input"]["kind"] == "mbz"

    # PostgreSQL cannot hold a NUL character in JSON: the run must still end.
    write(tmp_path / "u2.mbz", course_files())
    second = runs.create(db, backup(upload="u2.mbz"), DAY, owner)
    monkeypatch.setattr(worker, "to_json", lambda report: {"title": "a\x00b"})
    assert worker.process_next(db, tmp_path) is True
    refused = stored(second)
    assert refused is not None and refused.status == "failed"
    assert refused.results == {"error": messages.WORKER_UNEXPECTED}
    assert worker.process_next(db, tmp_path) is False
    # One entry per run: the refused report's transaction left none behind.
    audited = db.execute(
        "SELECT object_ids->>'run_id' FROM shared.audit_log WHERE action = 'run.end'"
    ).fetchall()
    assert sorted(row[0] for row in audited) == sorted([str(first), str(second)])


@pytest.mark.parametrize("owner", [None, runs.Owner("https://lms.invalid", "42", "7")])
def test_the_end_of_a_run_is_audited_as_the_worker(
    tmp_path: Path, queue: Any, owner: runs.Owner | None
) -> None:
    fake = queue(backup())
    fake.waiting = [dataclasses.replace(run, owner=owner) for run in fake.waiting]
    connection = Connection()
    worker.process_next(connection, tmp_path)  # type: ignore[arg-type]
    [(query, params)] = connection.statements
    assert "shared.audit_log" in query
    assert "system:checker-worker" in str(params) and "run.end" in str(params)
    assert ("https://lms.invalid" in str(params)) is (owner is not None)


@pytest.mark.parametrize(
    "extra", [["--token=s3cretvalue"], ["s3cretvalue"], ["--once=s3cretvalue"]]
)
def test_a_wrong_argument_is_refused_without_its_value(
    extra: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as stopped:
        worker.main(extra)
    assert stopped.value.code == 2
    shown = capsys.readouterr()
    assert shown.out == "" and "s3cretvalue" not in shown.err
    assert messages.WORKER_ARGUMENTS in shown.err
