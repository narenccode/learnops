-- video.upload: one row per file of a lesson (docs/design/video.md section 5).
CREATE TABLE video.upload (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id        uuid        NOT NULL REFERENCES video.lesson (id),
    tus_id           text        NOT NULL,
    role             text        NOT NULL,
    size_bytes       bigint      NOT NULL,
    offset_bytes     bigint      NOT NULL DEFAULT 0,
    -- Relative to the storage root (C-08).
    storage_key      text        NOT NULL,
    state            text        NOT NULL,
    iss              text        NOT NULL,
    lti_context_id   text        NOT NULL,
    -- Null for BigBlueButton intake files.
    uploaded_by_sub  text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    completed_at     timestamptz,
    last_activity_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT upload_tus_id_key UNIQUE (tus_id),
    CONSTRAINT upload_storage_key_relative CHECK (video.is_relative_path(storage_key)),
    CONSTRAINT upload_role_check CHECK (role IN ('main', 'camera', 'screen')),
    CONSTRAINT upload_state_check CHECK (state IN ('in_progress', 'complete', 'aborted')),
    CONSTRAINT upload_offset_within_size CHECK (offset_bytes >= 0 AND offset_bytes <= size_bytes)
);

-- Finds a user's unfinished uploads after a relaunch (design section 5, "Resuming an upload").
CREATE INDEX upload_resume_idx ON video.upload (iss, uploaded_by_sub, lti_context_id);
CREATE INDEX upload_lesson_idx ON video.upload (lesson_id);
