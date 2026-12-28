-- The sandbox host's third function (design §9.2.6): hand in the results of a claimed check job. One
-- call, one transaction. Anything that does not fit is refused whole and recorded in the audit log.

-- Set by the database owner, like the claim cap: a sandbox host cannot choose them.
ALTER TABLE grading.sandbox_limit
    ADD COLUMN readme_max_chars integer NOT NULL DEFAULT 4000 CHECK (readme_max_chars BETWEEN 1 AND 100000),
    ADD COLUMN retention_days integer NOT NULL DEFAULT 30 CHECK (retention_days BETWEEN 1 AND 3650);

-- A check job's payload, as the function reads it (private to Grading):
--   {"check_run": "<uuid>", "repo_url": "https://...",
--    "checks": [{"key": "1.2", "name": "repo_file", "arg": "README.md"}]}
-- p_results: [{"key", "result", "reason_code", "evidence", "duration_ms"}], one per listed check.
-- p_readme: {"text", "truncated"}, already scrubbed by the worker. p_fingerprint:
-- {"method_version", "status", "value"}. Returns 'ok', or why nothing was stored.
CREATE FUNCTION grading.sandbox_submit(
    p_job uuid,
    p_token uuid,
    p_results jsonb,
    p_clone_outcome text,
    p_readme jsonb DEFAULT NULL,
    p_fingerprint jsonb DEFAULT NULL
)
    RETURNS text
    LANGUAGE plpgsql
    SECURITY DEFINER
    SET search_path = pg_catalog, grading
AS $$
DECLARE
    cap grading.sandbox_limit%ROWTYPE;
    held grading.job%ROWTYPE;
    run uuid;
    listed jsonb;
    host text;
    refusal text;
