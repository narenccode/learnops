-- shared.course_link (PRD B3 "Course binding"). Columns: decision 0015 (Student 3, B4 owner).
CREATE TABLE shared.course_link (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    -- The issuer exactly as received from a verified launch: no trimming or case folding (B3 7.1).
    iss              text        NOT NULL,
    lti_context_id   text        NOT NULL,
    site_id          text        NOT NULL,
    moodle_course_id bigint      NOT NULL CHECK (moodle_course_id > 0),
    course_shortname text,
    created_at       timestamptz NOT NULL DEFAULT now(),
    last_verified_at timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT course_link_iss_context_key UNIQUE (iss, lti_context_id),
    CONSTRAINT course_link_site_course_key UNIQUE (site_id, moodle_course_id),
    -- Depends on B3 section 3.1: the context id is the course id in ASCII digits.
    CONSTRAINT course_link_context_is_course CHECK (lti_context_id = moodle_course_id::text),
    CONSTRAINT course_link_verified_after_created CHECK (last_verified_at >= created_at)
);
