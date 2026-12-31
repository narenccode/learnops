"""The worker's `Backend` on a Docker Engine (FR-G-02; design 9.2.2 to 9.2.4).

Two containers per job, one after the other. Both are started with an idle command and every step is an
exec, so the host sees each exit code. Stopping processes restarts the container: that needs no rights
on the host, and leaves only the init process and the idle command.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from docker.errors import APIError, NotFound
from docker.types import LogConfig, Ulimit
from docker.utils import parse_bytes

from grading.sandbox.backend import ExecResult
from grading.sandbox.fixed_helpers import FixedSettings

LOG = logging.getLogger(__name__)
IDLE = ["sleep", "infinity"]
LABEL = "learnops.sandbox"  # on everything a job creates
USER = "10001:10001"
CA_IN_CONTAINER = "/etc/learnops/git-ca.crt"
ENV = {"HOME": "/work/home", "LANG": "C.UTF-8"}
FILE_SIZE_SIGNAL = 128 + 25  # SIGXFSZ: a file passed the size limit
KILLED = 128 + 9
# A helper's answer (a code fingerprint can be 256 KiB) must not be cut like a command's log.
DATA_BYTES = FixedSettings.max_output_bytes
# A writer that hit the cap can leave a few blocks over, so "full" is under 1 MiB free, or no inode.
FULL_BYTES = 1 << 20
FREE_PROBE = (
    "import os,sys\n"
    "s = os.statvfs('/work')\n"
    "print(int(s.f_bavail * s.f_frsize < int(sys.argv[1]) or s.f_favail == 0))\n"
)
PROBE = (
    "import socket,sys\n"
    "try:\n socket.create_connection((sys.argv[1], int(sys.argv[2])), 3)\n"
    "except OSError:\n sys.exit(0)\n"
    "sys.exit(1)\n"
)


class Volumes(Protocol):
    """The per-job work volume. The capped volume helper (Q59) implements it; it is not built yet."""

    def create(self, job_id: str) -> str:
        """A new, empty volume writable by the containers' user; its Docker name."""
        ...

    def delete(self, job_id: str) -> bool:
        """True only when the volume is confirmed gone; safe to repeat."""
        ...


@dataclass(frozen=True)
class DockerSettings:
    clone_image: str  # pinned by digest, from the approved list
    clone_network: str = "grading-clone"
    # Approved git host -> its address: there is no DNS on the clone network (design 9.2.4).
    hosts: Mapping[str, str] = field(default_factory=dict)
    # A certificate authority on the sandbox host for the git server, mounted read-only. It replaces
    # the public ones for the clone, and only the preparation container gets it.
    ca_file: str | None = None
    clone_max_mb: int = 200
    cpus: float = 2
    memory: str = "2g"
    pids: int = 256
    nofile: int = 1024
    file_mb: int = 512
    tmpfs_mb: int = 64
    output_kb: int = 64
    probe: tuple[str, int] = ("192.0.2.1", 443)
    # False only for development on a machine that has no such cgroup files: a command is then
    # judged without knowing whether the memory or process limit was hit.
    require_counters: bool = True


def _pinned(image: str) -> str:
    if "sha256:" not in image:
        raise ValueError("image is not pinned by digest")
    return image


