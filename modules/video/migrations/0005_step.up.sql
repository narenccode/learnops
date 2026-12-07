-- video.step: one row per step of a job (docs/design/video.md section 5).
CREATE TABLE video.step (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id        uuid        NOT NULL REFERENCES video.job (id),
    name          text        NOT NULL,
    state         text        NOT NULL,
    attempts      integer     NOT NULL DEFAULT 0,
    error_code    text,
    error_message text,
    started_at    timestamptz,
    finished_at   timestamptz,
    -- Also serves as the index on job_id.
    CONSTRAINT step_job_name_key UNIQUE (job_id, name),
    CONSTRAINT step_name_check CHECK (name IN ('validate', 'transcode', 'poster', 'extract_audio',
        'transcribe', 'chapters', 'summary', 'slides', 'manifest', 'publish')),
    CONSTRAINT step_state_check CHECK (state IN ('pending', 'running', 'succeeded', 'failed', 'skipped')),
    CONSTRAINT step_attempts_check CHECK (attempts >= 0)
);
