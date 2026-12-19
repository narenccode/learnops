"""FR-V-04, OPS-01, OPS-10, SEC (decision 0031): the lab speech service is off by default, has no published
port, sits on an internal network only the Video worker shares, and carries the caps of gate 1."""

from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]


def document() -> dict[str, object]:
    return dict(yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8")))


def services() -> dict[str, dict[str, object]]:
    return dict(document()["services"])  # type: ignore[arg-type]


def speech() -> dict[str, object]:
    return services()["video-speech"]


def test_it_is_off_unless_the_speech_profile_is_asked_for() -> None:
    assert speech()["profiles"] == ["speech"]


def test_it_publishes_no_port_and_does_not_use_the_host_network() -> None:
    service = speech()
    assert "ports" not in service
    assert service.get("network_mode") is None


def test_it_is_on_exactly_one_internal_network_and_only_the_worker_shares_it() -> None:
    assert speech()["networks"] == ["video-speech"]
    networks = document()["networks"]
    assert isinstance(networks, dict)
    assert networks["video-speech"] == {"internal": True}
    sharing = [
        name
        for name, service in services().items()
        if "video-speech" in (service.get("networks") or [])
    ]
    assert sorted(sharing) == ["video-speech", "video-worker"]


def test_the_caps_of_gate_one_are_set_and_swap_equals_memory() -> None:
    service = speech()
    assert service["cpus"] == "${VIDEO_SPEECH_CPUS:-4}"
    assert service["mem_limit"] == "${VIDEO_SPEECH_MEM:-3g}"
    assert service["memswap_limit"] == service["mem_limit"]
    assert service["pids_limit"] == 64


def test_it_is_hardened() -> None:
    service = speech()
    assert service["user"] not in ("0", "0:0", "root")
    assert service["read_only"] is True
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]


def test_the_weights_are_mounted_read_only() -> None:
    volumes = speech()["volumes"]
    assert isinstance(volumes, list) and len(volumes) == 1
    assert str(volumes[0]).endswith(":/models:ro")


def test_the_thread_count_follows_the_cpu_cap() -> None:
    command = speech()["command"]
    assert isinstance(command, list)
    assert command[command.index("-t") + 1] == "${VIDEO_SPEECH_CPUS:-4}"


def dockerfile() -> str:
    return (REPO / "modules/video/docker/speech/Dockerfile").read_text(encoding="utf-8")


def test_the_image_is_built_from_the_pinned_commit_and_checks_it() -> None:
    text = dockerfile()
    assert "96ec4d9823e9d0211944172da35f9f29134af990" in text
    assert 'test "$(git rev-parse HEAD)" = "$WHISPER_COMMIT"' in text


def test_the_image_has_no_ffmpeg_no_model_and_does_not_run_as_root() -> None:
    lines = [
        line
        for line in dockerfile().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    code = "\n".join(lines)
    assert "ffmpeg" not in code and "download" not in code.lower()
    assert "USER 10001:10001" in code
    assert "--convert" not in code


def test_the_health_check_uses_bash_and_the_image_installs_it() -> None:
    test = speech()["healthcheck"]["test"]  # type: ignore[index]
    assert test[:2] == ["CMD", "bash"]
    installs = [line for line in dockerfile().splitlines() if "apt-get install" in line]
    # The runtime stage is the last one: its install line must name bash.
    assert installs and " bash " in installs[-1]


def test_the_worker_passes_the_speech_settings_and_they_are_empty_unless_set() -> None:
    """Without these the transcribe step never sees SPEECH_LOCAL_URL: found when wiring the real step."""
    env = services()["video-worker"]["environment"]
    assert isinstance(env, dict)
    for name in (
        "SPEECH_PROVIDER",
        "SPEECH_LOCAL_URL",
        "SPEECH_MODEL",
        "SPEECH_TIMEOUT_S",
        "SPEECH_CONNECT_TIMEOUT_S",
    ):
        assert env[name] == "${" + name + ":-}"
