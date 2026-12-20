"""OPS-03: a worker container is healthy only while its own heartbeat is recent; nothing else is touched."""

import io
from typing import Any

from grading import worker_health

URL = "postgresql://grading_app:x@db:5432/learnops"


class FakeConnection:
    def __init__(
        self, row: object, calls: list[tuple[str, tuple[object, ...]]]
    ) -> None:
        self._row, self._calls = row, calls

    def __enter__(self) -> "FakeConnection":
        return self

    def __exit__(self, *_: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[object, ...]) -> "FakeConnection":
        self._calls.append((sql, params))
        return self

    def fetchone(self) -> object:
        return self._row


def run(
    argv: list[str], row: object = (1,), env: dict[str, str] | None = None
) -> tuple[int, str, list[Any]]:
    calls: list[tuple[str, tuple[object, ...]]] = []
    out = io.StringIO()
    code = worker_health.main(
        argv,
        env={"GRADING_DATABASE_URL": URL} if env is None else env,
        connect=lambda url: FakeConnection(row, calls),
        host="grading-worker-fetch-1",
        out=out,
    )
    return code, out.getvalue(), calls


def test_a_recent_heartbeat_of_this_host_and_kind_is_healthy() -> None:
    code, text, calls = run(["fetch"])
    assert code == 0 and text.startswith("ok:")
    ((sql, params),) = calls
    assert sql.lstrip().startswith("SELECT")
    assert params == ("fetch", "grading-worker-fetch-1", 120)


def test_no_recent_heartbeat_is_unhealthy() -> None:
    code, text, _ = run(["write"], row=None)
    assert code == 1 and "no write heartbeat" in text


def test_an_unknown_kind_or_none_is_unhealthy_without_a_database_call() -> None:
    for argv in ([], ["fetch", "write"], ["retention"]):
        code, text, calls = run(argv)
        assert code == 1 and calls == [] and "unhealthy" in text


def test_no_database_setting_is_unhealthy() -> None:
    code, text, calls = run(["fetch"], env={"GRADING_DATABASE_URL": "  "})
    assert code == 1 and calls == [] and "GRADING_DATABASE_URL" in text


def test_a_database_error_shows_its_class_and_never_its_text() -> None:
    def refuse(url: str) -> Any:
        raise OSError(f"could not connect to {url}")

    out = io.StringIO()
    code = worker_health.main(
        ["draft"], env={"GRADING_DATABASE_URL": URL}, connect=refuse, host="h", out=out
    )
    assert code == 1
    assert "OSError" in out.getvalue()
    assert "grading_app" not in out.getvalue() and "db:5432" not in out.getvalue()


def test_the_connection_is_read_only_and_short() -> None:
    import inspect

    source = inspect.getsource(worker_health.connect_read_only)
    assert "default_transaction_read_only=on" in source
    assert "connect_timeout=TIMEOUT_S" in source
