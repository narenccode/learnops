"""OPS-01: `python -m video.smoke`, the Video smoke test for the integration harness (design section 6).

Every test uses a fake service: NOT VERIFIED against the real service or the lab."""

import json
from collections.abc import Callable
from pathlib import Path

import pytest
from fake_service import FOLDER, LESSON, FakeService, metadata
from lti.gateway.csrf import CSRF_HEADER, csrf_token
from video.smoke import cli

SESSION = "s3cret-session-token-value"
BASE = "https://lab-host.example:8443"


def video(tmp_path: Path) -> Path:
    path = tmp_path / "lecture.mp4"
    path.write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 1000)
    return path


def env(tmp_path: Path, **extra: str) -> dict[str, str]:
    return {
        "VIDEO_SMOKE_BASE_URL": BASE,
        "VIDEO_SMOKE_SESSION": SESSION,
        "VIDEO_SMOKE_VIDEO": str(video(tmp_path)),
        "VIDEO_DATABASE_URL": "postgresql://unused",
        **extra,
    }


class Removals:
    def __init__(self, service: FakeService, ok: bool = True) -> None:
        self.service, self.ok, self.folders = service, ok, []

    def __call__(self, folder: str) -> bool:
        self.folders.append(folder)
        self.service.removed = self.ok
        return self.ok


def run(
    tmp_path: Path,
    service: FakeService,
    capsys: pytest.CaptureFixture[str],
    argv: list[str] | None = None,
    removals: Removals | None = None,
    sleep: Callable[[float], None] | None = None,
    now: Callable[[], float] | None = None,
    **extra: str,
) -> tuple[int, dict[str, object], Removals, str]:
    removals = removals or Removals(service)
    clock = iter(range(0, 100000, 1))
    code = cli.main(
        argv or [],
        env=env(tmp_path, **extra),
        client=service,
        remove=removals,
        sleep=sleep or (lambda _s: None),
        now=now or (lambda: float(next(clock))),
    )
    seen = capsys.readouterr()
    last = seen.out.strip().splitlines()[-1]
    return code, json.loads(last), removals, seen.out + seen.err


def states(result: dict[str, object]) -> dict[str, str]:
    return {s["name"]: s["status"] for s in result["steps"]}  # type: ignore[index]


def test_a_full_run_passes_and_removes_what_it_created(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready")
    code, result, removals, _ = run(
        tmp_path, service, capsys, VIDEO_SMOKE_CAPTIONS="true"
    )
    assert code == 0 and result["status"] == "pass"
    assert set(states(result).values()) == {"pass"}
    assert removals.folders == [FOLDER]


def test_without_the_speech_service_captions_and_what_needs_them_are_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result, removals, _ = run(tmp_path, FakeService("no_speech"), capsys)
    got = states(result)
    assert (
        code == 0 and result["status"] == "pass"
    )  # a step's own not run does not fail the test
    assert got["transcode"] == "pass" and got["status_list"] == "pass"
    for name in ("captions", "chapters", "slides", "lesson_json"):
        assert got[name] == "not run", name
    assert got["cleanup"] == "pass" and removals.folders == [FOLDER]


def test_when_captions_are_expected_the_speech_failure_is_a_failure(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result, _, _ = run(
        tmp_path, FakeService("no_speech"), capsys, VIDEO_SMOKE_CAPTIONS="true"
    )
    assert code == 1 and result["status"] == "fail"
    assert states(result)["captions"] == "fail"


def test_a_failed_transcode_fails_and_the_steps_after_it_are_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result, removals, _ = run(tmp_path, FakeService("transcode_failed"), capsys)
    got = states(result)
    assert code == 1 and result["status"] == "fail"
    assert got["transcode"] == "fail"
    assert got["status_list"] == "not run" and got["lesson_json"] == "not run"
    assert got["cleanup"] == "pass" and removals.folders == [
        FOLDER
    ]  # cleanup is always attempted


def test_an_overall_time_limit_fails_and_still_cleans_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result, removals, _ = run(
        tmp_path, FakeService("stuck"), capsys, VIDEO_SMOKE_TIMEOUT_SECONDS="30"
    )
    assert code == 1 and result["status"] == "fail"
    assert states(result)["transcode"] == "fail"
    assert removals.folders == [FOLDER]


def test_a_service_that_does_not_answer_health_is_a_fail_and_creates_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService(health_down=True)
    code, result, removals, _ = run(tmp_path, service, capsys)
    assert code == 1 and result["status"] == "fail"
    assert states(result)["health"] == "fail"
    assert not [r for r in service.requests if r[0] == "POST"]
    assert removals.folders == []


@pytest.mark.parametrize(
    ("status", "error"),
    [(401, "session_ended"), (403, "not_from_the_page"), (409, "course_not_linked")],
)
def test_a_refused_session_or_setup_means_the_test_could_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], status: int, error: str
) -> None:
    service = FakeService(create_status=status, create_error=error)
    code, result, removals, _ = run(tmp_path, service, capsys)
    assert code == 2 and result["status"] == "not run"
    assert set(states(result).values()) == {
        "not run"
    }  # every step, as the contract says
    assert removals.folders == []


