-- Back to the rule of 0001.
ALTER TABLE checker.run
    DROP CONSTRAINT run_input_check,
    ADD CONSTRAINT run_input_check CHECK (
        CASE WHEN jsonb_typeof(input) = 'object' THEN
            input - 'kind' - 'name' - 'upload' = '{}'::jsonb
            AND coalesce(jsonb_typeof(input->'kind') = 'string'
                         AND input->>'kind' IN ('package', 'mbz'), false)
            AND coalesce(jsonb_typeof(input->'name') = 'string'
                         AND input->>'name' ~ '^[^/\\]+$'
                         AND input->>'name' NOT IN ('.', '..')
                         AND length(input->>'name') <= 255
                         AND input->>'name' !~ '[[:cntrl:]\u202a-\u202e\u2066-\u2069]', false)
            AND coalesce(jsonb_typeof(input->'upload'), 'null') IN ('null', 'string')
            AND coalesce(input->>'upload' ~ '^[A-Za-z0-9._-]+$'
                         AND input->>'upload' NOT IN ('.', '..'), input->>'upload' IS NULL)
        ELSE false END
    );
