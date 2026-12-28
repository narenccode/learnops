-- Removes the spend function. Any role granted EXECUTE on it loses that grant with it.
-- Without it a service that uses PostgresSpendSource refuses every hosted call (fail closed).
DROP FUNCTION shared.hosted_unreconciled_attempts();
DROP TABLE shared.hosted_reconciliation;
DROP FUNCTION shared.hosted_spend_usd();
