-- Undo of grading_sandbox_role.sql: the functions go back to the account that runs this (a superuser),
-- every grant is taken away and both roles are dropped. The functions themselves stay until migration
-- 0012 is undone; nobody but their owner can run them.

BEGIN;

-- TEMPORARY goes back to PUBLIC only if the role file took it away (read before the role is dropped).
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_db_role_setting s
               WHERE s.setrole = to_regrole('grading_sandbox_fn')
                 AND s.setdatabase = (SELECT oid FROM pg_database WHERE datname = current_database())
                 AND 'learnops.revoked_temporary=on' = ANY (s.setconfig)) THEN
        EXECUTE format('GRANT TEMPORARY ON DATABASE %I TO PUBLIC', current_database());
    END IF;
END
$$;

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

COMMIT;
