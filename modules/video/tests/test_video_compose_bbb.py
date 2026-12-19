"""FR-V-09, OPS-01, OPS-10: the BigBlueButton poller runs as its own Compose service, off by default."""

import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]


def compose() -> dict[str, dict[str, object]]:
    data = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    return dict(data["services"])


def poller() -> dict[str, object]:
    return compose()["video-bbb-poll"]


def test_the_poller_runs_the_watch_command_in_the_video_image() -> None:
    service = poller()
    assert service["command"] == ["python", "-m", "video.bbb", "--watch"]
    assert service["build"] == compose()["video-worker"]["build"]


def test_it_is_off_unless_the_bbb_profile_is_asked_for() -> None:
    assert poller()["profiles"] == ["bbb"]


def test_it_is_not_restarted_when_the_feature_is_off_and_it_exits() -> None:
    # With FEATURE_BBB_INTAKE=false the command says so and exits 0; "unless-stopped" would loop on it.
    # A wrong setting exits 2: five tries, then it stays stopped and shows "Exited (2)", not a loop.
    assert poller()["restart"] == "on-failure:5"


def test_it_publishes_no_port() -> None:
    assert "ports" not in poller()


def test_the_feature_flag_defaults_to_off_in_the_service() -> None:
    environment = poller()["environment"]
    assert isinstance(environment, dict)
    assert environment["FEATURE_BBB_INTAKE"] == "${FEATURE_BBB_INTAKE:-false}"


def test_the_shared_secret_is_only_passed_through_never_written() -> None:
    environment = poller()["environment"]
    assert isinstance(environment, dict)
    assert environment["BBB_SECRET"] == "${BBB_SECRET:-}"
    assert environment["BBB_URL"] == "${BBB_URL:-}"


def test_it_reads_and_writes_the_same_media_folder_as_the_other_video_services() -> (
    None
):
    service = poller()
    environment = service["environment"]
    assert isinstance(environment, dict)
    assert environment["MEDIA_ROOT"] == "/srv/learnops-media"
    assert service["volumes"] == ["${VIDEO_MEDIA_DIR:-./media}:/srv/learnops-media"]
    assert service["user"] == "${VIDEO_UID:-1000}:${VIDEO_GID:-1000}"


def test_every_variable_it_reads_is_documented_in_env_example() -> None:
    documented = {
        line.split("=", 1)[0].strip()
        for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    used = set(re.findall(r"\$\{([A-Z0-9_]+)", str(poller())))
    assert used - documented == set()


def test_it_has_time_to_stop_between_two_downloads() -> None:
    assert poller()["stop_grace_period"] == "30s"


def test_the_documented_one_off_check_puts_the_profile_before_run() -> None:
    # `--profile` is a top-level docker compose option; after `run` it is an unknown flag.
    for path in ("compose.yaml", "modules/video/README.md"):
        text = (REPO / path).read_text(encoding="utf-8")
        assert "run --rm --profile" not in text, path
    readme = (REPO / "modules/video/README.md").read_text(encoding="utf-8")
    assert (
        "docker compose --profile bbb run --rm video-bbb-poll python -m video.bbb --check"
        in readme
    )


def test_the_lab_add_on_only_touches_the_poller_and_requires_its_values() -> None:
    text = (REPO / "modules/video/compose.lab-ca.yaml").read_text(encoding="utf-8")
    data = yaml.safe_load(text)
    assert list(data["services"]) == ["video-bbb-poll"]
    service = data["services"]["video-bbb-poll"]
    assert service["environment"] == {"SSL_CERT_FILE": "/lab-ca.crt"}
    assert service["volumes"][0].endswith(":/lab-ca.crt:ro")
    # Each value must be set in .env: compose stops with a message instead of mounting nothing.
    assert text.count(":?") == 3
