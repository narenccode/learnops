"""FR-G-02: the root helper accepts only a job id and a bounded size (commands faked)."""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "sandbox-host/workvolume.py"
JOB = "01234567-89ab-cdef-0123-456789abcdef"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("workvolume", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


helper = _load()


class Host:
    def __init__(self, tmp_path: Path, fail: str = "") -> None:
        self.calls: list[str] = []
        self.fail = fail
        self.volumes = helper.Volumes(
            base=tmp_path / "volumes",
            config=tmp_path / "workvolume.conf",
            run=self.run,
            mounted=lambda _: "mount" in self.calls,
            mountinfo=tmp_path / "mountinfo",
            loops=tmp_path / "loops",
        )
        (tmp_path / "loops").mkdir()
        self.tmp_path = tmp_path

    def run(self, argv: Sequence[str]) -> None:
        tool = Path(argv[0]).name.split(".")[0]
        if tool == self.fail:
            raise subprocess.CalledProcessError(1, tool)
        self.calls.append(tool)
        if tool == "mount":
            self.mount_at(argv[-1])
            self.attach(argv[-2])

    def attach(self, image: str) -> None:
        """The kernel's view: a loop device serves the image (3 is the device in `mount_at`)."""
        loop = self.tmp_path / "loops" / "loop3"
        (loop / "loop").mkdir(parents=True, exist_ok=True)
        (loop / "loop" / "backing_file").write_text(image + "\n", encoding="utf-8")
        (loop / "dev").write_text("7:3\n", encoding="ascii")

    def mount_at(self, point: str | Path, mode: str = "w") -> None:
        with self.volumes.mountinfo.open(mode, encoding="utf-8") as file:
            file.write(f"36 25 7:3 / {point} rw,nosuid,nodev - ext4 /dev/loop3 rw\n")


@pytest.mark.parametrize("job", ["..", "../../etc", JOB + "/x", JOB.upper(), ""])
def test_anything_but_a_job_id_is_refused(tmp_path: Path, job: str) -> None:
    host = Host(tmp_path)
    for action in ("create", "delete"):
        assert helper.main([action, job], host.volumes) == 2
    assert not host.calls


@pytest.mark.parametrize("size", ["0", "2049"])
def test_the_size_is_bounded(tmp_path: Path, size: str) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB, "--size-mb", size], host.volumes) == 2
    assert not host.calls


def test_create_then_delete_leaves_nothing(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB, "--size-mb", "1"], host.volumes) == 0
    assert (tmp_path / "volumes" / f"{JOB}.img").stat().st_size == 1 << 20
    assert helper.main(["create", JOB], host.volumes) == 2  # never reused
    assert helper.main(["delete", JOB], host.volumes) == 0
    assert helper.main(["delete", JOB], host.volumes) == 0
    assert host.calls == ["mkfs", "mount", "umount"]
    assert not list((tmp_path / "volumes").iterdir())