class BusyThenFree(Removals):
    """A lesson whose last job is still retrying: removal is refused for a while, then works."""

    def __init__(self, service: FakeService, refusals: int) -> None:
        super().__init__(service)
        self.refusals = refusals

    def __call__(self, folder: str) -> bool:
        if self.refusals > 0:
            self.refusals -= 1
            self.folders.append(folder)
            return False
        return super().__call__(folder)


def test_cleanup_waits_while_the_lesson_is_still_busy(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Without a speech service the transcribe job keeps retrying for minutes: more than three tries.
    service = FakeService("ready")
    busy = BusyThenFree(service, refusals=12)
    code, result, removals, _ = run(tmp_path, service, capsys, removals=busy)
    assert states(result)["cleanup"] == "pass"
    assert len(removals.folders) == 13


def test_cleanup_gives_up_when_the_lesson_stays_busy_past_the_timeout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready")
    code, result, _, _ = run(
        tmp_path,
        service,
        capsys,
        removals=Removals(service, ok=False),
        VIDEO_SMOKE_TIMEOUT_SECONDS="60",
    )
    assert code == 1 and states(result)["cleanup"] == "fail"


def test_cleanup_makes_no_attempt_after_the_deadline_when_the_poll_is_longer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The poll interval (30 s) is longer than the time left (10 s): the sleep is cut to the time left
    # and no removal starts after the deadline, even one that would have worked.
    service = FakeService("ready")
    t = [0.0]
    sleeps: list[float] = []

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        t[0] += seconds

    busy = BusyThenFree(service, refusals=1)
    code, result, removals, _ = run(
        tmp_path,
        service,
        capsys,
        removals=busy,
        sleep=sleep,
        now=lambda: t[0],
        VIDEO_SMOKE_TIMEOUT_SECONDS="10",
        VIDEO_SMOKE_POLL_SECONDS="30",
    )
    assert states(result)["cleanup"] == "fail"
    assert len(removals.folders) == 1
    assert sleeps[-1] == 10


def test_a_failed_cleanup_is_a_fail(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready")
    code, result, _, _ = run(
        tmp_path,
        service,
        capsys,
        removals=Removals(service, ok=False),
        VIDEO_SMOKE_CAPTIONS="true",
    )
    assert code == 1 and result["status"] == "fail"
    assert states(result)["cleanup"] == "fail"


def test_a_lesson_still_listed_after_removal_is_a_failed_cleanup(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready", still_listed_after_removal=True)
    code, result, _, _ = run(tmp_path, service, capsys, VIDEO_SMOKE_CAPTIONS="true")
    assert code == 1 and states(result)["cleanup"] == "fail"


def test_the_requests_carry_the_session_the_origin_and_the_csrf_token(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready")
    run(tmp_path, service, capsys, VIDEO_SMOKE_CAPTIONS="true")
    writes = [
        r for r in service.requests if r[0] in ("POST", "PATCH") and r[1] != "/health"
    ]
    assert writes
    for _method, _path, headers, _body in writes:
        assert headers["Cookie"] == f"__Host-learnops-session={SESSION}"
        assert headers["Origin"] == BASE
        assert headers[CSRF_HEADER] == csrf_token(SESSION)


def test_the_upload_names_the_lesson_and_follows_only_the_path_of_the_location(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService("ready")
    run(tmp_path, service, capsys, VIDEO_SMOKE_CAPTIONS="true")
    create = next(r for r in service.requests if r[0] == "POST" and r[1] == "/uploads/")
    meta = metadata(create[2]["Upload-Metadata"])
    assert (
        meta["lesson"] == LESSON
        and meta["role"] == "main"
        and meta["filename"].endswith(".mp4")
    )
    assert create[2]["Tus-Resumable"] == "1.0.0"
    patch = next(r for r in service.requests if r[0] == "PATCH")
    assert (
        patch[1] == service.location
    )  # the host in the Location header was not followed
    assert service.received == service.length


def test_the_last_line_is_one_json_object_with_no_address_token_or_path(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, result, _, text = run(tmp_path, FakeService("no_speech"), capsys)
    assert code == 0
    assert set(result) == {"status", "steps"}
    for step in result["steps"]:  # type: ignore[attr-defined]
        assert set(step) == {"name", "status", "detail"}
    for secret in (
        SESSION,
        "lab-host.example",
        FOLDER,
        LESSON,
        str(tmp_path),
        "lecture.mp4",
    ):
        assert secret not in text, secret


@pytest.mark.parametrize(
    "missing",
    [
        "VIDEO_SMOKE_BASE_URL",
        "VIDEO_SMOKE_SESSION",
        "VIDEO_SMOKE_VIDEO",
        "VIDEO_DATABASE_URL",
    ],
)
def test_a_missing_setting_is_exit_2_and_not_run_and_changes_nothing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], missing: str
) -> None:
    service = FakeService()
    settings = env(tmp_path)
    del settings[missing]
    code = cli.main(
        [],
        env=settings,
        client=service,
        remove=Removals(service),
        sleep=lambda _s: None,
    )
    seen = capsys.readouterr()
    result = json.loads(seen.out.strip().splitlines()[-1])
    assert code == 2 and result["status"] == "not run"
    assert missing in seen.err
    assert SESSION not in seen.out + seen.err
    assert service.requests == []


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("VIDEO_SMOKE_BASE_URL", "ftp://x.example"),
        ("VIDEO_SMOKE_BASE_URL", "http://tools.example:8443"),
        ("VIDEO_SMOKE_BASE_URL", "http://127.0.0.1.example"),
        ("VIDEO_SMOKE_BASE_URL", "http://localhost.example:8000"),
        ("VIDEO_SMOKE_BASE_URL", "not a url"),
        ("VIDEO_SMOKE_BASE_URL", "https://tools.example/video?x=1"),
        ("VIDEO_SMOKE_BASE_URL", "https://tools.example/video#x"),
        ("VIDEO_SMOKE_TIMEOUT_SECONDS", "0"),
        ("VIDEO_SMOKE_TIMEOUT_SECONDS", "x"),
        ("VIDEO_SMOKE_CAPTIONS", "maybe"),
        ("VIDEO_SMOKE_VIDEO", "/no/such/file.mp4"),
    ],
)
def test_a_bad_setting_is_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], name: str, value: str
) -> None:
    service = FakeService()
    settings = env(tmp_path)
    settings[name] = value
    code = cli.main(
        [],
        env=settings,
        client=service,
        remove=Removals(service),
        sleep=lambda _s: None,
    )
    seen = capsys.readouterr()
    assert code == 2 and name in seen.err
    assert service.requests == []


