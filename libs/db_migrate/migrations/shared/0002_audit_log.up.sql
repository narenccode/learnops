-- shared.audit_log (PRD OPS-06: who, what, when, course). Metadata only: never a token, a name,
-- file contents or model output.
CREATE TABLE shared.audit_log (
    id             bigint      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    occurred_at    timestamptz NOT NULL DEFAULT now(),
    module         text        NOT NULL CHECK (module <> ''),
    -- Who: the LTI `sub` of a person, or `system:<worker>`.
    actor          text        NOT NULL CHECK (actor <> ''),
    action         text        NOT NULL CHECK (action <> ''),
    -- The issuer of the `sub` and of the course: a `sub` means nothing without it. A course is
    -- optional; a system action with no course needs neither.
    iss            text        CHECK (iss <> ''),
    lti_context_id text,
    object_ids     jsonb       NOT NULL DEFAULT '{}'::jsonb
                               CHECK (jsonb_typeof(object_ids) = 'object'),
    CONSTRAINT audit_log_course_has_issuer CHECK (lti_context_id IS NULL OR iss IS NOT NULL),
    CONSTRAINT audit_log_person_has_issuer CHECK (actor LIKE 'system:%' OR iss IS NOT NULL)
);

CREATE INDEX audit_log_course_time ON shared.audit_log (iss, lti_context_id, occurred_at);
CREATE INDEX audit_log_time ON shared.audit_log (occurred_at);

-- An entry is never edited. Deleting stays possible: retention removes old rows.
CREATE FUNCTION shared.refuse_audit_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'shared.audit_log entries cannot be changed';
END;
$$;

CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON shared.audit_log
    FOR EACH ROW EXECUTE FUNCTION shared.refuse_audit_update();
