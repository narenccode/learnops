-- Back to the search_path of 0012 and 0013. This reopens what 0014 closes: undo it only to go further back.
ALTER FUNCTION grading.sandbox_claim() SET search_path = pg_catalog, grading;
ALTER FUNCTION grading.sandbox_extend(uuid, uuid) SET search_path = pg_catalog, grading;
ALTER FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) SET search_path = pg_catalog, grading;
