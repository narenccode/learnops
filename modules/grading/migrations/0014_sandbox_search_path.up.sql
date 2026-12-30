-- The sandbox functions look in the temporary schema last (design §9.2.6). A search_path that does not
-- name pg_temp searches it first for tables and types, so the sandbox role, which may create temporary
-- objects, could make a function run its code with the function owner's rights.
ALTER FUNCTION grading.sandbox_claim() SET search_path = pg_catalog, grading, pg_temp;
ALTER FUNCTION grading.sandbox_extend(uuid, uuid) SET search_path = pg_catalog, grading, pg_temp;
ALTER FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) SET search_path = pg_catalog, grading, pg_temp;
