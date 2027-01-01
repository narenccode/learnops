-- FR-S-12 (slice 3b, design 15.2 and OPS-10): what the worker needs to take a queued draft, as for
-- studio.import_job: who holds it, how many times it was taken, until when, and why it failed.
-- A draft whose worker stopped is taken again once its lease has run out, and failed after three takes.

ALTER TABLE studio.practice_draft
    ADD COLUMN claimed_by       text        CHECK (claimed_by <> ''),
    ADD COLUMN attempts         integer     NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    ADD COLUMN lease_expires_at timestamptz,
    -- A sentence for the mentor (UI-05): what happened and what to do. Never model text.
    ADD COLUMN failure          text        CHECK (failure ~ '\S');

ALTER TABLE studio.practice_draft
    ADD CONSTRAINT practice_draft_failure_only_when_failed
        CHECK (failure IS NULL OR state = 'failed');

-- The poll looks only at drafts that are waiting or being drafted; this keeps it cheap.
CREATE INDEX practice_draft_waiting ON studio.practice_draft (created_at, id)
    WHERE state IN ('queued', 'drafting');
