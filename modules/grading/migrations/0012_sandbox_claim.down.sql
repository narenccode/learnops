-- Undo of 0012. The job rows stay; a job the sandbox holds returns to the queue when its lease expires.
DROP FUNCTION grading.sandbox_extend(uuid, uuid);
DROP FUNCTION grading.sandbox_claim();
DROP TABLE grading.sandbox_limit;