BEGIN
    SELECT * INTO held FROM grading.job AS j
    WHERE j.id = p_job AND j.type = 'check' AND j.status = 'running'
      AND j.lease_owner = 'sandbox:' || p_token::text
      AND j.lease_expires_at > pg_catalog.now()
    FOR UPDATE;
    IF NOT FOUND THEN
        refusal := 'lease_not_held';
    ELSE
        SELECT * INTO STRICT cap FROM grading.sandbox_limit;
        listed := held.payload -> 'checks';
        SELECT c.id INTO run FROM grading.check_run AS c
        WHERE c.id::text = held.payload ->> 'check_run' AND c.version_id = held.version_id;
        IF run IS NULL OR pg_catalog.jsonb_typeof(listed) IS DISTINCT FROM 'array' THEN
            refusal := 'bad_payload';
        ELSIF p_clone_outcome IS NULL OR p_clone_outcome !~ '^[a-z][a-z0-9_]{0,63}$' THEN
            refusal := 'bad_clone_outcome';
        ELSIF pg_catalog.jsonb_typeof(p_results) IS DISTINCT FROM 'array'
            OR pg_catalog.jsonb_array_length(p_results) <> pg_catalog.jsonb_array_length(listed) THEN
            refusal := 'wrong_checks';
        -- Each value is tested for its type before it is used, so a bad call is refused, not an error.
        ELSIF EXISTS (
            SELECT FROM pg_catalog.jsonb_array_elements(p_results) AS r(item)
            WHERE pg_catalog.jsonb_typeof(r.item) IS DISTINCT FROM 'object'
               OR pg_catalog.jsonb_typeof(r.item -> 'key') IS DISTINCT FROM 'string'
               OR COALESCE(r.item ->> 'result', '') NOT IN ('pass', 'fail', 'error')
               OR (r.item ->> 'result' = 'pass') IS DISTINCT FROM (r.item ->> 'reason_code' IS NULL)
               OR COALESCE(r.item ->> 'reason_code', 'none') !~ '^[a-z][a-z0-9_]{0,63}$'
               OR pg_catalog.jsonb_typeof(r.item -> 'evidence') IS DISTINCT FROM 'string'
               OR pg_catalog.char_length(r.item ->> 'evidence') > 500
               OR pg_catalog.jsonb_typeof(r.item -> 'duration_ms') IS DISTINCT FROM 'number'
               OR (r.item ->> 'duration_ms') !~ '^[0-9]{1,7}$'
        ) THEN
            refusal := 'bad_result';
        -- Same number, and every listed key answered: so no other key and no key twice.
        ELSIF EXISTS (
            SELECT FROM pg_catalog.jsonb_array_elements(listed) AS l(item)
            WHERE NOT EXISTS (SELECT FROM pg_catalog.jsonb_array_elements(p_results) AS r(item)
                              WHERE r.item ->> 'key' = l.item ->> 'key')
        ) THEN
            refusal := 'wrong_checks';
        ELSIF p_readme IS NOT NULL AND (
            pg_catalog.jsonb_typeof(p_readme -> 'text') IS DISTINCT FROM 'string'
            OR pg_catalog.jsonb_typeof(p_readme -> 'truncated') IS DISTINCT FROM 'boolean'
            OR pg_catalog.char_length(p_readme ->> 'text') > cap.readme_max_chars
        ) THEN
            refusal := 'bad_readme';
        ELSIF p_fingerprint IS NOT NULL AND (
            pg_catalog.jsonb_typeof(p_fingerprint -> 'method_version') IS DISTINCT FROM 'string'
            OR pg_catalog.char_length(p_fingerprint ->> 'method_version') NOT BETWEEN 1 AND 64
            OR COALESCE(p_fingerprint ->> 'status', '') NOT IN ('ok', 'not_checked')
            OR pg_catalog.jsonb_typeof(p_fingerprint -> 'value') IS DISTINCT FROM 'object'
            OR (p_fingerprint ->> 'status' <> 'ok' AND p_fingerprint -> 'value' <> '{}'::jsonb)
            OR pg_catalog.octet_length(p_fingerprint ->> 'value') > 262144
        ) THEN
            refusal := 'bad_fingerprint';
        END IF;
    END IF;

    IF refusal IS NULL THEN
        -- A block of its own: a conflict takes back every insert made here.
        BEGIN
        -- Name and argument come from the job, never from the caller; all evidence is learner-controlled.
        INSERT INTO grading.submission_check (check_run_id, check_key, check_name, check_arg, result,
                                              reason_code, evidence, learner_originated, duration_ms)
        SELECT run, l.item ->> 'key', l.item ->> 'name', l.item ->> 'arg', r.item ->> 'result',
               r.item ->> 'reason_code', r.item ->> 'evidence', true, (r.item ->> 'duration_ms')::integer
        FROM pg_catalog.jsonb_array_elements(listed) AS l(item)
        JOIN pg_catalog.jsonb_array_elements(p_results) AS r(item) ON r.item ->> 'key' = l.item ->> 'key'
        ON CONFLICT (check_run_id, check_key) DO NOTHING;

        IF p_readme IS NOT NULL THEN
            INSERT INTO grading.submission_excerpt (version_id, source, text, truncated, expires_at)
            VALUES (held.version_id, 'readme', p_readme ->> 'text', (p_readme ->> 'truncated')::boolean,
                    pg_catalog.now() + pg_catalog.make_interval(days => cap.retention_days))
            ON CONFLICT (version_id, source) DO NOTHING;
        END IF;
        IF p_fingerprint IS NOT NULL THEN
            INSERT INTO grading.similarity_fingerprint (version_id, kind, method_version, fingerprint, status)
            VALUES (held.version_id, 'code', p_fingerprint ->> 'method_version', p_fingerprint -> 'value',
                    p_fingerprint ->> 'status')
            ON CONFLICT (version_id, kind, method_version) DO NOTHING;
        END IF;

            -- A row that was already there is accepted only if it says what this call says. Looked at
            -- after the inserts, so a row added at the same moment is seen too.
            IF EXISTS (
                SELECT FROM pg_catalog.jsonb_array_elements(listed) AS l(item)
                JOIN pg_catalog.jsonb_array_elements(p_results) AS r(item)
                    ON r.item ->> 'key' = l.item ->> 'key'
                WHERE NOT EXISTS (
                    SELECT FROM grading.submission_check AS s
                    WHERE s.check_run_id = run AND s.check_key = l.item ->> 'key'
                      AND s.check_name = l.item ->> 'name'
                      AND s.check_arg IS NOT DISTINCT FROM l.item ->> 'arg'
                      AND s.result = r.item ->> 'result'
                      AND s.reason_code IS NOT DISTINCT FROM r.item ->> 'reason_code'
                      AND s.evidence = r.item ->> 'evidence'
                      AND s.learner_originated
                      AND s.duration_ms = (r.item ->> 'duration_ms')::integer)
            ) OR (p_readme IS NOT NULL AND NOT EXISTS (
                SELECT FROM grading.submission_excerpt AS e
                WHERE e.version_id = held.version_id AND e.source = 'readme'
                  AND e.text = p_readme ->> 'text'
                  AND e.truncated = (p_readme ->> 'truncated')::boolean)
            ) OR (p_fingerprint IS NOT NULL AND NOT EXISTS (
                SELECT FROM grading.similarity_fingerprint AS f
                WHERE f.version_id = held.version_id AND f.kind = 'code'
                  AND f.method_version = p_fingerprint ->> 'method_version'
                  AND f.fingerprint = p_fingerprint -> 'value'
                  AND f.status = p_fingerprint ->> 'status')
            ) THEN
                RAISE SQLSTATE 'GS001';
            END IF;
        EXCEPTION WHEN SQLSTATE 'GS001' THEN
            refusal := 'conflict';
        END;
    END IF;

    -- A refusal returns, not raises: an exception would roll the audit row back with everything else.
    IF refusal IS NOT NULL THEN
        INSERT INTO shared.audit_log (module, actor, action, object_ids)
        VALUES ('grading', 'system:sandbox', 'sandbox.submit_refused',
                pg_catalog.jsonb_build_object('job', p_job, 'reason', refusal));
        RETURN refusal;
    END IF;

    -- The host name only, taken from the job: never the URL, which can carry the learner's user name.
    host := pg_catalog.lower(pg_catalog.substring(held.payload ->> 'repo_url',
                                                  '^https://(?:[^/@?#]*@)?([^/:@?#]+)'));
    INSERT INTO shared.audit_log (module, actor, action, object_ids)
    VALUES ('grading', 'system:sandbox', 'sandbox.clone',
            pg_catalog.jsonb_build_object('job', p_job, 'host', host, 'outcome', p_clone_outcome));

    UPDATE grading.job AS j
    SET status = 'done', lease_owner = NULL, lease_expires_at = NULL, finished_at = pg_catalog.now()
    WHERE j.id = p_job;
    RETURN 'ok';
END;
$$;

REVOKE ALL ON FUNCTION grading.sandbox_submit(uuid, uuid, jsonb, text, jsonb, jsonb) FROM PUBLIC;
