"""FR-G-02: the service file must not hide the volume helper's mounts from Docker or block sudo."""

from __future__ import annotations

from pathlib import Path

UNIT = (
    Path(__file__).resolve().parents[1] / "sandbox-host/learnops-sandbox-worker.service"
)


def _settings() -> dict[str, str]:
    lines = UNIT.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if "=" in line and line[0] != "#")


def test_no_option_gives_the_worker_its_own_mounts_or_blocks_sudo() -> None:
    unwanted = ("Private", "Protect", "ReadOnly", "ReadWrite", "Inaccessible", "Restrict",
                "SystemCall", "NoNewPrivileges", "DynamicUser", "MountFlags", "TemporaryFileSystem",
                "BindPaths", "RootDirectory", "RootImage", "LockPersonality", "MemoryDeny")  # fmt: skip
    assert not [name for name in _settings() if name.startswith(unwanted)]


def test_it_runs_the_job_loop_as_its_own_user() -> None:
    settings = _settings()
    assert settings["User"] == "learnops-sandbox"
    assert settings["ExecStart"].endswith("-m grading.sandbox --run")
    assert int(settings["TimeoutStopSec"]) > 600
