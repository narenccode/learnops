-- video.lesson: one row per lesson folder (docs/design/video.md section 5, Q4, Q5, Q17).
-- No foreign key to shared.course_link: (iss, lti_context_id) are keys into it by value.
CREATE TABLE video.lesson (
    id                       uuid             PRIMARY KEY DEFAULT gen_random_uuid(),
    course_slug              text             NOT NULL,
    lesson_id                text             NOT NULL,
    lti_context_id           text             NOT NULL,
    iss                      text             NOT NULL,
    title                    text             NOT NULL,
    kind                     text             NOT NULL,
    source_ref               text,
    state                    text             NOT NULL,
    duration_s               double precision,
    pipeline_version         text,
    created_by_sub           text,
    created_at               timestamptz      NOT NULL DEFAULT now(),
    ready_at                 timestamptz,
    raw_deleted_at           timestamptz,
    removed_at               timestamptz,
    review_state             text             NOT NULL DEFAULT 'draft',
    pending_pipeline_version text,
    approved_by_sub          text,
    approved_at              timestamptz,
    CONSTRAINT lesson_course_lesson_key UNIQUE (course_slug, lesson_id),
    -- A BigBlueButton recording id; NULLs are distinct, so this is "unique where set".
    CONSTRAINT lesson_source_ref_key UNIQUE (source_ref),
    CONSTRAINT lesson_lesson_id_relative CHECK (video.is_relative_path(lesson_id)),
    CONSTRAINT lesson_kind_check CHECK (kind IN ('upload', 'bbb')),
    CONSTRAINT lesson_state_check CHECK (state IN ('uploading', 'queued', 'processing', 'ready', 'failed')),
    CONSTRAINT lesson_review_state_check CHECK (review_state IN ('draft', 'approved'))
);
