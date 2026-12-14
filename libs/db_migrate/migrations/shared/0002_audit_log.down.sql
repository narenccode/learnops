-- Deletes every audit entry. Back the table up first (README).
DROP TABLE shared.audit_log;
DROP FUNCTION shared.refuse_audit_update();
