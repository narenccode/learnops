-- grading.course_assignment: the course's Moodle assignments as the last fetch saw them, so the
-- mentor's confirmation page can list them (design §4.1, §5.2; Q71). The web service has no Moodle
-- settings, so it reads this table instead of Moodle. Course structure only: the assignment's name,
-- the fetch's status for it, its maximum grade and how many criteria its marking table has. No
-- learner data. Each fetch replaces the course's rows; a confirmed pair stays in assignment_key.
CREATE TABLE grading.course_assignment (
    site_id          text        NOT NULL CHECK (site_id <> ''),
    moodle_course_id bigint      NOT NULL CHECK (moodle_course_id > 0),
    cmid             bigint      NOT NULL CHECK (cmid > 0),
    -- Moodle's assignment name field holds at most 255 characters.
    name             text        NOT NULL CHECK (char_length(name) <= 255),
    -- The fetch's status of the assignment (grading/fetch.py AssignmentStatus).
    status           text        NOT NULL,
    max_grade        integer     NOT NULL,
    -- The marking table's criteria, when it was read; NULL when there is no readable table.
    criteria         integer     CHECK (criteria >= 0),
    seen_at          timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT course_assignment_status_check CHECK (status IN ('to_grade', 'team_submission', 'not_points', 'no_grade', 'description_hidden', 'workflow_off', 'description_not_html', 'table_missing', 'table_invalid', 'grade_scale_mismatch')),
    CONSTRAINT course_assignment_pkey PRIMARY KEY (site_id, moodle_course_id, cmid)
);
