-- video.job: one row per run of the pipeline for a lesson; the persistent job queue (design Q1).
CREATE TABLE video.job (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id        uuid        REFERENCES video.lesson (id),
    kind             text        NOT NULL,
    state            text        NOT NULL,
    pipeline_version text,
    attempts         integer     NOT NULL DEFAULT 0,
    max_attempts     integer     NOT NULL,
    -- Back-off for retries and for an unreachable BigBlueButton (PRD C4.8).
    run_after        timestamptz NOT NULL DEFAULT now(),
    locked_by        text,
    locked_at        timestamptz,
    error_code       text,
    error_message    text,
    created_by_sub   text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    finished_at      timestamptz,
    CONSTRAINT job_kind_check CHECK (kind IN ('process', 'reprocess', 'bbb_intake', 'bbb_poll')),
    CONSTRAINT job_state_check CHECK (state IN ('queued', 'running', 'succeeded', 'failed')),
    -- Only a bbb_poll job has no lesson and no pipeline version (design section 5).
    CONSTRAINT job_lesson_unless_poll CHECK ((kind = 'bbb_poll') = (lesson_id IS NULL)),
    CONSTRAINT job_version_unless_poll CHECK (kind = 'bbb_poll' OR pipeline_version IS NOT NULL),
    CONSTRAINT job_attempts_check CHECK (attempts >= 0 AND max_attempts >= 1)
);

-- A worker claims the next due job with SELECT ... FOR UPDATE SKIP LOCKED (design Q1).
CREATE INDEX job_claim_idx ON video.job (state, run_after);
CREATE INDEX job_lesson_idx ON video.job (lesson_id);
