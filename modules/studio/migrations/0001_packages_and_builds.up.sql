-- Course Studio's tables (PRD §C1.5; docs/design/studio.md §5). Runs after the shared migrations:
-- studio.package refers to shared.course_link.
CREATE SCHEMA studio;

-- A path below the configured storage root, never a full address (PRD C-08): not empty, not
-- absolute, no scheme or drive letter, no backslash, no empty, "." or ".." segment.
CREATE FUNCTION studio.is_relative_path(path text) RETURNS boolean
    LANGUAGE sql IMMUTABLE AS $$
    SELECT path <> ''
       AND path !~ '^[A-Za-z][A-Za-z0-9+.-]*:'
       AND strpos(path, chr(92)) = 0
       AND path !~ '(^|/)(\.|\.\.)?(/|$)'
$$;

CREATE TABLE studio.package (
    id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    -- A course that has packages cannot be removed (design §5).
    course_link_id     uuid        NOT NULL
                                   REFERENCES shared.course_link (id) ON DELETE RESTRICT,
    -- The B1 slug form: lowercase letters and digits separated by single hyphens.
    slug               text        NOT NULL CHECK (slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'),
    current_version_id uuid,  -- null until the first version is saved
    created_at         timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT package_course_slug_key UNIQUE (course_link_id, slug)
);

CREATE TABLE studio.package_version (
    id           uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    package_id   uuid        NOT NULL REFERENCES studio.package (id),
    version_no   integer     NOT NULL CHECK (version_no > 0),
    content_hash text        NOT NULL CHECK (content_hash ~ '^[0-9a-f]{64}$'),  -- SHA-256
    storage_path text        NOT NULL CHECK (studio.is_relative_path(storage_path)),
    -- The author as LTI knows them: a `sub` means nothing without its issuer. No name, no email.
    author_iss   text        NOT NULL CHECK (author_iss <> ''),
    author_sub   text        NOT NULL CHECK (author_sub <> ''),
    created_at   timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT package_version_number_key UNIQUE (package_id, version_no),
    CONSTRAINT package_version_owner_key UNIQUE (package_id, id)
);

-- The current version is one of this package's own versions.
ALTER TABLE studio.package
    ADD CONSTRAINT package_current_version_is_its_own
    FOREIGN KEY (id, current_version_id) REFERENCES studio.package_version (package_id, id);

CREATE TABLE studio.build (
    id                 uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    package_version_id uuid        NOT NULL REFERENCES studio.package_version (id),
    mode               text        NOT NULL CHECK (mode IN ('full', 'sections-only')),
    state              text        NOT NULL DEFAULT 'queued'
                                   CHECK (state IN ('queued', 'running', 'generated', 'failed')),
    mbz_path           text        CHECK (studio.is_relative_path(mbz_path)),
    result             jsonb,
    -- A generated file is good only when it restores (module rule 1).
    restore_state      text        NOT NULL DEFAULT 'pending'
                                   CHECK (restore_state IN ('pending', 'passed', 'failed')),
    restore_result     jsonb,
    requested_by_iss   text        NOT NULL CHECK (requested_by_iss <> ''),
    requested_by_sub   text        NOT NULL CHECK (requested_by_sub <> ''),
    created_at         timestamptz NOT NULL DEFAULT now(),
    finished_at        timestamptz,
    CONSTRAINT build_generated_has_file CHECK (state <> 'generated' OR mbz_path IS NOT NULL)
);

CREATE INDEX build_version_time ON studio.build (package_version_id, created_at);
