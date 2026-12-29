"""FR-G-02: the reaper removes only old, labelled leftovers; `--check` fails closed (faked Engine)."""

from __future__ import annotations

import io
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest.importorskip("docker")

from docker.errors import APIError, DockerException  # noqa: E402

from requests.exceptions import ReadTimeout  # noqa: E402
from grading.sandbox import check, reaper, volumes  # noqa: E402
from grading.sandbox.__main__ import main  # noqa: E402

OLD, NEW = "2020-01-01T00:00:00.123456789Z", datetime.now(UTC).isoformat()


class Thing:
    def __init__(self, name: str, created: str, mounts: tuple[str, ...] = ()) -> None:
        self.name, self.removed, self.stuck = name, False, False
        self.attrs = {
            "Created": created,
            "CreatedAt": created,
            "Mounts": [{"Name": m} for m in mounts],
        }

    def remove(self, force: bool = False) -> None:
        if self.stuck:
            raise APIError("busy")
        self.removed = True


def _engine(containers: list[Thing], volumes: list[Thing]) -> Any:
    filters: list[object] = []

    def listed(things: list[Thing]) -> Any:
        def get(**options: object) -> list[Thing]:
            filters.append(options["filters"])
            return things

        return SimpleNamespace(list=get)

    return SimpleNamespace(
        containers=listed(containers),
        volumes=listed(volumes),
        ping=lambda: True,
        filters=filters,
    )


def _run(engine: Any, *argv: str, **env: str) -> tuple[int, str]:
    out = io.StringIO()
    code = main(argv, environ=env, connect=lambda: engine, out=out)
    return code, out.getvalue()


def _leftovers() -> tuple[Any, dict[str, Thing]]:
    things = {
        "old": Thing("old", OLD, ("old-volume",)),
        "live": Thing("live", NEW, ("live-volume",)),
        "old-volume": Thing("old-volume", OLD),
        "live-volume": Thing("live-volume", OLD),  # old, but in use
        "new-volume": Thing("new-volume", NEW),
    }
    engine = _engine(
        [things["old"], things["live"]],
        [things["old-volume"], things["live-volume"], things["new-volume"]],
    )
    return engine, things


HELPER = {"GRADING_SANDBOX_VOLUME_HELPER": "helper"}


@pytest.fixture
def no_old_folders(monkeypatch: pytest.MonkeyPatch) -> None:
    def run(argv: list[str]) -> str:
        return ""

    monkeypatch.setattr(volumes.HelperVolumes.__init__, "__defaults__", (512, run))


def test_only_old_unused_labelled_things_are_removed(no_old_folders: None) -> None:
    engine, things = _leftovers()
    code, out = _run(engine, **HELPER)
    assert code == 0 and out.count("removed") == 2
    assert {n for n, t in things.items() if t.removed} == {"old", "old-volume"}
    assert engine.filters == [{"label": "learnops.sandbox=1"}] * 2


def test_dry_run_removes_nothing(no_old_folders: None) -> None:
    engine, things = _leftovers()
    code, out = _run(engine, "--dry-run", **HELPER)
    assert code == 0 and out.count("would remove") == 2
    assert not any(t.removed for t in things.values())


def test_something_that_stays_is_reported() -> None:
    engine, things = _leftovers()
    things["old"].stuck = True
    code, out = _run(engine)
    assert code == 1 and "could not remove container old" in out


@pytest.mark.parametrize(
    ("argv", "env"),
    [
        (("--dry-run", "--check"), {}),
        ((), {"GRADING_SANDBOX_REAPER_GRACE_S": "soon"}),
        (("--check",), {}),  # no digest list
    ],
)
def test_wrong_use_stops_before_docker(
    argv: tuple[str, ...], env: dict[str, str]
) -> None:
    out = io.StringIO()
    assert (
        main(argv, environ=env, connect=lambda: pytest.fail("connected"), out=out) == 2
    )


def test_no_docker_is_said_plainly() -> None:
    def refuse() -> Any:
        raise DockerException("down")

    out = io.StringIO()
    assert main((), environ={}, connect=refuse, out=out) == 2
    assert "Docker cannot be reached" in out.getvalue()


def _check(tmp_path: Path, listed: str, run: Any) -> tuple[int, str]:
    path = tmp_path / "digests.txt"
    path.write_text(listed, encoding="utf-8")
    engine = SimpleNamespace(
        ping=lambda: True,
        images=SimpleNamespace(get=lambda _: None),
        containers=SimpleNamespace(run=run),
    )
    return _run(engine, "--check", GRADING_SANDBOX_IMAGE_DIGESTS=str(path))


BOTH = "".join(f"{name} sha256:{'a' * 64}\n" for name in check.IMAGE_NAMES)


