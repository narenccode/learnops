-- video.placement: the lesson a Moodle placement opens (FR-X-01; docs/design/player.md section 5).
-- A mentor chooses it. No name or email: set_by_sub is the pseudonymous LTI sub.
CREATE TABLE video.placement (
    iss              text        NOT NULL,
    lti_context_id   text        NOT NULL,
    resource_link_id text        NOT NULL,
    lesson           uuid        NOT NULL REFERENCES video.lesson (id),
    set_by_sub       text        NOT NULL,
    set_at           timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (iss, lti_context_id, resource_link_id)
);
