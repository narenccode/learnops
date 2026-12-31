"""What the worker needs from the container runtime (design 9.2.2). The Docker runner implements it.

Every `*_timeout_s` is a hard limit: the implementation kills what is still running (SIGKILL).
A method that raises means the runtime itself failed; the worker then submits nothing.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class ExecResult:
    exit_code: int
    output: str = ""  # already capped at the output limit
    truncated: bool = False  # output passed the limit and its start was dropped
    timed_out: bool = False
    out_of_memory: bool = (
        False  # these three are read from the host, not from the program
    )
    pids_limit: bool = False
    disk_full: bool = False
    limits_unknown: bool = (
        False  # a counter could not be read, so "no limit hit" is not known
    )


class Backend(Protocol):
    def create_volume(self, job_id: str) -> None: ...

    def clone(self, job_id: str, url: str, *, timeout_s: float) -> ExecResult:
        """Run the clone helper in the preparation container; its output is the helper's JSON."""
        ...

    def remove_preparation(self, job_id: str) -> bool:
        """True only when the container is confirmed gone."""
        ...

    def create_execution(
        self,
        job_id: str,
        image: str,
        *,
        memory_mb: int | None = None,
        cpus: int | None = None,
    ) -> None:
        """A container with no network, from `image`, with the same work volume. `memory_mb` and
        `cpus` are a course's limits: they can only lower the platform's."""
        ...

    def isolated(self, job_id: str) -> bool:
        """Checked from the host: network mode `none`, nothing attached, and the probe fails."""
        ...

    def run(
        self, job_id: str, argv: Sequence[str], *, timeout_s: float, data: bool = False
    ) -> ExecResult:
        """`data`: the program is a fixed helper whose answer is read, so the output is its standard
        output only, with the helpers' larger limit."""
        ...

    def kill_processes(self, job_id: str) -> bool:
        """Kill all but the init process from the host; True only when the host sees it alone."""
        ...

    def volume_full(self, job_id: str) -> bool | None:
        """Whether the work volume has no space or no inode left; None where that cannot be read."""
        ...

    def destroy(self, job_id: str) -> bool:
        """Remove both containers and the volume; safe to repeat. True when all are confirmed gone."""
        ...
