-- grading.job: the persistent job queue of every grading worker (design §5.2, §5.3; PRD C3.5).
-- Workers claim a row with SELECT ... FOR UPDATE SKIP LOCKED: status 'queued' and run_after due, or
-- status 'running' with an expired lease. The queue code is not built yet.
CREATE TABLE grading.job (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    -- One grading execution (design §5.3 "Run identity", Q70); every other row reaches it here.
    run_id           uuid        NOT NULL,
    type             text        NOT NULL,
    -- The registered Moodle platform, e.g. 'moodle53' (design §5.1).
    site_id          text        NOT NULL CHECK (site_id <> ''),
    moodle_course_id bigint      NOT NULL CHECK (moodle_course_id > 0),
    -- The submission version a job is about. Its foreign key to grading.submission_version comes
    -- with that table, in a later migration.
    version_id       uuid,
    -- What design §5.3 lists per type. Learner-originated (docs/data-map.md): an http_check job
    -- holds the learner's demo link; a check job holds the learner's repository URL (which often
    -- carries their user name) with the resolved commands, image key, limits and the report's word
    -- count (§9.2). Never a token, a file or a submission text.
    payload          jsonb       NOT NULL DEFAULT '{}'::jsonb,
    status           text        NOT NULL DEFAULT 'queued',
    attempts         integer     NOT NULL DEFAULT 0,
    max_attempts     integer     NOT NULL,
    run_after        timestamptz NOT NULL DEFAULT now(),
    lease_owner      text        CHECK (lease_owner <> ''),
    lease_expires_at timestamptz,
    -- Queuing the same key returns the existing job (design §5.3).
    idempotency_key  text        NOT NULL UNIQUE,
    error_code       text        CHECK (error_code <> ''),
    -- The LTI sub of the mentor who asked (pseudonymous), or the command line's own name.
    requested_by     text        CHECK (requested_by <> ''),
    created_at       timestamptz NOT NULL DEFAULT now(),
    started_at       timestamptz,
    finished_at      timestamptz,
    CONSTRAINT job_type_check CHECK (type IN ('fetch', 'check', 'http_check', 'draft', 'similarity', 'write')),
    CONSTRAINT job_status_check CHECK (status IN ('queued', 'running', 'done', 'failed', 'cancelled')),
    CONSTRAINT job_key_names_its_type CHECK (starts_with(idempotency_key, type || ':')),
    CONSTRAINT job_attempts_check CHECK (attempts >= 0 AND max_attempts >= 1),
    -- A write runs once (design §5.3; B4 R8, R11): if its worker dies, the attempt is 'unknown' and
    -- the mentor decides. max_attempts 1 alone does not stop a second claim, so attempts is capped
    -- too: a claim adds 1, so a second claim of a write is refused here (review on #404).
    CONSTRAINT job_write_runs_once CHECK (type <> 'write' OR max_attempts = 1),
    CONSTRAINT job_write_single_attempt CHECK (type <> 'write' OR attempts <= 1),
    CONSTRAINT job_lease_whole CHECK ((lease_owner IS NULL) = (lease_expires_at IS NULL)),
    CONSTRAINT job_running_has_lease CHECK (status <> 'running' OR lease_owner IS NOT NULL),
    -- Only fetch and similarity are not about one submission version (design §5.3 table).
    CONSTRAINT job_version_by_type CHECK ((type IN ('fetch', 'similarity')) = (version_id IS NULL)),
    CONSTRAINT job_payload_object CHECK (jsonb_typeof(payload) = 'object'),
    CONSTRAINT job_finished_when_ended CHECK ((status IN ('done', 'failed', 'cancelled')) = (finished_at IS NOT NULL))
);

-- Claiming (design §5.3): a queued job that is due, or a running one whose lease has expired.
CREATE INDEX job_claim_idx ON grading.job (status, run_after);
CREATE INDEX job_lease_idx ON grading.job (status, lease_expires_at);
CREATE INDEX job_run_idx ON grading.job (run_id);
