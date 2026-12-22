-- What the sandbox host may do in the database (design §9.2.6; guide, Q62, 20 Dec 2026): claim one check
-- job and extend its lease, through SECURITY DEFINER functions, with no table grant. Nothing calls them
-- until the sandbox worker exists. Roles and grants: modules/grading/db/grading_sandbox_role.sql.

-- One row, changed only by the database owner (on the tools host), never by an argument of a call, so a
-- compromised sandbox host cannot raise its own cap.
CREATE TABLE grading.sandbox_limit (
    single         boolean PRIMARY KEY DEFAULT true CHECK (single),
    -- GRADING_SANDBOX_MAX_CONCURRENT (design §6.3): check jobs the sandbox host may hold at once.
    max_concurrent integer NOT NULL DEFAULT 2 CHECK (max_concurrent BETWEEN 0 AND 32),
    lease_s        integer NOT NULL DEFAULT 120 CHECK (lease_s BETWEEN 10 AND 3600)
);
INSERT INTO grading.sandbox_limit DEFAULT VALUES;

-- The oldest due check job, now leased under a random token, or no row (nothing due, or the cap is
-- reached). The lease owner is 'sandbox:<token>', so only the holder of the token can extend it.
CREATE FUNCTION grading.sandbox_claim()
    RETURNS TABLE (job_id uuid, lease_token uuid, payload jsonb, lease_s integer)
    LANGUAGE plpgsql
    SECURITY DEFINER
    SET search_path = pg_catalog, grading
AS $$
DECLARE
    cap grading.sandbox_limit%ROWTYPE;
    due grading.job%ROWTYPE;
    token uuid;
BEGIN
    -- With an older snapshot the count below could miss a claim another session has just committed.
    IF pg_catalog.current_setting('transaction_isolation') <> 'read committed' THEN
        RAISE EXCEPTION 'sandbox_claim needs READ COMMITTED';
    END IF;
    -- One claim at a time, so two sessions cannot both take the last place under the cap.
    PERFORM pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtext('grading.sandbox_claim'));
    SELECT * INTO STRICT cap FROM grading.sandbox_limit;
    IF (SELECT pg_catalog.count(*) FROM grading.job AS j
        WHERE j.type = 'check' AND j.status = 'running' AND j.lease_expires_at > pg_catalog.now()
          AND pg_catalog.starts_with(j.lease_owner, 'sandbox:')) >= cap.max_concurrent THEN
        RETURN;
    END IF;
    LOOP
        SELECT * INTO due FROM grading.job AS j
        WHERE j.type = 'check'
          AND ((j.status = 'queued' AND j.run_after <= pg_catalog.now())
            OR (j.status = 'running' AND j.lease_expires_at < pg_catalog.now()))
        ORDER BY j.run_after, j.created_at
        LIMIT 1
        FOR UPDATE SKIP LOCKED;
        IF NOT FOUND THEN
            RETURN;
        END IF;
        EXIT WHEN due.status = 'queued' OR due.attempts < due.max_attempts;
        -- Its lease expired and no attempt is left: it fails, as in the queue (design §5.3).
        UPDATE grading.job AS j
        SET status = 'failed', error_code = 'attempts_exhausted', lease_owner = NULL,
            lease_expires_at = NULL, finished_at = pg_catalog.now()
        WHERE j.id = due.id;
        INSERT INTO shared.audit_log (module, actor, action, object_ids)
        VALUES ('grading', 'system:sandbox', 'job.failed', pg_catalog.jsonb_build_object(
            'job', due.id, 'site', due.site_id, 'course', due.moodle_course_id,
            'attempt', due.attempts, 'error', 'attempts_exhausted'));
    END LOOP;
    token := pg_catalog.gen_random_uuid();
    UPDATE grading.job AS j
    SET status = 'running', attempts = j.attempts + 1, lease_owner = 'sandbox:' || token::text,
        lease_expires_at = pg_catalog.now() + pg_catalog.make_interval(secs => cap.lease_s),
        started_at = COALESCE(j.started_at, pg_catalog.now())
    WHERE j.id = due.id;
    RETURN QUERY SELECT due.id, token, due.payload, cap.lease_s;
END;
$$;

-- True when the lease was extended; false for a wrong token, an expired lease or an ended job.
CREATE FUNCTION grading.sandbox_extend(p_job uuid, p_token uuid)
    RETURNS boolean
    LANGUAGE plpgsql
    SECURITY DEFINER
    SET search_path = pg_catalog, grading
AS $$
BEGIN
    UPDATE grading.job AS j
    SET lease_expires_at = pg_catalog.now() + pg_catalog.make_interval(
            secs => (SELECT l.lease_s FROM grading.sandbox_limit AS l))
    WHERE j.id = p_job AND j.type = 'check' AND j.status = 'running'
      AND j.lease_owner = 'sandbox:' || p_token::text
      AND j.lease_expires_at > pg_catalog.now();
    RETURN FOUND;
END;
$$;

-- A new function is executable by everyone until this runs, so it is here and not in the role file.
REVOKE ALL ON FUNCTION grading.sandbox_claim() FROM PUBLIC;
REVOKE ALL ON FUNCTION grading.sandbox_extend(uuid, uuid) FROM PUBLIC;
