-- Deletes every submission version; jobs that name one must be deleted first, or this fails.
DROP INDEX grading.job_version_idx;
ALTER TABLE grading.job DROP CONSTRAINT job_version_fk;
DROP INDEX grading.submission_version_snapshot_idx;
DROP TABLE grading.submission_version;
