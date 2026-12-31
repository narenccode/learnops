"""FR-G-02: the Docker runner asks for design 9.2.3's settings and fails closed (a faked Engine)."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("docker")

from docker.errors import APIError, NotFound  # noqa: E402

from grading.sandbox.docker_backend import DockerBackend, DockerSettings  # noqa: E402

IMAGE = "sha256:" + "a" * 64


def _bytes(value: object) -> object:
    return 2 << 30 if value == "2g" else value


class Container:
    def __init__(self, engine: Engine, name: str, options: dict[str, Any]) -> None:
        self.engine, self.name, self.id, self.options = engine, name, name, options
        self.status = "created"
        self.processes = 2
        mode = options.get("network_mode", options.get("network"))
        work = next(iter(options.get("volumes") or {"": {}}))
        self.attrs: dict[str, Any] = {
            "Config": {"User": options.get("user")},
            "Mounts": [{"Type": "volume", "Name": work, "Destination": "/work"}],
            "HostConfig": {
                "Tmpfs": options.get("tmpfs"),
                "IpcMode": options.get("ipc_mode"),
                "Ulimits": [dict(u) for u in options.get("ulimits") or []],
                "NetworkMode": mode,
                "ReadonlyRootfs": options.get("read_only"),
                "CapDrop": options.get("cap_drop"),
                "SecurityOpt": options.get("security_opt"),
                "PidsLimit": options.get("pids_limit"),
                "NanoCpus": options.get("nano_cpus"),
                "Memory": _bytes(options.get("mem_limit")),
                "MemorySwap": _bytes(options.get("memswap_limit")),
                "RestartPolicy": options.get("restart_policy"),
            },
            "NetworkSettings": {"Networks": {mode: {}}},
            "State": {"OOMKilled": False},
        }

    def start(self) -> None:
        if self.engine.start_fails:
            raise APIError("cannot start")
        self.status = "running"

    def reload(self) -> None: ...

    def kill(self) -> None:
        self.status = "exited"
        self.engine.hang.set()

    def wait(self, **_: object) -> None: ...

    def top(self) -> dict[str, Any]:
        return {"Processes": [[]] * self.processes}

    def remove(self, force: bool = False) -> None:
        if self.name in self.engine.stuck:
            raise APIError("cannot remove")
        del self.engine.live[self.name]


class Engine:
    """`containers` and `api` of a Docker client, as far as the runner uses them."""

    def __init__(self) -> None:
        self.containers = self.api = self
        self.live: dict[str, Container] = {}
        self.argv: list[list[str]] = []
        self.exit_code: int | None = 0
        self.chunks: list[bytes] = [b"ok"]
        self.blocks = False
        self.hang = threading.Event()
        self.start_fails = False
        self.stuck: set[str] = set()

    def get(self, name: str) -> Container:
        if name not in self.live:
            raise NotFound("gone")
        return self.live[name]

    def create(self, image: str, **options: Any) -> Container:
        made = Container(self, options["name"], {"image": image, **options})
        self.live[made.name] = made
        return made

    def exec_create(self, _: str, argv: list[str], **options: object) -> dict[str, str]:
        self.argv.append(argv)
        self.stderr = options.get("stderr")
        return {"Id": "e"}

    def exec_start(self, _: str, **__: object) -> Any:
        if self.blocks:
            self.hang.wait(5)
        yield from self.chunks

    def exec_inspect(self, _: str) -> dict[str, int | None]:
        return {"ExitCode": self.exit_code}


class Volumes:
    def __init__(self) -> None:
        self.live: set[str] = set()
        self.stuck = False

    def create(self, job_id: str) -> str:
        self.live.add(job_id)
        return f"vol-{job_id}"

    def delete(self, job_id: str) -> bool:
        if not self.stuck:
            self.live.discard(job_id)
        return not self.stuck


def _runner(**settings: Any) -> tuple[DockerBackend, Engine, Volumes]:
    engine, volumes = Engine(), Volumes()
    options = DockerSettings(clone_image=IMAGE, **settings)
    runner = DockerBackend(engine, options, volumes)
    runner.create_volume("j")
    return runner, engine, volumes


def test_both_containers_are_locked_down_and_only_the_first_has_a_network() -> None:
    runner, engine, _ = _runner(hosts={"git.example.test": "192.0.2.7"})
    runner.clone("j", "https://git.example.test/a/b", timeout_s=30)
    prep = engine.live["sbx-prep-j"].options
    runner.create_execution("j", IMAGE)
    execution = engine.live["sbx-exec-j"].options
    for options in (prep, execution):
        assert options["read_only"] is True
        assert options["user"] == "10001:10001"
        assert options["cap_drop"] == ["ALL"]
        assert options["security_opt"] == ["no-new-privileges"]
        assert options["mem_limit"] == options["memswap_limit"] == "2g"
        assert options["pids_limit"] == 256
        assert options["log_config"]["Type"] == "none"
        assert "noexec" in options["tmpfs"]["/tmp"]
        assert "privileged" not in options
    assert prep["network"] == "grading-clone"
    assert prep["extra_hosts"] == {"git.example.test": "192.0.2.7"}
    assert execution["network_mode"] == "none"
    assert "extra_hosts" not in execution
    assert engine.argv[0][:4] == [
        "python",
        "-m",
        "grading.sandbox.clone_helper",
        "https://git.example.test/a/b",
    ]
    assert engine.argv[0][-2:] == ["--allow-host", "git.example.test"]


def test_an_image_without_a_digest_is_refused() -> None:
    runner, engine, _ = _runner()
    with pytest.raises(ValueError, match="digest"):
        runner.create_execution("j", "python:latest")
    assert not engine.live


@pytest.mark.parametrize(("attached", "code"), [("bridge", 0), ("none", 1)])
def test_a_network_or_a_probe_that_connects_is_not_isolated(
    attached: str, code: int
) -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.live["sbx-exec-j"].attrs["NetworkSettings"]["Networks"] = {attached: {}}
    engine.exit_code = code
    assert not runner.isolated("j")


def test_output_keeps_only_the_end_and_a_size_signal_is_a_full_disk() -> None:
    runner, engine, _ = _runner(output_kb=1)
    runner.create_execution("j", IMAGE)
    engine.chunks, engine.exit_code = [b"x" * 3000, b"END"], 153
    done = runner.run("j", ["true"], timeout_s=5)
    assert len(done.output) == 1024 and done.output.endswith("END")
    assert done.disk_full and done.truncated and not done.timed_out
    engine.chunks = [b"y" * 1024]  # exactly the limit: nothing was dropped
    assert not runner.run("j", ["true"], timeout_s=5).truncated


@pytest.mark.parametrize(
    ("chunks", "code", "full"),
    [([b"0\n"], 0, False), ([b"1\n"], 0, True), ([b"1\n"], 1, None), ([b"?"], 0, None)],
)
def test_a_full_volume_is_read_in_the_container_and_unknown_is_not_no(
    chunks: list[bytes], code: int, full: bool | None
) -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.chunks, engine.exit_code = chunks, code
    assert runner.volume_full("j") is full
    assert engine.argv[-1][:3] == ["python", "-I", "-c"]


def test_a_timeout_stops_the_container_and_reports_it() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.blocks = True
    done = runner.run("j", ["sleep", "99"], timeout_s=0.05)
    assert done.timed_out and done.exit_code == 137
    assert engine.live["sbx-exec-j"].status == "running"  # ready for the next check


def test_a_missing_exit_code_is_a_runtime_failure() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.exit_code = None
    with pytest.raises(RuntimeError):
        runner.run("j", ["true"], timeout_s=5)


def test_a_process_that_outlives_the_restart_is_reported() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    assert runner.kill_processes("j")
    engine.live["sbx-exec-j"].processes = 3
    assert not runner.kill_processes("j")


def test_destroy_is_true_only_when_everything_is_gone() -> None:
    runner, engine, volumes = _runner()
    runner.create_execution("j", IMAGE)
    volumes.stuck = True
    assert not runner.destroy("j")
    volumes.stuck = False
    assert runner.destroy("j") and runner.destroy("j")
    assert not engine.live and not volumes.live


def test_a_helpers_answer_is_not_cut_and_holds_no_error_text() -> None:
    """A code fingerprint can be far larger than the log limit, and a warning would break the JSON."""
    runner, engine, _ = _runner(output_kb=1)
    runner.create_execution("j", IMAGE)
    engine.chunks = [b"x" * 300_000]

    assert len(runner.run("j", ["helper"], timeout_s=5, data=True).output) == 300_000
    assert engine.stderr is False
    assert len(runner.run("j", ["command"], timeout_s=5).output) == 1024
    assert engine.stderr is True


def test_a_container_that_was_created_but_did_not_start_is_still_removed() -> None:
    runner, engine, volumes = _runner()
    engine.start_fails = True
    with pytest.raises(APIError):
        runner.create_execution("j", IMAGE)

    assert "sbx-exec-j" in engine.live
    assert runner.destroy("j") and not engine.live and not volumes.live


def test_a_container_that_cannot_be_removed_keeps_the_volume_and_blocks_reuse() -> None:
    runner, engine, volumes = _runner()
    runner.clone("j", "https://git.example.test/a/b", timeout_s=30)
    runner.create_execution("j", IMAGE)
    engine.stuck = {"sbx-prep-j"}

    assert not runner.destroy("j")
    assert "sbx-exec-j" not in engine.live  # the other one is still attempted
    assert volumes.live == {"j"}
    with pytest.raises(RuntimeError, match="leftovers"):
        runner.create_volume("j")


def test_a_volume_that_cannot_be_deleted_is_not_reported_as_gone() -> None:
    runner, _, volumes = _runner()

    def broken(job_id: str) -> bool:
        raise OSError("busy")

    volumes.delete = broken  # type: ignore[method-assign]
    assert not runner.destroy("j")


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ReadonlyRootfs", False),
        ("CapDrop", None),
        ("PidsLimit", 0),
        ("Privileged", True),
        ("RestartPolicy", {"Name": "always"}),
    ],
)
def test_changed_settings_are_not_isolated(key: str, value: object) -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.live["sbx-exec-j"].attrs["HostConfig"][key] = value
    engine.exit_code = 0
    assert not runner.isolated("j")


@pytest.mark.parametrize(
    ("where", "key", "value"),
    [
        ("Config", "User", "0"),
        ("HostConfig", "IpcMode", "host"),
        ("HostConfig", "PidMode", "host"),
        ("HostConfig", "Ulimits", []),
        ("HostConfig", "Memory", 4 << 30),
        ("HostConfig", "MemorySwap", -1),
        ("HostConfig", "Devices", [{"PathOnHost": "/dev/sda"}]),
        (None, "Mounts", [{"Type": "bind", "Name": None, "Destination": "/host"}]),
    ],
)
def test_an_unexpected_user_mount_or_limit_is_not_isolated(
    where: str | None, key: str, value: object
) -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    assert runner.isolated("j")
    attrs = engine.live["sbx-exec-j"].attrs
    (attrs[where] if where else attrs)[key] = value
    assert not runner.isolated("j")


def _counters(root: Path, pids: int, oom: int) -> None:
    folder = root / "docker-sbx-exec-j.scope"
    folder.mkdir(exist_ok=True)
    (folder / "pids.events").write_text(f"max {pids}\n", encoding="ascii")
    (folder / "memory.events").write_text(f"low 0\noom_kill {oom}\n", encoding="ascii")


def test_limits_are_read_from_the_host_and_unknown_is_not_zero(tmp_path: Path) -> None:
    runner, engine, _ = _runner()
    runner._cgroups = tmp_path
    runner.create_execution("j", IMAGE)
    assert runner.run("j", ["x"], timeout_s=5).limits_unknown

    _counters(tmp_path, 0, 0)
    quiet = runner.run("j", ["x"], timeout_s=5)
    assert not (quiet.limits_unknown or quiet.pids_limit or quiet.out_of_memory)

    def busy(*_: object, **__: object) -> Any:
        _counters(tmp_path, 1, 1)
        yield b""

    engine.exec_start = busy  # type: ignore[method-assign]
    hit = runner.run("j", ["x"], timeout_s=5)
    assert hit.pids_limit and hit.out_of_memory


def test_a_kill_we_did_not_send_counts_as_out_of_memory() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE)
    engine.exit_code = 137
    assert runner.run("j", ["x"], timeout_s=5).out_of_memory


def test_limit_evidence_is_read_before_a_timeout_restarts_the_container(
    tmp_path: Path,
) -> None:
    runner, engine, _ = _runner()
    runner._cgroups = tmp_path
    runner.create_execution("j", IMAGE)
    _counters(tmp_path, 0, 0)
    container = engine.live["sbx-exec-j"]
    restart = container.start

    def fresh_cgroup() -> None:
        _counters(tmp_path, 0, 0)
        restart()

    def stuck(*_: object, **__: object) -> Any:
        _counters(tmp_path, 1, 1)
        engine.hang.wait(5)
        yield b""

    container.start = fresh_cgroup  # type: ignore[method-assign]
    engine.exec_start = stuck  # type: ignore[method-assign]
    done = runner.run("j", ["x"], timeout_s=0.2)
    assert done.timed_out and done.pids_limit and done.out_of_memory


def test_only_the_preparation_container_gets_the_git_ca_read_only() -> None:
    runner, engine, _ = _runner(ca_file="/etc/learnops-sandbox/git-ca.crt")
    runner.clone("j", "https://git.example.test/a/b", timeout_s=30)
    runner.create_execution("j", IMAGE)
    mounted = engine.live["sbx-prep-j"].options["volumes"]
    ca = mounted["/etc/learnops-sandbox/git-ca.crt"]
    assert ca == {"bind": "/etc/learnops/git-ca.crt", "mode": "ro"}
    assert engine.argv[0][-2:] == ["--ca-file", ca["bind"]]
    assert list(engine.live["sbx-exec-j"].options["volumes"]) == ["vol-j"]


def test_a_server_cloned_by_address_gets_no_name_entry() -> None:
    hosts = {"192.0.2.7": "192.0.2.7", "git.example.test": "192.0.2.8"}
    runner, engine, _ = _runner(hosts=hosts)
    runner.clone("j", "https://192.0.2.7/a/b", timeout_s=30)
    options = engine.live["sbx-prep-j"].options
    assert options["extra_hosts"] == {"git.example.test": "192.0.2.8"}
    assert "192.0.2.7" in engine.argv[0]


def test_a_course_can_only_lower_memory_and_cpus() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE, memory_mb=1024, cpus=1)
    options = engine.live["sbx-exec-j"].options
    assert options["mem_limit"] == options["memswap_limit"] == 1 << 30
    assert options["nano_cpus"] == 1_000_000_000

    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE, memory_mb=4096, cpus=8)
    options = engine.live["sbx-exec-j"].options
    assert options["mem_limit"] == 2 << 30 and options["nano_cpus"] == 2_000_000_000


def test_the_lowered_limits_are_what_isolation_expects() -> None:
    runner, engine, _ = _runner()
    runner.create_execution("j", IMAGE, memory_mb=1024)
    engine.exit_code = 0
    host = engine.live["sbx-exec-j"].attrs["HostConfig"]
    assert host["Memory"] == 1 << 30 and runner.isolated("j")
    host["Memory"] = 2 << 30
    assert not runner.isolated("j")
