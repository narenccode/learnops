"""FR-V-15 (part), OPS-01: retention runs on a timer as its own Compose service, off by default."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]


def compose() -> dict[str, dict[str, object]]:
    data = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    return dict(data["services"])


def retention() -> dict[str, object]:
    return compose()["video-retention"]


def test_it_applies_on_a_timer_and_never_removes_lessons() -> None:
    command = retention()["command"]
    assert command == ["python", "-m", "video.retention", "--watch", "--apply"]
    assert "--lessons" not in command  # removing a lesson asks for a typed yes, by hand
    assert retention()["build"] == compose()["video-worker"]["build"]


def test_it_is_off_unless_the_retention_profile_is_asked_for() -> None:
    assert retention()["profiles"] == ["retention"]


def test_a_wrong_setting_stops_it_after_five_tries_not_in_a_loop() -> None:
    assert retention()["restart"] == "on-failure:5"


def test_it_publishes_no_port_and_has_no_network_of_its_own() -> None:
    service = retention()
    assert "ports" not in service and "networks" not in service


def test_the_settings_have_the_documented_defaults() -> None:
    environment = retention()["environment"]
    assert isinstance(environment, dict)
    assert environment["RETENTION_RAW_DAYS"] == "${RETENTION_RAW_DAYS:-30}"
    assert environment["RETENTION_INTERVAL_HOURS"] == "${RETENTION_INTERVAL_HOURS:-24}"
    assert environment["VIDEO_DATABASE_URL"] == "${VIDEO_DATABASE_URL:-}"
    assert (
        "VIDEO_LESSON_MAX_AGE_DAYS" not in environment
    )  # not passed: lessons are never timed out here


def test_it_uses_the_same_media_folder_as_the_other_video_services() -> None:
    service = retention()
    environment = service["environment"]
    assert isinstance(environment, dict)
    assert environment["MEDIA_ROOT"] == "/srv/learnops-media"
    assert service["volumes"] == ["${VIDEO_MEDIA_DIR:-./media}:/srv/learnops-media"]


def test_it_does_not_run_as_root_and_gets_time_to_finish_a_pass() -> None:
    service = retention()
    assert service["user"] == "${VIDEO_UID:-1000}:${VIDEO_GID:-1000}"
    assert service["stop_grace_period"] == "30s"
