-- video.checkpoint: AI-drafted checkpoint questions, one row per lesson, revision and chapter
-- (FR-V-14, Release 5; docs/design/video.md section 15.4). A draft is never published: only an
-- approved row reaches cues.json and the download.
CREATE TABLE video.checkpoint (
    id              uuid             PRIMARY KEY DEFAULT gen_random_uuid(),
    lesson_id       uuid             NOT NULL REFERENCES video.lesson (id),
    -- Starts at 1; a re-processed lesson gets the next one, so an idnumber is never reused (B1.2 rule 6).
    revision        integer          NOT NULL,
    chapter_number  integer          NOT NULL,
    chapter_start   double precision NOT NULL,
    chapter_end     double precision NOT NULL,
    title           text             NOT NULL,
    -- The Moodle activity idnumber of the cue's `ref`: lowercase letters and digits, single hyphens.
    idnumber        text             NOT NULL,
    questions       jsonb            NOT NULL DEFAULT '[]'::jsonb,
    state           text             NOT NULL DEFAULT 'draft',
    approved_by_sub text,
    approved_at     timestamptz,
    created_at      timestamptz      NOT NULL DEFAULT now(),
    updated_at      timestamptz      NOT NULL DEFAULT now(),
    -- Also serves as the index on lesson_id.
    CONSTRAINT checkpoint_lesson_revision_chapter_key UNIQUE (lesson_id, revision, chapter_number),
    CONSTRAINT checkpoint_state_check CHECK (state IN ('draft', 'approved', 'dropped', 'stale')),
    CONSTRAINT checkpoint_revision_check CHECK (revision >= 1),
    CONSTRAINT checkpoint_chapter_number_check CHECK (chapter_number BETWEEN 1 AND 99),
    CONSTRAINT checkpoint_times_check CHECK (chapter_start >= 0 AND chapter_end > chapter_start),
    CONSTRAINT checkpoint_idnumber_check CHECK (idnumber ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    CONSTRAINT checkpoint_questions_check CHECK (jsonb_typeof(questions) = 'array'),
    CONSTRAINT checkpoint_approver_check CHECK (state <> 'approved' OR (approved_by_sub IS NOT NULL AND approved_at IS NOT NULL))
);

-- A checkpoints job drafts the questions of an approved lesson, one step per job (design section 15.2).
ALTER TABLE video.job DROP CONSTRAINT job_kind_check;
ALTER TABLE video.job ADD CONSTRAINT job_kind_check CHECK (kind IN ('process', 'reprocess', 'bbb_intake', 'bbb_poll', 'checkpoints'));
ALTER TABLE video.step DROP CONSTRAINT step_name_check;
ALTER TABLE video.step ADD CONSTRAINT step_name_check CHECK (name IN ('validate', 'transcode', 'poster', 'extract_audio', 'transcribe', 'chapters', 'summary', 'slides', 'manifest', 'publish', 'checkpoints'));
