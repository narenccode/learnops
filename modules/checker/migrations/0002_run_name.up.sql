-- A run's input name holds no hidden character: every format character and the line and
-- paragraph separators, as checker/runs.py refuses them (review of #355).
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
                         AND input->>'name' !~ '[[:cntrl:]\u00ad\u0600-\u0605\u061c\u06dd\u070f\u0890\u0891\u08e2\u180e\u200b-\u200f\u2028-\u202e\u2060-\u2064\u2066-\u206f\ufeff\ufff9-\ufffb\U000110bd\U000110cd\U00013430-\U0001343f\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0001\U000e0020-\U000e007f]', false)
            AND coalesce(jsonb_typeof(input->'upload'), 'null') IN ('null', 'string')
            AND coalesce(input->>'upload' ~ '^[A-Za-z0-9._-]+$'
                         AND input->>'upload' NOT IN ('.', '..'), input->>'upload' IS NULL)
        ELSE false END
    );
