-- shared.lti_session: the LTI gateway's server-side sessions (B3 §6; ADR 0001 OI-06, OI-07).
-- Only a SHA-256 hash of the session token is kept, so a copy of this table cannot be replayed as a
-- cookie. `launch` is the B3 launch result without name and email.
CREATE TABLE shared.lti_session (
    token_digest text        PRIMARY KEY CHECK (token_digest ~ '^[0-9a-f]{64}$'),
    tool         text        NOT NULL CHECK (tool <> ''),
    launch       jsonb       NOT NULL CHECK (
        jsonb_typeof(launch) = 'object' AND NOT launch ?| ARRAY['name', 'email']
    ),
    last_seen    timestamptz NOT NULL
);

CREATE INDEX lti_session_last_seen ON shared.lti_session (last_seen);
