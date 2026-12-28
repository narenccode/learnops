-- Validation of a stored version is queued for the worker (PRD FR-S-03, OPS-10; Studio design section 12
-- item 36). The rows of studio.package_version are the jobs: every new version starts `queued`, whichever
-- route made it, and so does every version that was stored before this migration.
ALTER TABLE studio.package_version
    ADD COLUMN validation_state            text        NOT NULL DEFAULT 'queued'
                                           CHECK (validation_state IN ('queued', 'running', 'done', 'failed')),
    -- done: {"ok", "errors", "not_checked"}. failed (it could not be validated): {"messages"}.
    ADD COLUMN validation_result           jsonb,
    ADD COLUMN validation_claimed_by       text,
    ADD COLUMN validation_lease_expires_at timestamptz,
    ADD COLUMN validation_attempts         integer     NOT NULL DEFAULT 0 CHECK (validation_attempts >= 0);

ALTER TABLE studio.package_version
    ADD CONSTRAINT version_validating_has_owner
        CHECK (validation_state <> 'running'
               OR (validation_claimed_by IS NOT NULL AND validation_lease_expires_at IS NOT NULL)),
    ADD CONSTRAINT version_validated_has_result
        CHECK (validation_state NOT IN ('done', 'failed') OR validation_result IS NOT NULL);

CREATE INDEX package_version_to_validate ON studio.package_version (created_at)
    WHERE validation_state IN ('queued', 'running');