class DockerBackend:
    def __init__(
        self,
        client: Any,  # docker.DockerClient; the SDK has no types
        settings: DockerSettings,
        volumes: Volumes,
        cgroups: Path = Path("/sys/fs/cgroup/system.slice"),
    ) -> None:
        self.client, self.settings, self.volumes = client, settings, volumes
        self._cgroups = cgroups
        self._names: dict[str, str] = {}  # job -> volume name
        self._limits: dict[
            str, tuple[int, int]
        ] = {}  # job -> (memory, nano CPUs), lowered

    # -- containers --

    def _get(self, name: str) -> Any | None:
        try:
            return self.client.containers.get(name)
        except NotFound:
            return None

    def _remove(self, name: str) -> bool:
        """True only when the Engine says the container is not there; any error is not a yes."""
        try:
            container = self._get(name)
            if container is not None:
                try:
                    container.remove(force=True)
                except NotFound:
                    pass
            return self._get(name) is None
        except APIError:
            LOG.warning("sandbox_remove_failed container=%s", name)
            return False

    def _start(
        self,
        name: str,
        job_id: str,
        image: str,
        read_only_files: Mapping[str, str] | None = None,  # host path -> path inside
        **options: Any,
    ) -> None:
        s = self.settings
        container = self.client.containers.create(
            _pinned(image),
            name=name,
            entrypoint=IDLE,
            command=[],
            user=USER,
            environment=ENV,
            labels={LABEL: "1", f"{LABEL}.job": job_id},
            volumes={self._names[job_id]: {"bind": "/work", "mode": "rw"}}
            | {
                h: {"bind": c, "mode": "ro"} for h, c in (read_only_files or {}).items()
            },
            read_only=True,
            tmpfs={"/tmp": f"rw,nosuid,nodev,noexec,size={s.tmpfs_mb}m"},
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            pids_limit=s.pids,
            init=True,
            ipc_mode="private",
            ulimits=self._ulimits(),
            log_config=LogConfig(type="none"),
            restart_policy={"Name": "no"},
            **{  # a course's lower limits, in `options`, replace the platform's
                "nano_cpus": int(s.cpus * 1_000_000_000),
                "mem_limit": s.memory,
                "memswap_limit": s.memory,
                **options,
            },
        )
        container.start()

    def _ulimits(self) -> list[Any]:
        s = self.settings
        return [
            Ulimit(name="nofile", soft=s.nofile, hard=s.nofile),
            Ulimit(name="fsize", soft=s.file_mb << 20, hard=s.file_mb << 20),
            Ulimit(name="core", soft=0, hard=0),
        ]

    # -- Backend --

    def create_volume(self, job_id: str) -> None:
        if not self.destroy(job_id):  # left over from an earlier try of this job
            raise RuntimeError("leftovers of an earlier run could not be removed")
        self._names[job_id] = self.volumes.create(job_id)

    def clone(self, job_id: str, url: str, *, timeout_s: float) -> ExecResult:
        s = self.settings
        name = f"sbx-prep-{job_id}"
        self._start(
            name,
            job_id,
            s.clone_image,
            read_only_files={s.ca_file: CA_IN_CONTAINER} if s.ca_file else None,
            network=s.clone_network,
            # A server cloned by its address needs no name entry (design 9.2.4: no `--add-host`).
            extra_hosts={h: a for h, a in s.hosts.items() if h != a},
        )
        argv = ["python", "-m", "grading.sandbox.clone_helper", url, "/work/repo"]
        argv += ["--timeout-s", str(timeout_s), "--max-mb", str(s.clone_max_mb)]
        for host in sorted(s.hosts):
            argv += ["--allow-host", host]
        if s.ca_file:
            argv += ["--ca-file", CA_IN_CONTAINER]
        return self._exec(name, argv, timeout_s, data=True)

    def remove_preparation(self, job_id: str) -> bool:
        return self._remove(f"sbx-prep-{job_id}")

    def create_execution(
        self,
        job_id: str,
        image: str,
        *,
        memory_mb: int | None = None,
        cpus: int | None = None,
    ) -> None:
        self._limits.pop(job_id, None)
        options: dict[str, Any] = {}
        if memory_mb is not None or cpus is not None:
            memory, nano = self._allowed(job_id)
            if memory_mb is not None:
                memory = min(memory, memory_mb * 1024 * 1024)
            if cpus is not None:
                nano = min(nano, cpus * 1_000_000_000)
            self._limits[job_id] = (memory, nano)
            options = {"mem_limit": memory, "memswap_limit": memory, "nano_cpus": nano}
        self._start(f"sbx-exec-{job_id}", job_id, image, network_mode="none", **options)

    def _allowed(self, job_id: str) -> tuple[int, int]:
        """(memory in bytes, nano CPUs) this job's execution container must have."""
        s = self.settings
        platform = (parse_bytes(s.memory), int(s.cpus * 1_000_000_000))
        return self._limits.get(job_id, platform)

    def isolated(self, job_id: str) -> bool:
        container = self._get(f"sbx-exec-{job_id}")
        if container is None:
            return False
        container.reload()
        mode = container.attrs["HostConfig"]["NetworkMode"]
        attached = set(container.attrs["NetworkSettings"]["Networks"] or {})
        if mode != "none" or attached - {"none"}:
            return False
        if not self._locked_down(job_id, container.attrs):
            return False
        host, port = self.settings.probe
        probe = ["python", "-I", "-c", PROBE, host, str(port)]
        return self._exec(container.name, probe, 15).exit_code == 0

    def _locked_down(self, job_id: str, attrs: Mapping[str, Any]) -> bool:
        """The settings of design 9.2.3, as the Engine reports them for the container."""
        s = self.settings
        host = attrs["HostConfig"]
        mounts = [
            (m.get("Type"), m.get("Name"), m.get("Destination"))
            for m in attrs.get("Mounts") or []
            if m.get("Type") != "tmpfs"
        ]
        limits = {(u["Name"], u["Soft"], u["Hard"]) for u in host.get("Ulimits") or []}
        memory, nano_cpus = self._allowed(job_id)
        return bool(
            attrs["Config"].get("User") == USER
            and mounts == [("volume", self._names.get(job_id), "/work")]
            and set(host.get("Tmpfs") or {}) == {"/tmp"}
            and not host.get("Devices")
            and host.get("IpcMode") == "private"
            and not host.get("PidMode")
            and limits == {(u["Name"], u["Soft"], u["Hard"]) for u in self._ulimits()}
            and host.get("ReadonlyRootfs") is True
            and host.get("CapDrop") == ["ALL"]
            and not host.get("CapAdd")
            and not host.get("Privileged")
            and "no-new-privileges" in (host.get("SecurityOpt") or [])
            and host.get("PidsLimit") == s.pids
            and host.get("NanoCpus") == nano_cpus
            and host.get("Memory") == memory
            and host.get("MemorySwap") == memory
            and (host.get("RestartPolicy") or {}).get("Name") in ("no", "")
        )

    def run(
        self, job_id: str, argv: Sequence[str], *, timeout_s: float, data: bool = False
    ) -> ExecResult:
        return self._exec(f"sbx-exec-{job_id}", list(argv), timeout_s, data=data)

    def kill_processes(self, job_id: str) -> bool:
        return self._restart(f"sbx-exec-{job_id}")

    def volume_full(self, job_id: str) -> bool | None:
        argv = ["python", "-I", "-c", FREE_PROBE, str(FULL_BYTES)]
        done = self._exec(f"sbx-exec-{job_id}", argv, 15, data=True)
        answer = done.output.strip()
        if done.timed_out or done.exit_code != 0 or answer not in ("0", "1"):
            return None
        return answer == "1"

    def destroy(self, job_id: str) -> bool:
        gone = self.remove_preparation(job_id)
        gone = self._remove(f"sbx-exec-{job_id}") and gone
        # Containers first: a volume in use cannot be deleted.
        if gone:
            try:
                gone = self.volumes.delete(job_id)
            except Exception:
                LOG.warning("sandbox_volume_delete_failed job=%s", job_id)
                gone = False
        if gone:
            self._names.pop(job_id, None)
            self._limits.pop(job_id, None)
        return gone

    # -- exec --

    def _restart(self, name: str) -> bool:
        """Every process dies with the container; only the init and idle processes come back."""
        container = self._get(name)
        if container is None:
            return False
        try:
            container.reload()
            if container.status == "running":
                container.kill()
            container.wait(timeout=30)
            container.start()
            return len(container.top()["Processes"]) <= 2
        except APIError:
            LOG.warning("sandbox_restart_failed container=%s", name)
            return False

    def _counter(self, container_id: str, file: str, key: str) -> int | None:
        """A counter the host's cgroup keeps for the container; None where it cannot be read."""
        path = self._cgroups / f"docker-{container_id}.scope" / file
        try:
            lines = path.read_text(encoding="ascii").splitlines()
            return int(dict(line.split() for line in lines)[key])
        except (OSError, ValueError, KeyError):
            return None

    def _limit_counters(self, container_id: str) -> tuple[int | None, int | None]:
        return (
            self._counter(container_id, "pids.events", "max"),
            self._counter(container_id, "memory.events", "oom_kill"),
        )

    def _exec(
        self, name: str, argv: list[str], timeout_s: float, *, data: bool = False
    ) -> ExecResult:
        api = self.client.api
        container = self.client.containers.get(name)
        before = self._limit_counters(container.id)
        exec_id = api.exec_create(container.id, argv, user=USER, stderr=not data)["Id"]
        cap = DATA_BYTES + 1 if data else self.settings.output_kb * 1024
        output = bytearray()
        errors: list[Exception] = []
        dropped = threading.Event()

        def read() -> None:
            try:
                for chunk in api.exec_start(exec_id, stream=True):
                    output.extend(chunk)
                    if len(output) > cap:
                        dropped.set()
                    del output[:-cap]  # the end says why it failed
            except Exception as error:  # reported to the caller's thread below
                errors.append(error)

        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        reader.join(max(timeout_s, 0))
        timed_out = reader.is_alive()
        # Before any restart: a new cgroup starts its counters at zero.
        after = self._limit_counters(container.id)
        container.reload()
        oom_flag = bool(container.attrs["State"].get("OOMKilled"))
        if timed_out:
            if not self._restart(name):
                raise RuntimeError("a timed-out command could not be stopped")
            reader.join(10)
        elif errors:
            raise errors[0]
        code = KILLED if timed_out else api.exec_inspect(exec_id)["ExitCode"]
        if code is None:
            raise RuntimeError("the exit code could not be read")
        if not timed_out:  # the command may have ended just after the first sample
            after = self._limit_counters(container.id)
            container.reload()
            oom_flag = bool(container.attrs["State"].get("OOMKilled"))
        hits = [
            a is not None and b is not None and a > b for a, b in zip(after, before)
        ]
        return ExecResult(
            exit_code=code,
            output=bytes(output).decode("utf-8", "replace"),
            truncated=dropped.is_set(),
            timed_out=timed_out,
            # A SIGKILL we did not send is most likely the kernel's out-of-memory kill.
            out_of_memory=oom_flag or hits[1] or (code == KILLED and not timed_out),
            pids_limit=hits[0],
            limits_unknown=self.settings.require_counters and None in (*before, *after),
            disk_full=code == FILE_SIZE_SIGNAL,
        )
