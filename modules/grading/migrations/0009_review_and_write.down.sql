-- Deletes every draft, approval event and write attempt. Take a backup first (pg_dump --schema=grading).
DROP INDEX grading.write_attempt_version_idx;
DROP TABLE grading.write_attempt;
DROP TRIGGER approval_no_truncate ON grading.approval;
DROP TRIGGER approval_append_only ON grading.approval;
DROP FUNCTION grading.refuse_approval_change();
DROP INDEX grading.approval_one_per_prior_event;
DROP TABLE grading.approval;
DROP TABLE grading.draft;
DROP INDEX grading.draft_set_version_idx;
DROP TABLE grading.draft_set;
ALTER TABLE grading.check_run DROP CONSTRAINT check_run_id_version_unique;
