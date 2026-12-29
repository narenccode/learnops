"""Remove what a dead or stuck worker left on the sandbox host (FR-G-02; design 9.2.7).

Only things carrying the sandbox label are touched, and only when older than a job may live, so a
running job is never removed. Nothing kept is lost: its check job runs again when the lease ends.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from functools import partial
from typing import Any

from docker.errors import APIError, NotFound

from grading.sandbox.docker_backend import LABEL

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class Leftover:
    kind: str  # container | volume
    name: str
    remove: Callable[[], None]


def _age_s(created: str, now: float) -> float:
    # Docker writes nanoseconds; Python reads at most microseconds, and whole seconds are enough.
    return now - datetime.fromisoformat(f"{created[:19]}+00:00").timestamp()


def expired(
    client: Any,
    max_age_s: float,
    now: float,
    delete_work: Callable[[str], bool] | None = None,
) -> Iterator[Leftover]:
    """Containers first: a volume can only be removed once no container uses it."""
    mine = {"label": f"{LABEL}=1"}
    used: set[str] = set()
    for container in client.containers.list(
        all=True,
        filters=mine,
        ignore_removed=True,  # a running job removes its own
    ):
        if _age_s(container.attrs["Created"], now) > max_age_s:
            yield Leftover(
                "container", container.name, lambda c=container: c.remove(force=True)
            )
        else:
            used.update(m.get("Name", "") for m in container.attrs.get("Mounts", []))
    for volume in client.volumes.list(filters=mine):
        created = volume.attrs["CreatedAt"]
        offset = datetime.fromisoformat(created.replace("Z", "+00:00"))
        if volume.name not in used and now - offset.timestamp() > max_age_s:
            job = (volume.attrs.get("Labels") or {}).get(f"{LABEL}.job")
            remove_it = volume.remove
            if job and delete_work:  # the capped folder under it goes too
                remove_it = partial(_delete, delete_work, job)
            yield Leftover("volume", volume.name, remove_it)


def _delete(delete_work: Callable[[str], bool], job_id: str) -> None:
    if not delete_work(job_id):
        raise APIError("the work volume could not be deleted")


def remove(leftover: Leftover) -> bool:
    try:
        leftover.remove()
    except NotFound:
        return True
    except APIError:
        LOG.warning("sandbox_reap_failed %s=%s", leftover.kind, leftover.name)
        return False
    LOG.info("container_orphaned %s=%s", leftover.kind, leftover.name)
    return True
