"""OPS-01: one `docker compose up` starts the Video services, with their health checks."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]


def services() -> dict[str, dict[str, object]]:
    data = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    return dict(data["services"])


def test_compose_has_a_video_web_and_a_video_worker_service() -> None:
    found = services()
    assert "video-web" in found
    assert "video-worker" in found


def test_both_services_have_a_health_check() -> None:
    found = services()
    for name in ("video-web", "video-worker"):
        assert "healthcheck" in found[name], name


def test_only_the_web_service_publishes_a_port_and_only_on_localhost() -> None:
    found = services()
    assert "ports" not in found["video-worker"]
    ports = found["video-web"]["ports"]
    assert isinstance(ports, list) and ports
    assert all(str(p).startswith("127.0.0.1:") for p in ports)


def test_the_host_port_default_does_not_collide_with_studio() -> None:
    # Studio (#296) takes host port 8000; the port inside the container stays 8000.
    ports = services()["video-web"]["ports"]
    assert ports == ["127.0.0.1:${VIDEO_WEB_PORT:-8010}:8000"]


def test_no_secret_value_is_written_into_the_compose_file() -> None:
    # A variable reference such as ${BBB_SECRET:-} is fine; a value written after the name is not.
    text = (REPO / "compose.yaml").read_text(encoding="utf-8")
    for line in text.splitlines():
        upper = line.upper().replace("VIDEO_", "")
        if not any(word in upper for word in ("SECRET", "PASSWORD", "TOKEN")):
            continue
        value = line.split(":", 1)[1].strip() if ":" in line else ""
        assert value in ("", "|", ">") or value.startswith("${"), line
