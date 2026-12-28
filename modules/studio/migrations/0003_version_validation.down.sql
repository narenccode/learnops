-- Undo 0003: drop only what it added. Versions stay; their validation results are lost, and going up
-- again queues every version to be validated again.
DROP INDEX studio.package_version_to_validate;
ALTER TABLE studio.package_version
    DROP CONSTRAINT version_validated_has_result,
    DROP CONSTRAINT version_validating_has_owner;
ALTER TABLE studio.package_version
    DROP COLUMN validation_attempts,
    DROP COLUMN validation_lease_expires_at,
    DROP COLUMN validation_claimed_by,
    DROP COLUMN validation_result,
    DROP COLUMN validation_state;
