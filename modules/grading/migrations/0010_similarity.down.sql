-- Deletes every similarity fingerprint and flag, with the mentors' acknowledgements. Take a backup first
-- (pg_dump --schema=grading).
DROP INDEX grading.similarity_flag_version_b_idx;
DROP TABLE grading.similarity_flag;
DROP TABLE grading.similarity_fingerprint;
