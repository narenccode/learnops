-- Undo of grading_sandbox_role.sql: the functions go back to the account that runs this (a superuser),
-- every grant is taken away and both roles are dropped. The functions themselves stay until migration
-- 0012 is undone; nobody but their owner can run them.

BEGIN;

ALTER FUNCTION grading.sandbox_claim() OWNER TO CURRENT_USER;
ALTER FUNCTION grading.sandbox_extend(uuid, uuid) OWNER TO CURRENT_USER;
ALTER FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) OWNER TO CURRENT_USER;
REVOKE ALL ON FUNCTION grading.sandbox_claim() FROM grading_sandbox;
REVOKE ALL ON FUNCTION grading.sandbox_extend(uuid, uuid) FROM grading_sandbox;
REVOKE ALL ON FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) FROM grading_sandbox;
REVOKE ALL ON ALL TABLES IN SCHEMA grading FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON SCHEMA grading FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON SCHEMA shared FROM grading_sandbox, grading_sandbox_fn;
DROP ROLE grading_sandbox;
DROP ROLE grading_sandbox_fn;
-- PostgreSQL's default, which the role file takes away.
DO $$
BEGIN
    EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
END
$$;

COMMIT;
