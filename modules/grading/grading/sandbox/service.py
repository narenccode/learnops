"""Settings for `python -m grading.sandbox --run`, and its loop (FR-G-02; design 9.2).

Off unless `GRADING_SANDBOX_ENABLED=true`: no learner code may run before the independent review and
the guide's gate. Wrong or missing settings stop it at the start, not per job.
"""

from __future__ import annotations

import ipaddress
import logging
import os
import re
import shlex
import ssl
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from grading.sandbox import check, reaper
from grading.sandbox.backend import Backend
from grading.sandbox.database import SandboxDatabase
from grading.sandbox.docker_backend import DockerSettings
from grading.sandbox.runner import Settings, run_once
from grading.sandbox.volumes import HelperVolumes

LOG = logging.getLogger(__name__)
CHECK_PREFIX = "learnops-check-"
POLL_S = 5
TLS_MODE = "verify-full"  # design 9.2.6: the chain and the address
LOCK_FILE = "/run/lock/learnops-sandbox-worker.lock"
PRUNE_MIN_S = 600  # the volume helper refuses a younger age


class SettingError(ValueError):
    """`str(error)` is the name of the setting that is missing or wrong."""


@dataclass(frozen=True)
class Config:
    database_url: str
    docker: DockerSettings
    jobs: Settings
    helper: list[str]
    work_mb: int


def _number(env: Mapping[str, str], name: str, default: int) -> int:
    value = env.get(name, "").strip() or str(default)
    if not value.isdecimal() or int(value) == 0:
        raise SettingError(name)
    return int(value)


def _database_url(env: Mapping[str, str]) -> str:
    name = "GRADING_SANDBOX_DATABASE_URL"
    url = env.get(name, "").strip()
    parts = urlsplit(url)
    local = parts.hostname in ("localhost", "127.0.0.1")
    tls = parse_qs(parts.query).get("sslmode", [""])[-1] == TLS_MODE
    if parts.scheme not in ("postgresql", "postgres") or not (local or tls):
        raise SettingError(name)
    return url


def _hosts(env: Mapping[str, str]) -> dict[str, str]:
    """`host=address` for a git server reached by name (there is no DNS on the clone network), or a
    bare address for one cloned by its address (design 9.2.4)."""
    name = "GRADING_SANDBOX_CLONE_HOSTS"
    hosts: dict[str, str] = {}
    for pair in filter(None, (p.strip() for p in env.get(name, "").split(","))):
        host, named, address = pair.partition("=")
        if not named:
            address = host
        try:
            ipaddress.ip_address(address)
        except ValueError as error:
            raise SettingError(name) from error
        if not host:
            raise SettingError(name)
        hosts[host] = address
    if not hosts:
        raise SettingError(name)
    return hosts


_PEM_CERTIFICATE = re.compile(
    r"-----BEGIN CERTIFICATE-----\n[A-Za-z0-9+/=\n]+?-----END CERTIFICATE-----"
)


def _ca_file(env: Mapping[str, str]) -> str | None:
    """Optional. It is mounted into a container that talks to the git server, so the whole file must be
    certificates that load, with only blank space around them: any other block or text is refused."""
    name = "GRADING_SANDBOX_CLONE_CA_FILE"
    value = env.get(name, "").strip()
    if not value:
        return None
    path = Path(value)
    try:
        text = path.read_text(encoding="ascii")
        blocks = _PEM_CERTIFICATE.findall(text)
        if (
            not path.is_absolute()
            or not blocks
            or _PEM_CERTIFICATE.sub("", text).strip()
        ):
            raise SettingError(name)
        for (
            block
        ) in blocks:  # one at a time: loading them together skips what it cannot read
            ssl.create_default_context().load_verify_locations(
                cadata=ssl.PEM_cert_to_DER_cert(block)
            )
    except (OSError, ValueError, ssl.SSLError) as error:
        raise SettingError(name) from error
    return value


