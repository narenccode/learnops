-- Undo 0002: drop only what it added. Builds stay; a running build keeps its state without a lease, so
-- put the workers away before running this (the README says how).
DROP INDEX studio.build_claimable;
ALTER TABLE studio.build
    DROP CONSTRAINT build_generated_has_hash,
    DROP CONSTRAINT build_running_has_owner;
ALTER TABLE studio.build
    DROP COLUMN mbz_sha256,
    DROP COLUMN attempts,
    DROP COLUMN heartbeat_at,
    DROP COLUMN lease_expires_at,
    DROP COLUMN claimed_by;
