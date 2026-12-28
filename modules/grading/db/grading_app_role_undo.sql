-- Undo of grading_app_role.sql: takes every grant away and removes the role. Run it as the same owner.
-- Stop the Grading web service and workers first: a role with open connections cannot be dropped.

BEGIN;
REVOKE ALL ON ALL TABLES IN SCHEMA grading FROM grading_app;
REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM grading_app;
REVOKE ALL ON SCHEMA grading FROM grading_app;
REVOKE ALL ON SCHEMA shared FROM grading_app;
-- The function exists only while shared migration 0004 is applied; run this undo before reverting it.
DO $$
BEGIN
    IF to_regprocedure('shared.hosted_spend_usd()') IS NOT NULL THEN
        REVOKE ALL ON FUNCTION shared.hosted_spend_usd() FROM grading_app;
        REVOKE ALL ON FUNCTION shared.hosted_unreconciled_attempts() FROM grading_app;
    END IF;
END
$$;
DROP ROLE grading_app;
COMMIT;
