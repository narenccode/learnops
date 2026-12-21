-- Undo of grading_app_role.sql: takes every grant away and removes the role. Run it as the same owner.
-- Stop the Grading web service and workers first: a role with open connections cannot be dropped.

BEGIN;
REVOKE ALL ON ALL TABLES IN SCHEMA grading FROM grading_app;
REVOKE ALL ON ALL TABLES IN SCHEMA shared FROM grading_app;
REVOKE ALL ON SCHEMA grading FROM grading_app;
REVOKE ALL ON SCHEMA shared FROM grading_app;
DROP ROLE grading_app;
COMMIT;