def test_a_volume_mounted_elsewhere_is_kept(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 0
    host.mount_at("/var/lib/docker/volumes/x/_data", mode="a")
    assert helper.main(["delete", JOB], host.volumes) == 2
    image = tmp_path / "volumes" / f"{JOB}.img"
    assert image.exists() and "umount" not in host.calls
    host.volumes.older_than = lambda _: [JOB]
    assert helper.main(["prune", "--older-than", "600"], host.volumes) == 1
    assert image.exists()


def test_a_volume_whose_own_folder_is_already_unmounted_is_still_kept(
    tmp_path: Path,
) -> None:
    """The first umount succeeded and a bind mount of the same device remains (review of #676)."""
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 0
    host.mount_at(
        "/var/lib/docker/volumes/x/_data"
    )  # the table now holds only this one
    host.volumes.mounted = lambda _: False  # the job's own folder is not mounted
    image = tmp_path / "volumes" / f"{JOB}.img"
    assert helper.main(["delete", JOB], host.volumes) == 2
    assert image.exists() and "umount" not in host.calls
    host.volumes.older_than = lambda _: [JOB]
    assert helper.main(["prune", "--older-than", "600"], host.volumes) == 1
    assert image.exists()


def test_a_mounted_volume_whose_device_cannot_be_found_is_kept(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 0
    (tmp_path / "loops" / "loop3" / "loop" / "backing_file").write_text("/elsewhere\n")
    assert helper.main(["delete", JOB], host.volumes) == 2
    assert (tmp_path / "volumes" / f"{JOB}.img").exists()
    assert "umount" not in host.calls


def test_an_unreadable_list_of_loop_devices_keeps_the_volume(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 0
    shutil.rmtree(tmp_path / "loops")
    assert helper.main(["delete", JOB], host.volumes) == 2
    assert (tmp_path / "volumes" / f"{JOB}.img").exists()


def test_an_unreadable_mount_table_keeps_the_volume(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 0
    host.volumes.mountinfo.unlink()
    assert helper.main(["delete", JOB], host.volumes) == 1
    assert (tmp_path / "volumes" / f"{JOB}.img").exists()


def test_a_file_that_is_already_there_is_not_deleted(tmp_path: Path) -> None:
    host = Host(tmp_path)
    image = tmp_path / "volumes" / f"{JOB}.img"
    image.parent.mkdir()
    image.write_bytes(b"theirs")
    real = Path.exists
    with pytest.MonkeyPatch.context() as patch:  # it appears after the first look
        patch.setattr(Path, "exists", lambda p: False if p == image else real(p))
        assert helper.main(["create", JOB], host.volumes) == 1
    assert image.read_bytes() == b"theirs" and not host.calls


def test_a_failed_mount_leaves_nothing(tmp_path: Path) -> None:
    host = Host(tmp_path, fail="mount")
    assert helper.main(["create", JOB], host.volumes) == 1
    assert not list((tmp_path / "volumes").iterdir())


def test_a_wrong_owner_in_the_configuration_is_refused(tmp_path: Path) -> None:
    (tmp_path / "workvolume.conf").write_text("owner=0\n", encoding="ascii")
    host = Host(tmp_path)
    assert helper.main(["create", JOB], host.volumes) == 2
    assert not host.calls


def test_prune_refuses_a_young_age_and_dry_run_keeps_files(tmp_path: Path) -> None:
    host = Host(tmp_path)
    assert helper.main(["prune", "--older-than", "10"], host.volumes) == 2
    helper.main(["--dry-run", "create", JOB], host.volumes)
    assert not host.calls and not (tmp_path / "volumes").exists()


class Docker:
    def __init__(self) -> None:
        self.volumes = self
        self.made: dict[str, dict[str, Any]] = {}
        self.busy = False

    def create(self, name: str, **options: Any) -> None:
        self.made[name] = options

    def get(self, name: str) -> Any:
        from docker.errors import APIError

        def remove() -> None:
            if self.busy:
                raise APIError("in use")
            del self.made[name]

        return SimpleNamespace(remove=remove)


def test_docker_gets_the_capped_folder_and_a_busy_volume_is_kept() -> None:
    pytest.importorskip("docker")
    from grading.sandbox.volumes import HelperVolumes

    docker, calls = Docker(), []

    def run(argv: Sequence[str]) -> str:
        calls.append(list(argv))
        return "/capped/folder"

    volumes = HelperVolumes(docker, ["helper"], size_mb=64, run=run)
    name = volumes.create(JOB)
    assert docker.made[name]["driver_opts"]["device"] == "/capped/folder"
    assert calls[0] == ["helper", "create", JOB, "--size-mb", "64"]
    assert docker.made[name]["labels"]["learnops.sandbox.created"]
    docker.busy = True
    assert not volumes.delete(JOB) and len(calls) == 1
    docker.busy = False
    assert volumes.delete(JOB) and calls[1] == ["helper", "delete", JOB]
