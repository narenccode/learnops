-- The Grading application role, least privilege (design §5.3 "Roles"; the guide on #112, 20 Dec 2026).
--
-- One login role for the web service, the workers and the commands. Run it as the owner of the
-- grading and shared tables (the account that ran the migrations), after every Grading migration:
--   psql "<the owner's connection>" -v ON_ERROR_STOP=1 -f modules/grading/db/grading_app_role.sql
-- There is no password in this file. Set it afterwards, privately, typing it at the prompt:
--   \password grading_app
-- Safe to run again: it takes every grant away, then grants exactly this list, in one transaction.
-- A new table in a migration needs its line here (test_grading_app_role_static.py checks that).
-- Undo: grading_app_role_undo.sql.

BEGIN;

DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'grading_app') THEN
        CREATE ROLE grading_app LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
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

-- Read only: the confirmation page that writes it is not built yet (it adds its own grant).
GRANT SELECT ON grading.assignment_key TO grading_app;

-- Written once by the fetch, the checks and the draft worker; only a version's state changes.
GRANT SELECT, INSERT ON grading.marking_table_snapshot TO grading_app;
GRANT SELECT, INSERT ON grading.submission_version TO grading_app;
GRANT UPDATE (state) ON grading.submission_version TO grading_app;
GRANT SELECT, INSERT ON grading.check_run TO grading_app;
GRANT SELECT, INSERT ON grading.draft_set TO grading_app;
GRANT SELECT, INSERT ON grading.draft TO grading_app;

-- The retention command deletes expired excerpts and old check results (PRD C3.5, Q34).
GRANT SELECT, INSERT, DELETE ON grading.submission_excerpt TO grading_app;
GRANT SELECT, INSERT, DELETE ON grading.submission_check TO grading_app;

-- Append-only: approvals are events, never changed or deleted (design §5.2; triggers refuse it too).
GRANT SELECT, INSERT ON grading.approval TO grading_app;
GRANT SELECT, INSERT ON grading.write_attempt TO grading_app;
GRANT UPDATE (status, error_code, finished_at) ON grading.write_attempt TO grading_app;

-- No grant yet: no code uses these tables. The pull request that first reads or writes one adds its line here.
-- No grant yet: grading.similarity_fingerprint
-- No grant yet: grading.similarity_flag

-- Shared tables: read the course links; add to the audit log and the model call log, never read them.
GRANT SELECT ON shared.course_link TO grading_app;
GRANT INSERT ON shared.audit_log TO grading_app;
GRANT INSERT ON shared.model_calls TO grading_app;
-- The call logger's INSERT ... RETURNING id needs SELECT on that one column; no other column is readable.
GRANT SELECT (id) ON shared.model_calls TO grading_app;

COMMIT;
