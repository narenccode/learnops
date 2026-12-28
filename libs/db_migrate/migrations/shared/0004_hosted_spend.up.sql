-- shared.hosted_spend_usd(): the hosted model spend recorded so far, for the budget guard
-- (grading design §4.2; PRD A15.5, FR-M-03). Owned by Module 3 (the B5 owner), like shared.model_calls.
--
-- A service's account may only INSERT into shared.model_calls (and read the id it just wrote), so it
-- cannot sum the cost itself. This function runs with the owner's rights and returns that one number
-- and nothing else. It counts every hosted attempt, a failed one too, because the provider bills it.
-- A hosted attempt with an unknown cost (NULL, decision 0001 #1) adds nothing to the total, so the total
-- is then a lower bound; shared.hosted_unreconciled_attempts() below counts those attempts so the guard
-- can refuse until someone has compared them with the provider's bill.
CREATE FUNCTION shared.hosted_spend_usd()
    RETURNS numeric
    LANGUAGE sql
    STABLE
    SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
AS $$
    SELECT COALESCE(sum(cost_estimate), 0)
      FROM shared.model_calls
     WHERE provider = 'hosted'
$$;

-- PostgreSQL lets everyone call a new function; only the accounts that are granted it may call this
-- one. Each module's role file grants EXECUTE to its own account (grading_app_role.sql).
REVOKE ALL ON FUNCTION shared.hosted_spend_usd() FROM PUBLIC;

-- Hosted attempts logged with an unknown cost since the last reconciliation. A request that was sent and
-- came back with no usage, or failed after the provider may have received it, may have been billed
-- although its cost is NULL, so the total above cannot show it (review on #586). While this count is
-- above 0 the guard refuses every hosted call. An operator compares those attempts with the provider's
-- bill and then records a reconciliation (README, "Unknown-cost attempts"):
--     INSERT INTO shared.hosted_reconciliation (note) VALUES ('checked against the provider bill');
-- Services cannot write that table: it has no grants, and only the owner's account may insert.
CREATE TABLE shared.hosted_reconciliation (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    reconciled_at timestamptz NOT NULL DEFAULT now(),
    note          text        CHECK (char_length(note) <= 200)
);

CREATE FUNCTION shared.hosted_unreconciled_attempts()
    RETURNS bigint
    LANGUAGE sql
    STABLE
    SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
AS $$
    SELECT count(*)
      FROM shared.model_calls
     WHERE provider = 'hosted'
       AND cost_estimate IS NULL
       AND created_at > COALESCE((SELECT max(reconciled_at) FROM shared.hosted_reconciliation),
                                 '-infinity'::timestamptz)
$$;

REVOKE ALL ON FUNCTION shared.hosted_unreconciled_attempts() FROM PUBLIC;
