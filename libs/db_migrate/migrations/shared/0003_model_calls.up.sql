-- shared.model_calls (PRD B5.3: "every call logs meta to shared.model_calls (no raw learner
-- content)"; grading design §5.2). One row per model or speech attempt, failed attempts too.
-- Metadata only: there is no column for a prompt, a model output, an audio path or transcript
-- text. Owned by Module 3 (the B5 owner); the columns follow libs/model_interface's CallRecord and
-- the B5 model_result_meta and transcript_meta (contracts/model-interface.v1.schema.json).
CREATE TABLE shared.model_calls (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    -- "model" for model.run(), "speech" for model.transcribe() (guide, issue #186).
    kind           text        NOT NULL,
    task           text        NOT NULL CHECK (task ~ '^[a-z][a-z0-9_]{0,63}$'),
    attempt        integer     NOT NULL CHECK (attempt >= 1),
    outcome        text        NOT NULL,
    provider       text        NOT NULL,
    model          text        CHECK (model <> ''),
    latency_ms     integer     NOT NULL CHECK (latency_ms >= 0),
    -- US dollars. Unknown usage is NULL, never 0 (decision 0001 #1).
    cost_estimate  numeric     CHECK (cost_estimate >= 0 AND cost_estimate < 'Infinity'::numeric),
    input_tokens   integer     CHECK (input_tokens >= 0),
    output_tokens  integer     CHECK (output_tokens >= 0),
    prompt_version text        CHECK (prompt_version <> '' AND char_length(prompt_version) <= 64),
    -- The audio's length, for speech rows only.
    duration_s     numeric     CHECK (duration_s >= 0 AND duration_s < 'Infinity'::numeric),
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT model_calls_kind_check CHECK (kind IN ('model', 'speech')),
    CONSTRAINT model_calls_outcome_check
        CHECK (outcome IN ('ok', 'invalid_output', 'provider_error', 'invalid_meta')),
    CONSTRAINT model_calls_provider_check CHECK (provider IN ('local', 'hosted', 'fake')),
    -- A model row always names its prompt version and has no audio length; a speech row has no
    -- tokens and no prompt (guide, issue #186, item 1).
    CONSTRAINT model_calls_model_row CHECK (
        kind <> 'model' OR (prompt_version IS NOT NULL AND duration_s IS NULL)),
    CONSTRAINT model_calls_speech_row CHECK (
        kind <> 'speech' OR (input_tokens IS NULL AND output_tokens IS NULL
                             AND prompt_version IS NULL))
);

-- The budget guard (design §4.2) sums cost over time; reports read a task's calls.
CREATE INDEX model_calls_time ON shared.model_calls (created_at);
CREATE INDEX model_calls_task_time ON shared.model_calls (task, created_at);

-- A record is never edited. Deleting stays possible: the project retention removes old rows.
CREATE FUNCTION shared.refuse_model_call_update() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'shared.model_calls records cannot be changed';
END;
$$;

CREATE TRIGGER model_calls_no_update BEFORE UPDATE ON shared.model_calls
    FOR EACH ROW EXECUTE FUNCTION shared.refuse_model_call_update();
