-- Deletes every queued, running and finished job. Take a backup first (pg_dump --schema=grading).
DROP INDEX grading.job_run_idx;
DROP INDEX grading.job_lease_idx;
DROP INDEX grading.job_claim_idx;
DROP TABLE grading.job;
