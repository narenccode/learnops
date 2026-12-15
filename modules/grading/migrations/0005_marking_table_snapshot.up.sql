-- grading.marking_table_snapshot: a marking table (B1.3) as the shared reader parsed it at a fetch
-- (design §5.2, §4.3b). One row per distinct table of an assignment: a fetch that finds the same
-- table again reuses its row by hash.
CREATE TABLE grading.marking_table_snapshot (
    id                  uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id             text        NOT NULL CHECK (site_id <> ''),
    moodle_course_id    bigint      NOT NULL CHECK (moodle_course_id > 0),
    assignment_idnumber text        NOT NULL CHECK (assignment_idnumber <> '' AND char_length(assignment_idnumber) <= 100),
    -- SHA-256 of the parsed table, lower-case hex.
    table_hash          text        NOT NULL CHECK (table_hash ~ '^[0-9a-f]{64}$'),
    -- Criteria, points, full-marks text and checks (design §4.3b). Course content, no learner data.
    parsed              jsonb       NOT NULL CHECK (jsonb_typeof(parsed) = 'object'),
    fetched_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT marking_table_snapshot_one_per_table
        UNIQUE (site_id, moodle_course_id, assignment_idnumber, table_hash),
    -- Lets a submission version check that its snapshot is of the same assignment (0006).
    CONSTRAINT marking_table_snapshot_id_assignment
        UNIQUE (id, site_id, moodle_course_id, assignment_idnumber)
);
