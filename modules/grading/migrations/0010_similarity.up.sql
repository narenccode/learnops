-- Similarity fingerprints and flags (design §3.1, §5.2; PRD FR-G-04). Nothing fills them yet: the
-- fetch worker adds report fingerprints and the similarity worker the flags in later pull requests;
-- code fingerprints come from the sandbox (FR-G-02).

-- One fingerprint per version, kind and method: hashes with their file path and line, never text.
CREATE TABLE grading.similarity_fingerprint (
    id             uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    version_id     uuid        NOT NULL REFERENCES grading.submission_version (id),
    kind           text        NOT NULL,
    -- The method and its settings (k and window), so fingerprints of two methods are never compared.
    method_version text        NOT NULL CHECK (method_version <> '' AND char_length(method_version) <= 64),
    fingerprint    jsonb       NOT NULL CHECK (jsonb_typeof(fingerprint) = 'object'),
    status         text        NOT NULL,
    -- For GRADING_RETENTION_DAYS (PRD C3.5): fingerprints are deleted after it.
    created_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT similarity_fingerprint_kind_check CHECK (kind IN ('code', 'report')),
    CONSTRAINT similarity_fingerprint_status_check CHECK (status IN ('ok', 'not_checked')),
    -- A version that could not be fingerprinted keeps nothing; the review view shows "not checked".
    CONSTRAINT similarity_fingerprint_empty_unless_ok
        CHECK ((status = 'ok') OR fingerprint = '{}'::jsonb),
    CONSTRAINT similarity_fingerprint_one_per_method UNIQUE (version_id, kind, method_version)
);

-- A pair of versions whose fingerprints reach the threshold: an indicator for the mentor, never proof.
CREATE TABLE grading.similarity_flag (
    id              uuid             PRIMARY KEY DEFAULT gen_random_uuid(),
    version_a       uuid             NOT NULL REFERENCES grading.submission_version (id),
    version_b       uuid             NOT NULL REFERENCES grading.submission_version (id),
    -- The larger of the two containment ratios (§3.1), and the threshold it reached.
    score           double precision NOT NULL CHECK (score >= 0 AND score <= 1),
    threshold       double precision NOT NULL CHECK (threshold > 0 AND threshold <= 1),
    kind            text             NOT NULL,
    method_version  text             NOT NULL CHECK (method_version <> '' AND char_length(method_version) <= 64),
    -- The LTI sub of the mentor who acknowledged it (pseudonymous; no name or email), and when.
    acknowledged_by text             CHECK (acknowledged_by <> '' AND char_length(acknowledged_by) <= 255),
    acknowledged_at timestamptz,
    created_at      timestamptz      NOT NULL DEFAULT now(),
    CONSTRAINT similarity_flag_kind_check CHECK (kind IN ('code', 'report')),
    CONSTRAINT similarity_flag_reaches_threshold CHECK (score >= threshold),
    -- Each pair is stored once, the smaller version id first, and never a version with itself.
    CONSTRAINT similarity_flag_pair_ordered CHECK (version_a < version_b),
    CONSTRAINT similarity_flag_acknowledged_together
        CHECK ((acknowledged_by IS NULL) = (acknowledged_at IS NULL)),
    CONSTRAINT similarity_flag_one_per_pair UNIQUE (version_a, version_b, kind, method_version)
);

-- The review view reads a version's flags from either side of the pair.
CREATE INDEX similarity_flag_version_b_idx ON grading.similarity_flag (version_b);
