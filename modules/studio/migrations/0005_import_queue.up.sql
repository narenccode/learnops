-- An uploaded backup waits for the worker (PRD FR-S-08, OPS-10). Reading a backup at the upload limits took
-- up to two minutes, too long for a request, so the rows of studio.import_job are a queue like studio.build.
CREATE TABLE studio.import_job (
    id               uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    course_link_id   uuid        NOT NULL REFERENCES shared.course_link (id),
    -- The name asked for; empty: the worker uses the one made from the course's short name.
    slug             text        NOT NULL DEFAULT '',
    -- A key in the package storage (PRD C-08). The file is removed after the import ends.
    upload_path      text        NOT NULL CHECK (upload_path !~ '^([/\\]|[A-Za-z][A-Za-z0-9+.-]*:)'),
    -- Set once the file is gone, so that a worker that stopped before removing it is made up for.
    upload_removed   boolean     NOT NULL DEFAULT false,
    requested_by_iss text        NOT NULL,
    requested_by_sub text        NOT NULL,
    context_id       text        NOT NULL,
    state            text        NOT NULL DEFAULT 'queued'
                                 CHECK (state IN ('queued', 'running', 'done', 'failed')),
    -- done: {"ok", "sections", "activities", "report"}. failed: {"messages"}.
    result           jsonb,
    package_id       uuid        REFERENCES studio.package (id),
    claimed_by       text,
    lease_expires_at timestamptz,
    attempts         integer     NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    created_at       timestamptz NOT NULL DEFAULT now(),
    finished_at      timestamptz,
    CONSTRAINT import_running_has_owner
        CHECK (state <> 'running' OR (claimed_by IS NOT NULL AND lease_expires_at IS NOT NULL)),
    CONSTRAINT import_finished_has_result
        CHECK (state NOT IN ('done', 'failed') OR result IS NOT NULL),
    CONSTRAINT import_done_has_package
        CHECK (state <> 'done' OR package_id IS NOT NULL)
);

CREATE INDEX import_job_claimable ON studio.import_job (created_at) WHERE state IN ('queued', 'running');
CREATE INDEX import_job_upload_left ON studio.import_job (finished_at)
    WHERE state IN ('done', 'failed') AND NOT upload_removed;

-- The worker's account may not create packages or write in `shared` (PRD SEC-09). It finishes an import
-- through this function, which runs with the owner's rights and makes a package only for an import that
-- is queued and that this worker holds: in that import's course, in the name of the person who asked, with
-- its audit entry (OPS-06), in one transaction. False, and nothing made, when the worker no longer holds it.
CREATE FUNCTION studio.complete_import(
    p_job uuid, p_worker text, p_package uuid, p_slug text, p_content_hash text, p_storage_path text,
    p_result jsonb)
    RETURNS boolean
    LANGUAGE plpgsql
    SECURITY DEFINER
    SET search_path = pg_catalog, pg_temp
AS $$
DECLARE
    wanted  studio.import_job%ROWTYPE;
    version uuid;
BEGIN
    SELECT * INTO wanted FROM studio.import_job j
     WHERE j.id = p_job AND j.claimed_by = p_worker AND j.state = 'running'
       FOR UPDATE;
    IF NOT FOUND THEN
        RETURN false;
    END IF;
    INSERT INTO studio.package (id, course_link_id, slug) VALUES (p_package, wanted.course_link_id, p_slug);
    INSERT INTO studio.package_version
           (package_id, version_no, content_hash, storage_path, author_iss, author_sub)
    VALUES (p_package, 1, p_content_hash, p_storage_path, wanted.requested_by_iss, wanted.requested_by_sub)
    RETURNING id INTO version;
    UPDATE studio.package SET current_version_id = version WHERE id = p_package;
    INSERT INTO shared.audit_log (module, actor, action, iss, lti_context_id, object_ids)
    VALUES ('studio', wanted.requested_by_sub, 'package.create', wanted.requested_by_iss, wanted.context_id,
            jsonb_build_object('package_id', p_package, 'version', 1));
    UPDATE studio.import_job
       SET state = 'done', result = p_result, package_id = p_package, finished_at = now(),
           lease_expires_at = NULL
     WHERE id = p_job;
    RETURN true;
END
$$;

REVOKE ALL ON FUNCTION studio.complete_import(uuid, text, uuid, text, text, text, jsonb) FROM PUBLIC;
