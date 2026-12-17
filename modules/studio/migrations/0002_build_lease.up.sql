-- The build queue (PRD FR-S-06, OPS-10; Studio design section 12 item 12): the rows of studio.build are
-- the jobs. A worker claims one with FOR UPDATE SKIP LOCKED, holds it for a lease, and renews the lease
-- with a heartbeat. A job whose lease ran out can be taken by another worker, up to a number of attempts.
ALTER TABLE studio.build
    ADD COLUMN claimed_by       text,
    ADD COLUMN lease_expires_at timestamptz,
    ADD COLUMN heartbeat_at     timestamptz,
    ADD COLUMN attempts         integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    -- SHA-256 of the generated file, so a download can be checked against what the worker wrote.
    ADD COLUMN mbz_sha256       text    CHECK (mbz_sha256 ~ '^[0-9a-f]{64}$');

-- A running build belongs to a worker and has a lease; a generated one has the hash of its file.
ALTER TABLE studio.build
    ADD CONSTRAINT build_running_has_owner
        CHECK (state <> 'running' OR (claimed_by IS NOT NULL AND lease_expires_at IS NOT NULL)),
    ADD CONSTRAINT build_generated_has_hash
        CHECK (state <> 'generated' OR mbz_sha256 IS NOT NULL);

-- What a worker looks for: the oldest job that is queued, or running with an expired lease.
CREATE INDEX build_claimable ON studio.build (created_at) WHERE state IN ('queued', 'running');
