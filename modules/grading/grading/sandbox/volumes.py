"""The runner's `Volumes` over the root helper `sandbox-host/workvolume.py` (design 9.2.2 step 2).

The helper makes and mounts the capped folder; Docker is given it as a named volume.
"""

from __future__ import annotations

import logging
import subprocess
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from typing import Any

from docker.errors import APIError, NotFound

from grading.sandbox.docker_backend import LABEL

LOG = logging.getLogger(__name__)

Run = Callable[[Sequence[str]], str]


def _run(argv: Sequence[str]) -> str:
    done = subprocess.run(argv, check=True, capture_output=True, text=True, timeout=90)
    return done.stdout.strip()


class HelperVolumes:
    def __init__(
        self,
        client: Any,
        command: Sequence[
            str
        ],  # how to start the helper, e.g. sudo -n <installed path>
        size_mb: int = 512,
        run: Run = _run,
    ) -> None:
        self.client, self.command, self.size_mb = client, list(command), size_mb
        self.run = run

    def create(self, job_id: str) -> str:
        folder = self.run(
            [*self.command, "create", job_id, "--size-mb", str(self.size_mb)]
        )
        name = f"sbx-work-{job_id}"
        try:
            self.client.volumes.create(
                name,
                driver="local",
                driver_opts={
                    "type": "none",
                    "o": "bind,nosuid,nodev",
                    "device": folder,
                },
                labels={
                    LABEL: "1",
                    f"{LABEL}.job": job_id,
                    f"{LABEL}.created": datetime.now(UTC).isoformat(),
                },
            )
        except APIError:
            self.delete(job_id)
            raise
        return name

    def prune(self, older_than_s: int, *, dry_run: bool) -> tuple[list[str], bool]:
        """Old capped folders, whether or not Docker still knows them (design 9.2.7). Returns the job
        ids deleted (or, in a dry run, found) and False if anything could not be deleted. The helper
        keeps one that is in use and refuses an age under 600 seconds."""
        argv = [*self.command, *(["--dry-run"] if dry_run else []), "prune"]
        argv += ["--older-than", str(max(older_than_s, 600))]
        ok = True
        try:
            out = self.run(argv)
        except subprocess.CalledProcessError as error:
            out, ok = error.stdout or "", False  # it deleted what it could
        except (OSError, subprocess.SubprocessError):
            out, ok = "", False
        done = ("would delete ", "deleted ")
        jobs = [line.split()[-1] for line in out.splitlines() if line.startswith(done)]
        if not ok:
            LOG.warning("sandbox_volume_prune_failed")
        return jobs, ok

    def delete(self, job_id: str) -> bool:
        try:
            self.client.volumes.get(f"sbx-work-{job_id}").remove()
        except NotFound:
            pass
        except APIError:
            LOG.warning("sandbox_volume_in_use job=%s", job_id)
            return False  # unmounting under a user would hide the leftover
        try:
            self.run([*self.command, "delete", job_id])
        except (OSError, subprocess.SubprocessError):
            LOG.warning("sandbox_volume_helper_failed job=%s", job_id)
            return False
        return True