@pytest.mark.parametrize("flag", ["--check", "--dry-run"])
def test_check_and_dry_run_run_no_step_and_say_not_run(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], flag: str
) -> None:
    service = FakeService()
    code, result, removals, _ = run(tmp_path, service, capsys, argv=[flag])
    assert code == 0 and result["status"] == "not run"
    assert set(states(result).values()) == {"not run"}
    assert service.requests == [] and removals.folders == []


def test_help_and_unknown_options_do_not_start_anything(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService()
    code = cli.main(
        ["--session", "zq7secret"],
        env=env(tmp_path),
        client=service,
        remove=Removals(service),
    )
    assert code == 2 and service.requests == []
    seen = capsys.readouterr()
    assert "zq7secret" not in seen.out + seen.err  # the argument's text is not repeated
    assert json.loads(seen.out.strip().splitlines()[-1])["status"] == "not run"


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8000",
        "http://127.0.0.1:8000",
        "http://[::1]:8000",
        "https://tools.example",
    ],
)
def test_https_is_required_except_for_this_computer(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], url: str
) -> None:
    code, result, _, _ = run(
        tmp_path,
        FakeService("ready"),
        capsys,
        VIDEO_SMOKE_BASE_URL=url,
        VIDEO_SMOKE_CAPTIONS="true",
    )
    assert code == 0 and result["status"] == "pass"


