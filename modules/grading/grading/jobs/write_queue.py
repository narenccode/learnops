"""Queuing write jobs, shared by `grading write` and `POST /api/courses/{course}/write` (FR-G-06;
design §6.1, §6.2, §10.1).

Neither sends a grade: each queues one `write` job per fully approved version, and the write worker
checks every precondition again, Moodle's included, just before its one call. The job's key is the
write attempt's key (the version plus its approval events), so the same approval is never queued twice.
"""

from __future__ import annotations

import uuid

from .queue import Database, JobQueue, JobRequest
from .write_job import Approved


def candidates(
    database: Database, site_id: str, course_id: int
) -> list[tuple[uuid.UUID, int]]:
    """The course's versions that are not stale and have a usable draft set, in a fixed order (two
    callers that lock them lock them in the same order)."""
    rows = database.execute(
        "SELECT v.id, v.learner_ref FROM grading.submission_version v "
        "WHERE v.site_id = %s AND v.moodle_course_id = %s AND v.state <> 'stale' "
        "AND EXISTS (SELECT 1 FROM grading.draft_set d WHERE d.version_id = v.id "
        "AND d.status = 'ok') ORDER BY v.learner_ref, v.created_at, v.id",
        (site_id, course_id),
    ).fetchall()
    return [(row[0], int(row[1])) for row in rows]


def queue_write(
    queue: JobQueue,
    database: Database,
    run_id: uuid.UUID,
    approved: Approved,
    site_id: str,
    course_id: int,
    requested_by: str,
) -> uuid.UUID | None:
    """Queue the version's write job and move it to `write_queued`, in the caller's transaction.
    Returns the job's id, or None when a job with the same key was already there."""
    job = queue.enqueue(
        JobRequest(
            run_id=run_id,
            type="write",
            site_id=site_id,
            moodle_course_id=course_id,
            idempotency_key=approved.key,  # the attempt's key: one job per approval
            version_id=approved.version_id,
            requested_by=requested_by,
        )
    )
    if job.run_id != run_id:  # an earlier job with the same key, not queued now
        return None
    database.execute(
        "UPDATE grading.submission_version SET state = 'write_queued' "
        "WHERE id = %s AND state <> 'stale'",
        (approved.version_id,),
    )
    return job.id
