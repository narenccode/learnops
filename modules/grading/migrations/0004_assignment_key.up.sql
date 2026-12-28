-- grading.assignment_key: the mentor's one-time confirmation that a Moodle assignment (course-module
-- id) is a B1 assignment (idnumber). Moodle does not give the idnumber to the service account, so an
-- assignment is graded only once its pair is confirmed (design §5.1; guide, #186, 25 Nov 2026).
-- Kept per course: a copied or restored course has new cmids and asks again.
CREATE TABLE grading.assignment_key (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    site_id          text        NOT NULL CHECK (site_id <> ''),
    moodle_course_id bigint      NOT NULL CHECK (moodle_course_id > 0),
    cmid             bigint      NOT NULL CHECK (cmid > 0),
    -- Moodle's idnumber field holds at most 100 characters.
    b1_idnumber      text        NOT NULL CHECK (b1_idnumber <> '' AND char_length(b1_idnumber) <= 100),
    -- The LTI sub of the mentor who confirmed (pseudonymous).
    confirmed_by     text        NOT NULL CHECK (confirmed_by <> ''),
    confirmed_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT assignment_key_one_per_cmid UNIQUE (site_id, moodle_course_id, cmid),
    -- Two Moodle assignments can never be the same B1 assignment of one course (owner's proposal).
    CONSTRAINT assignment_key_one_per_idnumber UNIQUE (site_id, moodle_course_id, b1_idnumber)
);
