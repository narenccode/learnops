-- Undo of 0013. Stored check results, excerpts and fingerprints stay.
DROP FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb);
ALTER TABLE grading.sandbox_limit DROP COLUMN readme_max_chars, DROP COLUMN retention_days;
