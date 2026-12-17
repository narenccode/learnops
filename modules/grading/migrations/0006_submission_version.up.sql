-- grading.submission_version: one learner's submission as read at a fetch (design §5.2, §5.4). A
-- resubmission or a changed Moodle submission is a new row; older rows are kept and marked stale,
-- never overwritten (FR-G-08).
CREATE TABLE grading.submission_version (
    id                        uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id                   text        NOT NULL CHECK (site_id <> ''),
    moodle_course_id          bigint      NOT NULL CHECK (moodle_course_id > 0),
    assignment_idnumber       text        NOT NULL CHECK (assignment_idnumber <> '' AND char_length(assignment_idnumber) <= 100),
    -- The Moodle user id; with site_id it is the learner (design §5.1). Never a name, email or sub.
    learner_ref               bigint      NOT NULL CHECK (learner_ref > 0),
    -- '<attempt number>:<time modified>', the Moodle fields that identify the attempt and its last
    -- change (design §5.4; owner's proposal for the format).
    version_key               text        NOT NULL CHECK (version_key ~ '^[0-9]{1,9}:[0-9]{1,12}$'),
    -- Those fields and the marking state as read at the fetch; no submission text.
    moodle_snapshot           jsonb       NOT NULL CHECK (jsonb_typeof(moodle_snapshot) = 'object'),
    marking_table_snapshot_id uuid        NOT NULL,
    state                     text        NOT NULL DEFAULT 'fetched',
    created_at                timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT submission_version_one_per_version
        UNIQUE (site_id, moodle_course_id, assignment_idnumber, learner_ref, version_key),
    -- Design §5.4: the main states and the side states.
    CONSTRAINT submission_version_state_check CHECK (state IN ('fetched', 'checked', 'drafted',
        'in_review', 'approved', 'write_queued', 'written', 'write_unknown', 'conflict', 'refused',
        'stale')),
    -- The snapshot must be of the same site, course and assignment.
    CONSTRAINT submission_version_snapshot_fk
        FOREIGN KEY (marking_table_snapshot_id, site_id, moodle_course_id, assignment_idnumber)
        REFERENCES grading.marking_table_snapshot (id, site_id, moodle_course_id, assignment_idnumber)
);

CREATE INDEX submission_version_snapshot_idx ON grading.submission_version (marking_table_snapshot_id);

-- The key #404 left out: a job about a version must name one that exists (design §5.2).
ALTER TABLE grading.job ADD CONSTRAINT job_version_fk
    FOREIGN KEY (version_id) REFERENCES grading.submission_version (id);
CREATE INDEX job_version_idx ON grading.job (version_id);
