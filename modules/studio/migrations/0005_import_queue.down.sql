-- Undo 0005: drop only what it added. Packages that imports made stay; the record of the imports is lost.
-- An upload that was still waiting stays in the package storage, under imports/, and can be deleted.
DROP FUNCTION studio.complete_import(uuid, text, uuid, text, text, text, jsonb);
DROP TABLE studio.import_job;
