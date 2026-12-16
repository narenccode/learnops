-- grading.submission_excerpt: the learner's README or report, capped, kept as evidence and for the
-- judgement criteria (design §5.2, §9.5). Learner-originated text: escaped wherever shown, scrubbed
-- best-effort before storing, deleted by the retention job after expires_at (GRADING_RETENTION_DAYS).
CREATE TABLE grading.submission_excerpt (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id uuid        NOT NULL REFERENCES grading.submission_version (id),
    source     text        NOT NULL,
    text       text        NOT NULL,
    -- Cut at the cap (GRADING_EXCERPT_MAX_CHARS_*): never silent, the mentor is told (§9.5).
    truncated  boolean     NOT NULL DEFAULT false,
    created_at timestamptz NOT NULL DEFAULT now(),
    expires_at timestamptz NOT NULL,
    CONSTRAINT submission_excerpt_source_check CHECK (source IN ('readme', 'report')),
    CONSTRAINT submission_excerpt_one_per_source UNIQUE (version_id, source),
    CONSTRAINT submission_excerpt_expires_later CHECK (expires_at > created_at)
);

-- The retention job deletes what has expired.
CREATE INDEX submission_excerpt_expires_idx ON grading.submission_excerpt (expires_at);
