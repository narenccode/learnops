"""FR-V-05, FR-V-06, OPS-01, SEC (decision 0032): the lab model service is off by default, has no published
port, sits on an internal network only the Video worker shares, carries the caps of gate 1 and mounts the
weights read-only. NOT VERIFIED on a built image: these tests read the files only."""

import hashlib
import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[3]
DOCKER = REPO / "modules/video/docker/model"

# The pinned commit of llama.cpp v1.2.0 (decision 0032).
LLAMA_COMMIT = "7b923e60af99239b876f33c192b736623ab573cf"


def document() -> dict[str, object]:
    return dict(yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8")))


def services() -> dict[str, dict[str, object]]:
    return dict(document()["services"])  # type: ignore[arg-type]


def model() -> dict[str, object]:
    return services()["video-model"]


def test_it_is_off_unless_the_model_profile_is_asked_for() -> None:
    assert model()["profiles"] == ["model"]


def test_it_publishes_no_port_and_does_not_use_the_host_network() -> None:
    service = model()
    assert "ports" not in service
    assert service.get("network_mode") is None


def test_it_is_on_exactly_one_internal_network_and_only_the_worker_shares_it() -> None:
    assert model()["networks"] == ["video-model"]
    networks = document()["networks"]
    assert isinstance(networks, dict)
    assert networks["video-model"] == {"internal": True}
    sharing = [
        name
        for name, service in services().items()
        if "video-model" in (service.get("networks") or [])
    ]
    assert sorted(sharing) == ["video-model", "video-worker"]


def test_the_caps_of_gate_one_are_set_and_swap_equals_memory() -> None:
    service = model()
    assert service["cpus"] == "${VIDEO_MODEL_CPUS:-4}"
    assert service["mem_limit"] == "${VIDEO_MODEL_MEM:-8g}"
    assert service["memswap_limit"] == service["mem_limit"]
    assert service["pids_limit"] == 64


def test_it_is_hardened() -> None:
    service = model()
    assert service["user"] not in ("0", "0:0", "root")
    assert service["read_only"] is True
    assert service["cap_drop"] == ["ALL"]
    assert service["security_opt"] == ["no-new-privileges:true"]


def test_the_weights_are_mounted_read_only() -> None:
    volumes = model()["volumes"]
    assert isinstance(volumes, list) and len(volumes) == 1
    assert str(volumes[0]).endswith(":/models:ro")


def test_the_server_has_no_web_page_slots_or_metrics_and_no_login_flag() -> None:
    command = model()["command"]
    assert isinstance(command, list)
    for flag in ("--no-webui", "--no-slots"):
        assert flag in command
    for flag in ("--metrics", "--props", "--api-key"):
        assert flag not in command


def test_the_context_parallelism_and_threads_follow_decision_0032() -> None:
    command = model()["command"]
    assert isinstance(command, list)
    assert command[command.index("-c") + 1] == "32768"
    assert command[command.index("--parallel") + 1] == "1"
    assert command[command.index("-t") + 1] == "${VIDEO_MODEL_CPUS:-4}"
    # The socket timeout is set on purpose; it is not a limit on the whole call.
    assert "-to" in command


def test_the_servers_memory_prompt_cache_is_off() -> None:
    # Lab run of 21 December 2026: the server's own prompt cache (--cache-ram, default 8192 MiB) can grow as
    # large as the container's whole 8 GiB cap, and the kernel killed the server for memory (decision 0032,
    # "Lab evidence"). Our calls are unique transcripts, so the cache gives nothing; 0 turns it off.
    command = model()["command"]
    assert isinstance(command, list)
    assert command[command.index("--cache-ram") + 1] == "0"


def test_the_worker_is_on_the_model_network_and_passes_the_model_settings() -> None:
    worker = services()["video-worker"]
    assert "video-model" in worker["networks"]  # type: ignore[operator]
    env = worker["environment"]
    assert isinstance(env, dict)
    for name in (
        "MODEL_PROVIDER",
        "MODEL_NAME",
        "MODEL_LOCAL_URL",
        "MODEL_TIMEOUT_S",
        "VIDEO_CHAPTERS_INPUT_BUDGET",
        "VIDEO_SUMMARY_INPUT_BUDGET",
    ):
        assert env[name] == "${" + name + ":-}"


def dockerfile() -> str:
    return (DOCKER / "Dockerfile").read_text(encoding="utf-8")


def code_lines() -> str:
    return "\n".join(
        line
        for line in dockerfile().splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    )


def test_the_image_is_built_from_the_pinned_commit_and_checks_it() -> None:
    text = dockerfile()
    assert LLAMA_COMMIT in text
    assert 'test "$(git rev-parse HEAD)" = "$LLAMA_COMMIT"' in text


def test_the_image_builds_only_the_server_has_no_model_and_is_not_root() -> None:
    code = code_lines()
    assert "--target llama-server" in code
    assert "LLAMA_BUILD_UI=OFF" in code
    # At the pinned commit the server still links a UI library; with LLAMA_USE_PREBUILT_UI on (the default) the
    # build downloads an unpinned "latest" archive from Hugging Face (found in the first lab build, 2026-12-19).
    assert "LLAMA_USE_PREBUILT_UI=OFF" in code
    assert "huggingface" not in code.lower() and "curl" not in code
    assert "USER 10001:10001" in code
    assert "npm" not in code and "node" not in code.lower()


def test_the_health_check_uses_bash_and_the_image_installs_it() -> None:
    test = model()["healthcheck"]["test"]  # type: ignore[index]
    assert test[:2] == ["CMD", "bash"]
    installs = [line for line in dockerfile().splitlines() if "apt-get install" in line]
    assert installs and " bash " in installs[-1]


# --- the weights fetcher: sizes and SHA-256 of both files must match -----------------------------------------

sys.path.insert(0, str(DOCKER))
import fetch_weights  # noqa: E402


def test_the_two_weight_files_and_their_checks_are_those_of_the_decision() -> None:
    names = [item.name for item in fetch_weights.FILES]
    assert names == [
        "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf",
        "qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf",
    ]
    assert fetch_weights.FILES[0].size == 3_993_201_344
    assert fetch_weights.FILES[1].size == 689_872_288
    assert (
        fetch_weights.FILES[0].sha256
        == "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db"
    )
    assert (
        fetch_weights.FILES[1].sha256
        == "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a"
    )
    assert "bb5d59e06d9551d752d08b292a50eb208b07ab1f" in fetch_weights.REVISION


def make(tmp_path: Path, content: bytes) -> tuple[Path, fetch_weights.Weight]:
    path = tmp_path / "x.gguf"
    path.write_bytes(content)
    weight = fetch_weights.Weight(
        "x.gguf", len(content), hashlib.sha256(content).hexdigest()
    )
    return path, weight


def test_a_file_with_the_right_size_and_hash_passes(tmp_path: Path) -> None:
    path, weight = make(tmp_path, b"abc" * 100)
    assert fetch_weights.problem(path, weight) is None


def test_a_wrong_size_is_refused_before_hashing(tmp_path: Path) -> None:
    path, weight = make(tmp_path, b"abc" * 100)
    short = fetch_weights.Weight(weight.name, weight.size + 1, weight.sha256)
    assert "size" in (fetch_weights.problem(path, short) or "")


def test_a_wrong_hash_is_refused(tmp_path: Path) -> None:
    path, weight = make(tmp_path, b"abc" * 100)
    other = fetch_weights.Weight(weight.name, weight.size, "0" * 64)
    assert "SHA-256" in (fetch_weights.problem(path, other) or "")


def test_a_missing_file_is_a_problem(tmp_path: Path) -> None:
    _, weight = make(tmp_path, b"abc")
    assert fetch_weights.problem(tmp_path / "none.gguf", weight) is not None


def test_a_bad_download_is_deleted_not_kept(tmp_path: Path) -> None:
    weight = fetch_weights.Weight("x.gguf", 3, hashlib.sha256(b"abc").hexdigest())

    def fake_download(url: str, target: Path) -> None:
        target.write_bytes(b"xyz")  # same size, wrong content

    with pytest.raises(fetch_weights.WeightsError):
        fetch_weights.fetch_one(weight, tmp_path, fake_download)
    assert list(tmp_path.iterdir()) == []


def test_a_good_download_is_kept_and_an_existing_good_file_is_not_fetched_again(
    tmp_path: Path,
) -> None:
    weight = fetch_weights.Weight("x.gguf", 3, hashlib.sha256(b"abc").hexdigest())
    calls: list[str] = []

    def fake_download(url: str, target: Path) -> None:
        calls.append(url)
        target.write_bytes(b"abc")

    fetch_weights.fetch_one(weight, tmp_path, fake_download)
    fetch_weights.fetch_one(weight, tmp_path, fake_download)
    assert (tmp_path / "x.gguf").read_bytes() == b"abc"
    assert len(calls) == 1


def test_the_download_address_is_the_publishers_repository_at_the_pinned_revision() -> (
    None
):
    url = fetch_weights.url_of(fetch_weights.FILES[0])
    assert url.startswith(
        "https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/"
    )
    assert fetch_weights.REVISION in url


def test_a_folder_that_is_a_file_is_exit_2_not_a_traceback(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    not_a_folder = tmp_path / "models"
    not_a_folder.write_bytes(
        b"x"
    )  # OPS-05: 1 means --check found a problem, 2 means an error
    assert fetch_weights.main([str(not_a_folder)]) == 2
    assert "Weights not ready" in capsys.readouterr().err


def test_the_weights_folder_is_ignored_by_git_and_not_sent_to_image_builds() -> None:
    # VIDEO_MODEL_DIR defaults to ./models: about 4.4 GiB that `git add -A` and `context: .` must not take.
    for name in (".gitignore", ".dockerignore"):
        lines = (REPO / name).read_text(encoding="utf-8").splitlines()
        assert any(
            line.strip().rstrip("/") in ("models", "/models") for line in lines
        ), name


# OPS-05 and decision 0020: every command-line tool takes --config, YAML, option names as keys,
# the command line wins, an unknown key or a wrong type is exit 2.


def config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "weights.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_folder_and_the_mode_can_come_from_a_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "models"
    file = config(tmp_path, f"folder: {folder.as_posix()}\ndry-run: true\n")
    assert fetch_weights.main(["--config", file]) == 0
    assert "would download" in capsys.readouterr().out
    assert not folder.exists()  # a dry run changes nothing


def test_the_command_line_wins_over_the_config_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    other = tmp_path / "from-config"
    file = config(tmp_path, f"folder: {other.as_posix()}\ncheck: true\n")
    assert fetch_weights.main([str(tmp_path / "from-flag"), "--config", file]) == 1
    assert "from-config" not in capsys.readouterr().out and not other.exists()


@pytest.mark.parametrize(
    "text",
    [
        "folder: x\nunknown: 1\n",  # an unknown key
        "dry-run: yes please\n",  # the wrong type
        "check: 1\n",  # a number is not true or false
        "- a\n- list\n",  # not a mapping
        "folder: a\nfolder: b\n",  # a repeated key
        "folder: [unclosed\n",  # not YAML
    ],
)
def test_a_bad_config_is_exit_2_and_changes_nothing(
    tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert (
        fetch_weights.main([str(tmp_path / "m"), "--config", config(tmp_path, text)])
        == 2
    )
    assert "config" in capsys.readouterr().err.lower()
    assert not (tmp_path / "m").exists()


def test_a_missing_config_file_is_exit_2(tmp_path: Path) -> None:
    assert (
        fetch_weights.main([str(tmp_path), "--config", str(tmp_path / "none.yaml")])
        == 2
    )


def test_no_folder_from_either_source_is_exit_2(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert fetch_weights.main(["--config", config(tmp_path, "dry-run: true\n")]) == 2
    assert "folder" in capsys.readouterr().err


def test_dry_run_and_check_together_are_refused_from_any_source(tmp_path: Path) -> None:
    file = config(tmp_path, "dry-run: true\n")
    assert fetch_weights.main([str(tmp_path), "--check", "--config", file]) == 2
