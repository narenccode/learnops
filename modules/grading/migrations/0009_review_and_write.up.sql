-- The drafts, the mentor's approval events and the write attempts (design §5.2, §5.3, §10.1; PRD
-- FR-G-03, FR-G-05 to FR-G-07). Nothing fills them yet: drafts need the checks, the write worker
-- comes next.

-- One draft run for a version and its check run.
-- A check run belongs to exactly one version; keep the composite key available for the FK below.
ALTER TABLE grading.check_run
    ADD CONSTRAINT check_run_id_version_unique UNIQUE (id, version_id);

CREATE TABLE grading.draft_set (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id     uuid        NOT NULL REFERENCES grading.submission_version (id),
    check_run_id   uuid,
    -- The model call behind it. shared.model_calls is not migrated yet (Module 2's schema), so no
    -- foreign key; it is added when that table exists.
    model_call_id  uuid,
    prompt_version text        NOT NULL CHECK (prompt_version <> '' AND char_length(prompt_version) <= 64),
    status         text        NOT NULL,
    reason_code    text        CHECK (reason_code ~ '^[a-z][a-z0-9_]{0,63}$'),
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT draft_set_status_check CHECK (status IN ('ok', 'unavailable', 'discarded')),
    -- An unavailable or discarded draft set says why; a usable one does not.
    CONSTRAINT draft_set_reason_unless_ok CHECK ((status = 'ok') = (reason_code IS NULL)),
    CONSTRAINT draft_set_id_version_unique UNIQUE (id, version_id),
    CONSTRAINT draft_set_check_run_version_fk FOREIGN KEY (check_run_id, version_id)
        REFERENCES grading.check_run (id, version_id)
);

CREATE INDEX draft_set_version_idx ON grading.draft_set (version_id);

-- One draft per criterion of the marking table.
CREATE TABLE grading.draft (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    draft_set_id uuid        NOT NULL REFERENCES grading.draft_set (id),
    -- The criterion's number in the marking table, from 1 (as in a check's `<criterion>.<check>`).
    criterion_key text       NOT NULL CHECK (criterion_key ~ '^[1-9][0-9]{0,2}$'),
    -- Whole numbers or not is the guide's Q25; the code checks it. Never negative.
    score        numeric     CHECK (score >= 0),
    evidence     jsonb       NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(evidence) = 'array'),
    feedback     text        NOT NULL DEFAULT '',
    status       text        NOT NULL,
    flags        jsonb       NOT NULL DEFAULT '[]'::jsonb CHECK (jsonb_typeof(flags) = 'array'),
    CONSTRAINT draft_status_check CHECK (status IN ('ok', 'flagged', 'unavailable')),
    -- A score must be finite; PostgreSQL numeric otherwise accepts NaN and Infinity.
    CONSTRAINT draft_score_finite_check CHECK (score IS NULL OR score < 'Infinity'::numeric),
    -- A score needs at least one evidence item (module rule 4).
    CONSTRAINT draft_score_has_evidence CHECK (
        (score IS NULL) OR jsonb_array_length(evidence) > 0),
    -- An unavailable draft has no score.
    CONSTRAINT draft_score_unless_unavailable CHECK ((status = 'unavailable') = (score IS NULL)),
    CONSTRAINT draft_one_per_criterion UNIQUE (draft_set_id, criterion_key)
);