def load(env: Mapping[str, str], *, claims: bool = True) -> Config:
    """`claims=False` is for `--dry-run` and `--check`, which must work before jobs are allowed."""
    if claims and env.get("GRADING_SANDBOX_ENABLED", "").strip().lower() != "true":
        raise SettingError("GRADING_SANDBOX_ENABLED")
    url = _database_url(env)
    try:
        images = check.listed_images(
            Path(env.get("GRADING_SANDBOX_IMAGE_DIGESTS", "").strip())
        )
    except (OSError, ValueError) as error:
        raise SettingError("GRADING_SANDBOX_IMAGE_DIGESTS") from error
    # the approved list names `name:latest` (check.IMAGE_NAMES); a job asks for the name alone
    images = {name.removesuffix(":latest"): digest for name, digest in images.items()}
    clone_image = images.get("learnops-clone-helper")
    checks = {
        name.removeprefix(CHECK_PREFIX): digest
        for name, digest in images.items()
        if name.startswith(CHECK_PREFIX)
    }
    if not clone_image or not checks:
        raise SettingError("GRADING_SANDBOX_IMAGE_DIGESTS")
    try:
        helper = shlex.split(env.get("GRADING_SANDBOX_VOLUME_HELPER", ""))
    except ValueError as error:
        raise SettingError("GRADING_SANDBOX_VOLUME_HELPER") from error
    if not helper:  # an uncapped work folder is never used
        raise SettingError("GRADING_SANDBOX_VOLUME_HELPER")
    work_mb = _number(env, "GRADING_SANDBOX_WORKDIR_MB", 512)
    memory = env.get("GRADING_SANDBOX_MEMORY", "").strip() or "2g"
    docker = DockerSettings(
        clone_image=clone_image,
        clone_network=env.get("GRADING_SANDBOX_CLONE_NETWORK", "").strip()
        or "grading-clone",
        hosts=_hosts(env),
        ca_file=_ca_file(env),
        clone_max_mb=_number(env, "GRADING_SANDBOX_CLONE_MAX_MB", 200),
        cpus=_number(env, "GRADING_SANDBOX_CPUS", 2),
        memory=memory,
        pids=_number(env, "GRADING_SANDBOX_PIDS", 256),
        nofile=_number(env, "GRADING_SANDBOX_NOFILE", 1024),
        file_mb=work_mb,
        tmpfs_mb=_number(env, "GRADING_SANDBOX_TMPFS_MB", 64),
        output_kb=_number(env, "GRADING_SANDBOX_OUTPUT_KB", 64),
    )
    jobs = Settings(
        images=checks,
        total_timeout_s=_number(env, "GRADING_SANDBOX_TIMEOUT_S", 600),
        clone_timeout_s=_number(env, "GRADING_SANDBOX_CLONE_TIMEOUT_S", 120),
        exec_timeout_s=_number(env, "GRADING_SANDBOX_EXEC_TIMEOUT_S", 300),
        check_timeout_s=_number(env, "GRADING_CHECK_TIMEOUT_S", 120),
    )
    return Config(url, docker, jobs, helper, work_mb)


def serve(
    connect: Callable[[], Any],  # a database connection in autocommit mode
    backend: Backend,
    settings: Settings,
    reap: Callable[[], None],
    stop: threading.Event,
    *,
    once: bool = False,
    poll_s: float = POLL_S,
) -> int:
    """One job at a time; `stop` lets the current job finish. With `once`, 1 means it failed."""
    connection: Any = None
    while not stop.is_set():
        failed, answer = False, None
        try:
            reap()
            if connection is None:
                connection = connect()
            answer = run_once(SandboxDatabase(connection), backend, settings)
        except Exception as error:  # the job's lease runs out and it is tried again
            LOG.error("sandbox_job_failed error=%s", type(error).__name__)
            failed = True
            if connection is not None:
                connection.close()
                connection = None
        if once:
            return 1 if failed else 0
        if answer is None:
            stop.wait(poll_s)
    return 0


def reap_with(
    client: Any, max_age_s: float, volumes: HelperVolumes, now: float
) -> None:
    for leftover in reaper.expired(client, max_age_s, now, volumes.delete):
        reaper.remove(leftover)
    volumes.prune(int(max_age_s), dry_run=False)  # folders Docker no longer knows


def lock_host(path: str) -> int | None:
    """One worker per host: the open file that holds the lock, or None when another holds it. The
    clean-up at start removes every labelled container, so a second worker must not get that far."""
    import fcntl  # Linux only, as the sandbox host is

    descriptor = os.open(
        path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600
    )
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(descriptor)
        return None
    return descriptor


def clean_start(client: Any, volumes: HelperVolumes, now: float) -> bool:
    """Design 9.2.7: whatever is left from before cannot belong to a live job of this worker, whatever
    its age. False when something could not be removed."""
    done = True
    for leftover in reaper.expired(client, -1, now, volumes.delete):
        done = reaper.remove(leftover) and done
    volumes.prune(PRUNE_MIN_S, dry_run=False)  # folders Docker no longer knows
    return done
