-- The Grading application role, least privilege (design §5.3 "Roles"; the guide on #112, 20 Dec 2026).
--
-- One login role for the web service, the workers and the commands. Run it as the owner of the
-- grading and shared tables (the account that ran the migrations), after every Grading migration:
--   psql "<the owner's connection>" -v ON_ERROR_STOP=1 -f modules/grading/db/grading_app_role.sql
-- There is no password in this file. Set it afterwards, privately, typing it at the prompt:
--   \password grading_app
-- Safe to run again: it checks the role, sets its attributes, takes every grant away and grants exactly this
-- list, in one transaction; if the role is not in a state it can fix, it stops and changes nothing.
-- A new table in a migration needs its line here (test_grading_app_role_static.py checks that).
-- Undo: grading_app_role_undo.sql.

BEGIN;

-- An existing role is checked, never trusted: membership in another role, members inheriting this role,
-- or an object, database or tablespace it owns could give it rights this file does not list, so it stops (and changes nothing).
-- Its attributes are set again below on every run (vnaags' review of #517).
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grading_app') THEN
        CREATE ROLE grading_app;
    END IF;
    IF EXISTS (SELECT FROM pg_auth_members WHERE member = 'grading_app'::regrole) THEN
        RAISE EXCEPTION 'grading_app is a member of another role, which can give it more rights than this file grants. Nothing was changed. Remove the membership (REVOKE <role> FROM grading_app), then run the file again.';
    END IF;
    IF EXISTS (SELECT FROM pg_auth_members WHERE roleid = 'grading_app'::regrole) THEN
        RAISE EXCEPTION 'another role is a member of grading_app and can inherit its grants. Nothing was changed. Remove the membership (REVOKE grading_app FROM <role>), then run the file again.';
    END IF;
    IF EXISTS (SELECT FROM pg_class WHERE relowner = 'grading_app'::regrole)
        OR EXISTS (SELECT FROM pg_namespace WHERE nspowner = 'grading_app'::regrole)
        OR EXISTS (SELECT FROM pg_proc WHERE proowner = 'grading_app'::regrole)
        OR EXISTS (SELECT FROM pg_type WHERE typowner = 'grading_app'::regrole)
        -- Databases and tablespaces are the cluster's, not this database's: an owned one counts as well
        -- (Shraddha's review of #517); REASSIGN OWNED gives these away too.
        OR EXISTS (SELECT FROM pg_database WHERE datdba = 'grading_app'::regrole)
        OR EXISTS (SELECT FROM pg_tablespace WHERE spcowner = 'grading_app'::regrole) THEN
        RAISE EXCEPTION 'grading_app owns a table, schema, function or type in this database, or a database or tablespace, and an owner has every right on it. Nothing was changed. Give the objects to the owner (REASSIGN OWNED BY grading_app TO <owner>, in each database it owns objects in), then run the file again.';
    END IF;
END
$$;

-- Exactly these attributes, also when the role existed with others: LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
-- NOREPLICATION NOBYPASSRLS INHERIT CONNECTION LIMIT -1. Only a wrong one is changed, because PostgreSQL asks
-- for a superuser whenever SUPERUSER, REPLICATION or BYPASSRLS is named; a role that has one of them can only be
-- set back by a superuser, and for anyone else the file then fails and changes nothing.
DO $$
DECLARE
    r pg_roles%ROWTYPE;
    fix text := '';
BEGIN
    SELECT * INTO r FROM pg_roles WHERE rolname = 'grading_app';
    IF NOT r.rolcanlogin THEN fix := fix || ' LOGIN'; END IF;
    IF r.rolsuper THEN fix := fix || ' NOSUPERUSER'; END IF;
    IF r.rolcreatedb THEN fix := fix || ' NOCREATEDB'; END IF;
    IF r.rolcreaterole THEN fix := fix || ' NOCREATEROLE'; END IF;
    IF r.rolreplication THEN fix := fix || ' NOREPLICATION'; END IF;
    IF r.rolbypassrls THEN fix := fix || ' NOBYPASSRLS'; END IF;
    IF NOT r.rolinherit THEN fix := fix || ' INHERIT'; END IF;
    IF r.rolconnlimit <> -1 THEN fix := fix || ' CONNECTION LIMIT -1'; END IF;
    IF fix <> '' THEN
        EXECUTE 'ALTER ROLE grading_app' || fix;
    END IF;
END
$$;

REVOKE ALL ON ALL TABLES IN SCHEMA grading FROM grading_app;
REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM grading_app;
REVOKE ALL ON SCHEMA grading FROM grading_app;
REVOKE ALL ON SCHEMA shared FROM grading_app;

-- USAGE only: the role can name the tables below, and can create nothing in either schema.
GRANT USAGE ON SCHEMA grading TO grading_app;
GRANT USAGE ON SCHEMA shared TO grading_app;

-- The job queue: queue, claim (FOR UPDATE SKIP LOCKED), lease, finish, cancel; retention empties
-- payload and requested_by of an ended job. Never a delete, never a change of type, key or course.
GRANT SELECT, INSERT ON grading.job TO grading_app;
GRANT UPDATE (status, attempts, lease_owner, lease_expires_at, started_at, finished_at, run_after, error_code, payload, requested_by) ON grading.job TO grading_app;
GRANT SELECT, INSERT ON grading.worker_heartbeat TO grading_app;
GRANT UPDATE (last_seen) ON grading.worker_heartbeat TO grading_app;

-- The mentor's one-time confirmation: added, never changed or deleted (an administrator undoes it).
GRANT SELECT, INSERT ON grading.assignment_key TO grading_app;
-- The fetch replaces a course's saved assignment list; the confirmation page reads it.
GRANT SELECT, INSERT, DELETE ON grading.course_assignment TO grading_app;
GRANT UPDATE (name, status, max_grade, criteria, seen_at) ON grading.course_assignment TO grading_app;

-- Written once by the fetch, the checks and the draft worker; only a version's state changes.
GRANT SELECT, INSERT ON grading.marking_table_snapshot TO grading_app;
GRANT SELECT, INSERT ON grading.submission_version TO grading_app;
GRANT UPDATE (state) ON grading.submission_version TO grading_app;
GRANT SELECT, INSERT ON grading.check_run TO grading_app;
GRANT SELECT, INSERT ON grading.draft_set TO grading_app;
-- A mentor's redraft marks the shown draft set discarded (web/redraft_route.py); never its drafts.
GRANT UPDATE (status, reason_code) ON grading.draft_set TO grading_app;
GRANT SELECT, INSERT ON grading.draft TO grading_app;

-- The retention command deletes expired excerpts and old check results (PRD C3.5, Q34).
GRANT SELECT, INSERT, DELETE ON grading.submission_excerpt TO grading_app;
GRANT SELECT, INSERT, DELETE ON grading.submission_check TO grading_app;
-- The fetch stores a report's fingerprint (hashes and line numbers only); retention deletes old ones.
GRANT SELECT, INSERT, DELETE ON grading.similarity_fingerprint TO grading_app;
-- The similarity worker stores each flagged pair once; retention deletes old flags.
GRANT SELECT, INSERT, DELETE ON grading.similarity_flag TO grading_app;
-- A mentor's acknowledgement (who and when), set once; the route never changes a score or a pair.
GRANT UPDATE (acknowledged_by, acknowledged_at) ON grading.similarity_flag TO grading_app;

-- Append-only: approvals are events, never changed or deleted (design §5.2; triggers refuse it too).
GRANT SELECT, INSERT ON grading.approval TO grading_app;
GRANT SELECT, INSERT ON grading.write_attempt TO grading_app;
GRANT UPDATE (status, error_code, finished_at) ON grading.write_attempt TO grading_app;

-- No grant yet: no code uses these tables. The pull request that first reads or writes one adds its line here.

-- The sandbox host's cap and lease length: only the database owner changes them (design §9.2.6).
-- No grant yet: grading.sandbox_limit

-- Shared tables: read the course links; add to the audit log and the model call log, never read them.
GRANT SELECT ON shared.course_link TO grading_app;
GRANT INSERT ON shared.audit_log TO grading_app;
GRANT INSERT ON shared.model_calls TO grading_app;
-- The call logger's INSERT ... RETURNING id needs SELECT on that one column; no other column is readable.
GRANT SELECT (id) ON shared.model_calls TO grading_app;
-- The hosted budget guard (design §4.2) reads the recorded spend through this one function, which sums
-- the cost with the owner's rights: the role still cannot read cost_estimate. Needs shared migration 0004.
REVOKE ALL ON FUNCTION shared.hosted_spend_usd() FROM grading_app;
GRANT EXECUTE ON FUNCTION shared.hosted_spend_usd() TO grading_app;
REVOKE ALL ON FUNCTION shared.hosted_unreconciled_attempts() FROM grading_app;
GRANT EXECUTE ON FUNCTION shared.hosted_unreconciled_attempts() TO grading_app;

COMMIT;
