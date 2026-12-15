-- Deletes every stored excerpt. Take a backup first (pg_dump --schema=grading).
DROP INDEX grading.submission_excerpt_expires_idx;
DROP TABLE grading.submission_excerpt;