-- The mentor's decisions, as events that are never changed (design §5.3, FR-G-07).
CREATE TABLE grading.approval (
    id                uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id        uuid        NOT NULL REFERENCES grading.submission_version (id),
    draft_set_id      uuid        NOT NULL,
    criterion_key     text        NOT NULL CHECK (criterion_key ~ '^[1-9][0-9]{0,2}$'),
    action            text        NOT NULL,
    -- The event this one acts on; none for the first decision on a criterion.
    based_on_event_id uuid,
    -- The LTI sub of the mentor (pseudonymous; no name or email).
    approver_sub      text        NOT NULL CHECK (approver_sub <> '' AND char_length(approver_sub) <= 255),
    -- The score and feedback before and after (FR-G-07: what changed from the draft).
    before            jsonb       NOT NULL CHECK (jsonb_typeof(before) = 'object'),
    after             jsonb       NOT NULL CHECK (jsonb_typeof(after) = 'object'),
    created_at        timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT approval_action_check CHECK (action IN ('approve', 'edit', 'reject', 'revoke')),
    CONSTRAINT approval_draft_set_version_fk FOREIGN KEY (draft_set_id, version_id)
        REFERENCES grading.draft_set (id, version_id),
    CONSTRAINT approval_draft_criterion_fk FOREIGN KEY (draft_set_id, criterion_key)
        REFERENCES grading.draft (draft_set_id, criterion_key),
    CONSTRAINT approval_id_set_criterion_unique UNIQUE (id, draft_set_id, criterion_key),
    CONSTRAINT approval_based_on_event_same_criterion_fk
        FOREIGN KEY (based_on_event_id, draft_set_id, criterion_key)
        REFERENCES grading.approval (id, draft_set_id, criterion_key)
);

-- Two mentors acting on the same prior event cannot both succeed (optimistic concurrency).
CREATE UNIQUE INDEX approval_one_per_prior_event ON grading.approval
    (draft_set_id, criterion_key, coalesce(based_on_event_id, '00000000-0000-0000-0000-000000000000'::uuid));

CREATE FUNCTION grading.refuse_approval_change() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'grading.approval events cannot be changed, deleted or truncated';
END;
$$;

CREATE TRIGGER approval_append_only BEFORE UPDATE OR DELETE ON grading.approval
    FOR EACH ROW EXECUTE FUNCTION grading.refuse_approval_change();
CREATE TRIGGER approval_no_truncate BEFORE TRUNCATE ON grading.approval
    FOR EACH STATEMENT EXECUTE FUNCTION grading.refuse_approval_change();

-- One try at writing a version's approved grade to Moodle (design §10.1; B4 R8, R11).
CREATE TABLE grading.write_attempt (
    id              uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id      uuid        NOT NULL REFERENCES grading.submission_version (id),
    draft_set_id    uuid        NOT NULL,
    -- The version and the latest approval event: the same approval is never written twice.
    idempotency_key text        NOT NULL UNIQUE CHECK (idempotency_key <> ''),
    status          text        NOT NULL DEFAULT 'intent',
    -- The grade, feedback and state to write; Moodle's fields at fetch; the grade before, if read.
    intended        jsonb       NOT NULL CHECK (jsonb_typeof(intended) = 'object'),
    moodle_snapshot jsonb       NOT NULL CHECK (jsonb_typeof(moodle_snapshot) = 'object'),
    previous_state  jsonb       CHECK (jsonb_typeof(previous_state) = 'object'),
    error_code      text        CHECK (error_code ~ '^[a-z][a-z0-9_]{0,63}$'),
    created_at      timestamptz NOT NULL DEFAULT now(),
    finished_at     timestamptz,
    CONSTRAINT write_attempt_status_check
        CHECK (status IN ('intent', 'written', 'unknown', 'conflict', 'refused', 'mismatch')),
    -- Only an intent is still open; every other status has ended.
    CONSTRAINT write_attempt_finished_unless_intent CHECK ((status = 'intent') = (finished_at IS NULL)),
    -- A refusal, conflict or mismatch says why.
    CONSTRAINT write_attempt_reason_when_not_written CHECK (
        status NOT IN ('refused', 'conflict', 'mismatch') OR error_code IS NOT NULL),
    CONSTRAINT write_attempt_draft_set_version_fk FOREIGN KEY (draft_set_id, version_id)
        REFERENCES grading.draft_set (id, version_id)
);

CREATE INDEX write_attempt_version_idx ON grading.write_attempt (version_id);