class Probe:
    """A probe container that ended with `status`, or never ends when that is None."""

    def __init__(self, status: int | None, **options: Any) -> None:
        self.status, self.options, self.removed = status, options, False

    def wait(self, timeout: float) -> dict[str, int]:
        if self.status is None:
            raise ReadTimeout("still running")
        return {"StatusCode": self.status}

    def remove(self, force: bool = False) -> None:
        self.removed = True


def _probes(status: int | None) -> tuple[list[Probe], Any]:
    made: list[Probe] = []

    def run(*_: object, **options: Any) -> Probe:
        made.append(Probe(status, **options))
        return made[-1]

    return made, run


def test_check_passes_only_when_every_probe_is_blocked(tmp_path: Path) -> None:
    made, run = _probes(0)
    code, out = _check(tmp_path, BOTH, run)
    assert code == 0 and "FAIL" not in out and "not checked" in out
    assert all(
        p.removed and p.options["labels"] == {"learnops.sandbox": "1"} for p in made
    )


@pytest.mark.parametrize("status", [1, None])
def test_a_probe_that_connects_or_never_ends_fails_the_check(
    tmp_path: Path, status: int | None
) -> None:
    made, run = _probes(status)
    code, out = _check(tmp_path, BOTH, run)
    assert code == 1 and "FAIL  grading-clone: cannot connect" in out
    assert made and all(p.removed for p in made)


def test_an_image_that_is_not_listed_fails_the_check(tmp_path: Path) -> None:
    code, out = _check(tmp_path, "# nothing\n", lambda *_, **__: pytest.fail("ran"))
    assert code == 1 and "FAIL  network probes ran" in out


def test_the_images_it_looks_for_are_named_as_the_approved_list_names_them() -> None:
    listed = check.listed_images(
        Path(__file__).parents[1] / "sandbox-images" / "digests.txt"
    )
    # An image's entry may not be merged yet, so compare the naming, not the presence.
    assert all(":" in name for name in listed)
    assert all(name.endswith(":latest") for name in check.IMAGE_NAMES)
    assert {name for name in listed if name.startswith("learnops-")} <= set(
        check.IMAGE_NAMES
    )


@pytest.mark.parametrize("deleted", [True, False])
def test_a_job_volume_is_deleted_through_the_helper(deleted: bool) -> None:
    volume = Thing("sbx-work-j", OLD)
    volume.attrs["Labels"] = {"learnops.sandbox.job": "j"}
    asked: list[str] = []

    def delete_work(job: str) -> bool:
        asked.append(job)
        return deleted

    (one,) = reaper.expired(_engine([], [volume]), 1, 2e9, delete_work)
    assert reaper.remove(one) is deleted
    assert asked == ["j"] and not volume.removed


@pytest.mark.parametrize("dry_run", [True, False])
def test_old_folders_docker_no_longer_knows_are_pruned(
    monkeypatch: pytest.MonkeyPatch, dry_run: bool
) -> None:
    asked: list[list[str]] = []

    def run(argv: list[str]) -> str:
        asked.append(list(argv))
        return ("would delete " if dry_run else "deleted ") + "job-1"

    monkeypatch.setattr(volumes.HelperVolumes.__init__, "__defaults__", (512, run))
    argv = ["--dry-run"] if dry_run else []
    code, said = _run(_engine([], []), *argv, GRADING_SANDBOX_VOLUME_HELPER="helper")
    assert code == 0 and "work folder job-1" in said and "Nothing" not in said
    assert asked == [["helper", *argv, "prune", "--older-than", "720"]]


def test_a_folder_the_helper_could_not_delete_is_reported_and_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    left = ["job-2"]
    fails = [True, False]  # the helper fails once, then works

    def run(argv: list[str]) -> str:
        if fails.pop(0):
            raise subprocess.CalledProcessError(1, argv, output="")
        return f"deleted {left.pop()}"

    monkeypatch.setattr(volumes.HelperVolumes.__init__, "__defaults__", (512, run))
    helper = {"GRADING_SANDBOX_VOLUME_HELPER": "helper"}
    code, said = _run(_engine([], []), **helper)
    assert code == 1 and "could not remove every old work folder" in said
    assert left == ["job-2"]
    code, said = _run(_engine([], []), **helper)
    assert code == 0 and "removed work folder job-2" in said and not left


@pytest.mark.parametrize("argv", [(), ("--dry-run",)])
def test_without_the_helper_the_host_is_not_reported_clean(
    argv: tuple[str, ...],
) -> None:
    code, said = _run(_engine([], []), *argv)
    assert code == 1 and "work folders not checked" in said
    assert "Nothing to remove" not in said


def test_a_container_that_vanishes_while_listed_is_not_an_error() -> None:
    seen: dict[str, object] = {}

    def listed(**options: object) -> list[Thing]:
        seen.update(options)
        return []

    engine = _engine([], [])
    engine.containers = SimpleNamespace(list=listed)
    assert list(reaper.expired(engine, 1, 2e9)) == []
    assert seen["ignore_removed"] is True
