-- Deletes every stored check result. Take a backup first (pg_dump --schema=grading).
DROP TABLE grading.submission_check;
DROP INDEX grading.check_run_version_idx;
DROP TABLE grading.check_run;
