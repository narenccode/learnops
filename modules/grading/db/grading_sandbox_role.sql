-- The sandbox host's database roles (design §9.2.6; guide, Q62, 20 Dec 2026).
--
--   grading_sandbox     the login the sandbox host uses: it may run the three sandbox functions, and has
--                       no table grant.
--   grading_sandbox_fn  cannot log in; it owns those functions and holds only what their bodies use.
--
-- Run it as a database superuser (it changes who owns the functions), after the Grading migrations:
--   psql "<the owner's connection>" -v ON_ERROR_STOP=1 -f modules/grading/db/grading_sandbox_role.sql
-- There is no password in this file. Set it afterwards, privately, typing it at the prompt:
--   \password grading_sandbox
-- Safe to run again, in one transaction. Undo: grading_sandbox_role_undo.sql.

BEGIN;

-- Existing roles are checked, never trusted: a membership or an owned object could add rights.
DO $$
BEGIN
    IF NOT (SELECT rolsuper FROM pg_roles WHERE rolname = current_user) THEN
        RAISE EXCEPTION 'Run this file as a database superuser. Nothing was changed.';
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grading_sandbox') THEN
        CREATE ROLE grading_sandbox;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grading_sandbox_fn') THEN
        CREATE ROLE grading_sandbox_fn;
    END IF;
    IF EXISTS (SELECT FROM pg_auth_members
               WHERE member IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole)
                  OR roleid IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole)) THEN
        RAISE EXCEPTION 'A sandbox role is in a role membership, which can add rights. Nothing was changed. Remove it (REVOKE <role> FROM <member>), then run the file again.';
    END IF;
    -- Both roles, every kind of object. The one exception: grading_sandbox_fn owns the sandbox
    -- functions after an earlier run of this file.
    IF EXISTS (SELECT FROM pg_class WHERE relowner IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole))
        OR EXISTS (SELECT FROM pg_namespace WHERE nspowner IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole))
        OR EXISTS (SELECT FROM pg_type WHERE typowner IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole))
        OR EXISTS (SELECT FROM pg_database WHERE datdba IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole))
        OR EXISTS (SELECT FROM pg_tablespace WHERE spcowner IN ('grading_sandbox'::regrole, 'grading_sandbox_fn'::regrole))
        OR EXISTS (SELECT FROM pg_proc WHERE proowner = 'grading_sandbox'::regrole)
        OR EXISTS (SELECT FROM pg_proc WHERE proowner = 'grading_sandbox_fn'::regrole
                   AND oid NOT IN ('grading.sandbox_claim()'::regprocedure,
                                   'grading.sandbox_extend(uuid, uuid)'::regprocedure,
                                   'grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb)'::regprocedure)) THEN
        RAISE EXCEPTION 'A sandbox role owns objects, and an owner has every right on them. Nothing was changed. Give them to the owner (REASSIGN OWNED BY <role> TO <owner>), then run the file again.';
    END IF;
END
$$;

ALTER ROLE grading_sandbox LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;
ALTER ROLE grading_sandbox_fn NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT;

REVOKE ALL ON ALL TABLES IN SCHEMA grading FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON SCHEMA grading FROM grading_sandbox, grading_sandbox_fn;
REVOKE ALL ON SCHEMA shared FROM grading_sandbox, grading_sandbox_fn;

-- The function owner: exactly what the function bodies read and write.
GRANT USAGE ON SCHEMA grading TO grading_sandbox_fn;
GRANT USAGE ON SCHEMA shared TO grading_sandbox_fn;
GRANT SELECT ON grading.job TO grading_sandbox_fn;
GRANT UPDATE (status, attempts, lease_owner, lease_expires_at, started_at, finished_at, error_code) ON grading.job TO grading_sandbox_fn;
GRANT SELECT ON grading.sandbox_limit TO grading_sandbox_fn;
GRANT INSERT ON shared.audit_log TO grading_sandbox_fn;
-- Submit: add results, never change or delete them. The SELECT columns serve ON CONFLICT and the
-- check that a row already there says the same as the call.
GRANT SELECT (id, version_id) ON grading.check_run TO grading_sandbox_fn;
GRANT INSERT, SELECT (check_run_id, check_key, check_name, check_arg, result, reason_code, evidence,
                     learner_originated, duration_ms) ON grading.submission_check TO grading_sandbox_fn;
GRANT INSERT, SELECT (version_id, source, text, truncated) ON grading.submission_excerpt TO grading_sandbox_fn;
GRANT INSERT, SELECT (version_id, kind, method_version, fingerprint, status) ON grading.similarity_fingerprint TO grading_sandbox_fn;

ALTER FUNCTION grading.sandbox_claim() OWNER TO grading_sandbox_fn;
ALTER FUNCTION grading.sandbox_extend(uuid, uuid) OWNER TO grading_sandbox_fn;
ALTER FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) OWNER TO grading_sandbox_fn;

-- The login: name the schema and run the three functions, nothing else.
GRANT USAGE ON SCHEMA grading TO grading_sandbox;
GRANT EXECUTE ON FUNCTION grading.sandbox_claim() TO grading_sandbox;
GRANT EXECUTE ON FUNCTION grading.sandbox_extend(uuid, uuid) TO grading_sandbox;
GRANT EXECUTE ON FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) TO grading_sandbox;

-- A login that can create temporary objects must not be able to put them where a definer function looks.
-- Every role has the right through PUBLIC, so it is taken from PUBLIC, for this database (guide, #112 8228859867).
-- The undo file must not give back a right that was already gone, so this file notes, on the owner role
-- and for this database only, that it was the one to take it away. A second run keeps the note.
DO $$
BEGIN
    IF EXISTS (SELECT FROM pg_database d, LATERAL aclexplode(coalesce(d.datacl, acldefault('d', d.datdba))) a
               WHERE d.datname = current_database() AND a.grantee = 0 AND a.privilege_type = 'TEMPORARY') THEN
        EXECUTE format('ALTER ROLE grading_sandbox_fn IN DATABASE %I SET learnops.revoked_temporary = %L',
                       current_database(), 'on');
    END IF;
    EXECUTE format('REVOKE TEMPORARY ON DATABASE %I FROM PUBLIC', current_database());
END
$$;

COMMIT;
