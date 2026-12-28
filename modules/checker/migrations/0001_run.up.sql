-- The Course Checker's runs (PRD §C2.5 `checker.run`; docs/design/checker.md §5.1).
CREATE SCHEMA checker;

CREATE TABLE checker.run (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    -- {"kind": "package"|"mbz", "name": file name, "upload": name in CHECKER_UPLOAD_DIR or null}.
    -- Names only, never a path or an address (PRD C-08): no other key, and every value is text.
    -- CASE, because removing keys from something that is not an object is an error.
    input          jsonb       NOT NULL CHECK (
        CASE WHEN jsonb_typeof(input) = 'object' THEN
            input - 'kind' - 'name' - 'upload' = '{}'::jsonb
            AND coalesce(jsonb_typeof(input->'kind') = 'string'
                         AND input->>'kind' IN ('package', 'mbz'), false)
            AND coalesce(jsonb_typeof(input->'name') = 'string'
                         AND input->>'name' ~ '^[^/\\]+$'
                         AND input->>'name' NOT IN ('.', '..')
                         AND length(input->>'name') <= 255
                         AND input->>'name' !~ '[[:cntrl:]\u202a-\u202e\u2066-\u2069]', false)
            AND coalesce(jsonb_typeof(input->'upload'), 'null') IN ('null', 'string')
            AND coalesce(input->>'upload' ~ '^[A-Za-z0-9._-]+$'
                         AND input->>'upload' NOT IN ('.', '..'), input->>'upload' IS NULL)
        ELSE false END
    ),
    version        text        NOT NULL CHECK (version <> ''),
    results        jsonb,
    -- The course and mentor of a web run, from the LTI session; all null otherwise. A context id
    -- means nothing without its issuer. No name, no email (B3 §10.1).
    lti_iss        text        CHECK (lti_iss <> ''),
    lti_context    text        CHECK (lti_context <> ''),
    started_by_sub text        CHECK (started_by_sub <> ''),
    run_date       date        NOT NULL,
    status         text        NOT NULL DEFAULT 'queued'
                   CHECK (status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled')),
    created_at     timestamptz NOT NULL DEFAULT clock_timestamp(),
    CONSTRAINT run_owner_complete
        CHECK (num_nulls(lti_iss, lti_context, started_by_sub) IN (0, 3)),
    CONSTRAINT run_success_has_results CHECK (status <> 'succeeded' OR results IS NOT NULL)
);

CREATE INDEX run_course ON checker.run (lti_iss, lti_context, created_at DESC);
CREATE INDEX run_queued ON checker.run (created_at) WHERE status = 'queued';
