"""One wake-up of the worker: recover stale jobs, then run every job that is due."""

from __future__ import annotations

import logging
import os
import socket
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from video import messages
from video.config import Settings

STALE_MARGIN_S = 600  # a running step keeps its job this long beyond its own time limit

log = logging.getLogger("video.worker")


def _connect(url: str) -> Any:
    import psycopg  # only a worker with a database needs the driver

    return psycopg.connect(url, autocommit=True, connect_timeout=10)


def make_poll(
    env: Mapping[str, str],
    settings: Settings,
    stop: threading.Event,
    connect: Callable[[str], Any] = _connect,
) -> Callable[[], None] | None:
    """None when the worker has no queue to read: no database is set, or files are not local."""
    url = env.get("VIDEO_DATABASE_URL", "").strip()
    if not url:
        return None
    # Imported here, so a worker without a database starts without the shared libraries.
    from media_storage.config import StorageSettings

    from media_storage.config import create_store

    from video.checkpoints import drafting as checkpoint_drafting
    from video.checkpoints import jobs as checkpoint_jobs
    from video.jobs.pipeline import Steps
    from video.jobs.runner import run_one
    from video.jobs.store import JobStore

    storage = StorageSettings.from_env(env)
    if storage.backend != "local":
        log.error(messages.WORKER_NEEDS_LOCAL_STORE, extra={"action": "worker start"})
        return None
    steps = Steps(env, Path(storage.root), settings.step_timeout_seconds)
    worker = f"{socket.gethostname()}:{os.getpid()}"

    def poll() -> None:
        with connect(url) as database:
            store = JobStore(database)
            store.recover_stale(settings.step_timeout_seconds + STALE_MARGIN_S)
            while not stop.is_set() and run_one(
                store, steps, worker, steps.prepare, steps.publish
            ):
                log.info("job_run", extra={"action": "job run"})
            # Drafting checkpoint questions (FR-V-14): only with FEATURE_CHECKPOINTS=true, and after
            # the pipeline jobs, which a learner is waiting for. The media store is opened only then.
            ran = 0
            if checkpoint_drafting.enabled(env):
                ran = checkpoint_jobs.run_due(
                    database,
                    create_store(storage),
                    worker,
                    env,
                    connect,
                    stop,
                    stale_after_s=settings.step_timeout_seconds + STALE_MARGIN_S,
                )
            if ran:
                log.info("checkpoint_job_run", extra={"action": "checkpoint job run"})

    return poll
