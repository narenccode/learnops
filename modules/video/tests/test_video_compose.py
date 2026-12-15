"""OPS-01: one `docker compose up` starts the Video services, with their health checks."""

import re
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


def secret_line_is_clean(line: str) -> bool:
    """A line that names a secret may only pass a variable through: `${NAME}` or `${NAME:-}`.

    A default after `:-` (`${NAME:-hunter2}`) is a written value, so it is refused.
    """
    upper = line.upper().replace("VIDEO_", "")
    if not any(word in upper for word in ("SECRET", "PASSWORD", "TOKEN")):
        return True
    if line.lstrip().startswith("- ") and "=" in line:  # list form: `- NAME=value`
        value = line.split("=", 1)[1].strip()
    else:
        value = line.split(":", 1)[1].strip() if ":" in line else ""
    return (
        value in ("", "|", ">")
        or re.fullmatch(r"\$\{[A-Z0-9_]+(:-)?\}", value) is not None
    )


def test_no_secret_value_is_written_into_the_compose_file() -> None:
    text = (REPO / "compose.yaml").read_text(encoding="utf-8")
    for line in text.splitlines():
        assert secret_line_is_clean(line), line


def test_the_secret_check_refuses_a_written_default_or_value() -> None:
    assert secret_line_is_clean("      BBB_SECRET: ${BBB_SECRET:-}")
    assert secret_line_is_clean("      BBB_SECRET: ${BBB_SECRET}")
    assert not secret_line_is_clean(
        "      MEDIA_S3_SECRET_KEY: ${MEDIA_S3_SECRET_KEY:-hunter2}"
    )
    assert not secret_line_is_clean("      BBB_SECRET: hunter2")
    assert not secret_line_is_clean("      BBB_SECRET: ${BBB_SECRET:-}hunter2")
    assert not secret_line_is_clean("      - MEDIA_S3_SECRET_KEY=hunter2")
    assert not secret_line_is_clean(
        "      - MEDIA_S3_SECRET_KEY=${MEDIA_S3_SECRET_KEY:-x}"
    )
    assert secret_line_is_clean("      - MEDIA_S3_SECRET_KEY=${MEDIA_S3_SECRET_KEY:-}")


def test_the_upload_server_is_pinned_and_only_the_proxy_can_reach_it() -> None:
    tusd = services()["video-tusd"]
    assert str(tusd["image"]).startswith(
        "tusproject/tusd:v"
    )  # a pinned version, never latest
    ports = tusd["ports"]
    assert isinstance(ports, list) and all(
        str(p).startswith("127.0.0.1:") for p in ports
    )


def test_the_hook_service_has_no_ports_and_tusd_waits_for_it() -> None:
    found = services()
    assert "ports" not in found["video-upload-hooks"]
    assert "healthcheck" in found["video-upload-hooks"]
    assert found["video-tusd"]["depends_on"] == ["video-upload-hooks"]


def test_tusd_sends_the_session_and_page_headers_to_the_hooks_and_nothing_else() -> (
    None
):
    command = [str(part) for part in services()["video-tusd"]["command"]]  # type: ignore[attr-defined]
    assert "-hooks-http-forward-headers=Cookie,Origin,X-LearnOps-CSRF" in command
    assert "-behind-proxy" in command
    assert (
        "-disable-download" in command
    )  # tusd serves no file back; a second layer behind the proxy check
