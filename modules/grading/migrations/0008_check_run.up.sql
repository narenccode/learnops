-- grading.check_run and grading.submission_check: the machine checks of one submission version
-- (design §5.2; PRD C3.5, FR-G-02). One check run per version and attempt at checking; its checks
-- each give pass, fail or error with a reason code and short evidence. No submission file, page
-- content or cloned repository is stored (design §5.3 "What is stored").
CREATE TABLE grading.check_run (
    id         uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id uuid        NOT NULL REFERENCES grading.submission_version (id),
    -- The job that started the run (the fetch that stored the version); none when started by hand.
    job_id     uuid        REFERENCES grading.job (id),
    created_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX check_run_version_idx ON grading.check_run (version_id);

CREATE TABLE grading.submission_check (
    id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    check_run_id       uuid        NOT NULL REFERENCES grading.check_run (id),
    -- '<criterion number>.<check number>' in the marking table, both from 1 (owner's proposal).
    check_key          text        NOT NULL CHECK (check_key ~ '^[1-9][0-9]{0,2}\.[1-9][0-9]{0,1}$'),
    check_name         text        NOT NULL,
    -- The check's argument as written in the table (for example demo_url); none for some checks.
    check_arg          text        CHECK (check_arg <> '' AND char_length(check_arg) <= 200),
    result             text        NOT NULL,
    reason_code        text        CHECK (reason_code ~ '^[a-z][a-z0-9_]{0,63}$'),
    -- Short evidence for the mentor and the draft, capped (owner's proposal: 500 characters).
    evidence           text        NOT NULL DEFAULT '' CHECK (char_length(evidence) <= 500),
    -- True when the evidence holds text the learner controls (for example a command's output).
    learner_originated boolean     NOT NULL,
    duration_ms        integer     NOT NULL CHECK (duration_ms >= 0),
    created_at         timestamptz NOT NULL DEFAULT now(),
    -- The six checks of PRD C3.5; an unknown name is an error (module rule 3).
    CONSTRAINT submission_check_name_check CHECK (check_name IN (
        'repo_clone', 'repo_file', 'readme_sections', 'command', 'http_ok', 'word_count')),
    CONSTRAINT submission_check_result_check CHECK (result IN ('pass', 'fail', 'error')),
    -- A pass needs no reason; a fail or an error always says why.
    CONSTRAINT submission_check_reason_unless_pass CHECK ((result = 'pass') = (reason_code IS NULL)),
    CONSTRAINT submission_check_one_per_key UNIQUE (check_run_id, check_key)
);
