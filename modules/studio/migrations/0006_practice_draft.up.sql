-- The drafts of practice items a mentor reviews (FR-S-12, design 15.4). One row is one set of items
-- of one kind for one week; `card` holds its review cards (studio/practice/card.py).
--
-- Nothing writes here until the practice routes arrive (slice 3b), and the table is empty until a
-- site switches practice on, so this migration changes nothing that exists. The accounts of the web
-- service and the worker get no rights to it here; the slice that first uses it grants what it needs.
CREATE TABLE studio.practice_draft (
    id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    package_id         uuid        NOT NULL REFERENCES studio.package (id),
    -- The version the set was drafted from, and it must be a version of this package.
    package_version_id uuid        NOT NULL,
    -- The week, by its immutable slug (EXT-06), in the B1 slug form.
    week_slug          text        NOT NULL CHECK (week_slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    kind               text        NOT NULL CHECK (kind IN ('question_set', 'drag_and_drop', 'branching')),
    -- The most items the request asked for. The answer is checked against it (studio/practice/checks.py).
    -- A scenario needs three scenes, so it cannot be asked for fewer.
    max_items          integer     NOT NULL CHECK (max_items BETWEEN 1 AND 10),
    -- A list of {"id", "state", "content"}; empty until the model has answered.
    card               jsonb       NOT NULL DEFAULT '[]' CHECK (jsonb_typeof(card) = 'array'),
    state              text        NOT NULL DEFAULT 'queued'
                                   CHECK (state IN ('queued', 'drafting', 'ready', 'kept', 'dropped', 'approved', 'failed')),
    -- From the model call (B5), for the comparison with B8.6. They say which prompt, provider and model
    -- made a set, so a value that is set must hold something other than white space.
    prompt_version     text        CHECK (prompt_version ~ '\S'),
    provider           text        CHECK (provider ~ '\S'),
    model              text        CHECK (model ~ '\S'),
    -- The requester and the reviewer as LTI knows them: a `sub` means nothing without its issuer.
    -- No name, no email.
    requested_by_iss   text        NOT NULL CHECK (requested_by_iss <> ''),
    requested_by_sub   text        NOT NULL CHECK (requested_by_sub <> ''),
    reviewed_by_iss    text        CHECK (reviewed_by_iss <> ''),
    reviewed_by_sub    text        CHECK (reviewed_by_sub <> ''),
    created_at         timestamptz NOT NULL DEFAULT now(),
    reviewed_at        timestamptz,
    CONSTRAINT practice_draft_version_is_of_the_package
        FOREIGN KEY (package_id, package_version_id) REFERENCES studio.package_version (package_id, id),
    CONSTRAINT practice_draft_scenario_has_three_scenes
        CHECK (kind <> 'branching' OR max_items >= 3),
    -- A set that has been drafted has its items and says which prompt, provider and model made them.
    CONSTRAINT practice_draft_drafted_has_card_and_source
        CHECK (state NOT IN ('ready', 'kept', 'dropped', 'approved')
               OR (jsonb_array_length(card) > 0
                   AND prompt_version IS NOT NULL AND provider IS NOT NULL AND model IS NOT NULL)),
    -- A review has a person and a time, or neither.
    CONSTRAINT practice_draft_review_is_whole
        CHECK ((reviewed_by_iss IS NULL) = (reviewed_by_sub IS NULL)
               AND (reviewed_by_iss IS NULL) = (reviewed_at IS NULL))
);

CREATE INDEX practice_draft_package ON studio.practice_draft (package_id, created_at);
-- Dropped and failed drafts are deleted after a number of days (design 15.4); this finds them.
CREATE INDEX practice_draft_expiry ON studio.practice_draft ((COALESCE(reviewed_at, created_at)))
    WHERE state IN ('dropped', 'failed');
