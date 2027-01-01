-- Undo 0007. The drafts stay; only the queue's own columns go. A draft that was being drafted keeps that
-- state and is simply no longer taken by anyone (the worker of this release is gone with the columns).

DROP INDEX studio.practice_draft_waiting;

ALTER TABLE studio.practice_draft DROP CONSTRAINT practice_draft_failure_only_when_failed;

ALTER TABLE studio.practice_draft
    DROP COLUMN failure,
    DROP COLUMN lease_expires_at,
    DROP COLUMN attempts,
    DROP COLUMN claimed_by;