@pytest.mark.parametrize("breaks", ["network", "error"])
def test_a_cleanup_that_cannot_be_checked_is_not_a_pass(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], breaks: str
) -> None:
    service = FakeService("ready", list_breaks_after_removal=breaks)
    code, result, removals, _ = run(
        tmp_path, service, capsys, VIDEO_SMOKE_CAPTIONS="true"
    )
    assert code == 1 and result["status"] == "fail"
    assert states(result)["cleanup"] == "fail"
    assert removals.folders == [FOLDER]


def test_a_path_prefix_in_the_base_address_is_kept_and_the_origin_has_no_path(
    tmp_path: Path,
) -> None:
    from video.smoke.settings import SmokeSettings

    plain = SmokeSettings.from_env(env(tmp_path))
    assert (plain.base_url, plain.origin, plain.prefix) == (BASE, BASE, "")
    prefixed = SmokeSettings.from_env(
        env(tmp_path, VIDEO_SMOKE_BASE_URL=BASE + "/video/")
    )
    assert prefixed.base_url == BASE + "/video"  # every request goes under the prefix
    assert prefixed.origin == BASE  # the Origin header is scheme and host only
    assert prefixed.prefix == "/video"


def test_behind_a_prefix_the_upload_follows_the_location_without_the_prefix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The client adds the prefix to every path itself, so the Location's own prefix must be taken off:
    # otherwise the PATCH would go to /video/video/uploads/... .
    service = FakeService("ready")
    service.prefix = "/video"
    code, result, _removals, _out = run(
        tmp_path,
        service,
        capsys,
        VIDEO_SMOKE_CAPTIONS="true",
        VIDEO_SMOKE_BASE_URL=BASE + "/video",
    )
    assert code == 0 and result["status"] == "pass"
    patch = next(r for r in service.requests if r[0] == "PATCH")
    assert patch[1] == service.location
    assert service.received == service.length
    writes = [r for r in service.requests if r[0] in ("POST", "PATCH")]
    assert all(r[2]["Origin"] == BASE for r in writes)


def test_a_location_outside_the_prefix_fails_the_upload(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    service = FakeService(
        "ready"
    )  # answers /uploads/..., but the test runs under /video
    code, result, _removals, _out = run(
        tmp_path, service, capsys, VIDEO_SMOKE_BASE_URL=BASE + "/video"
    )
    assert code == 1 and states(result)["upload"] == "fail"
