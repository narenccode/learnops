-- video.watch and video.cue_response: one person's watch progress and cue answers (FR-X-13;
-- docs/design/player.md section 5). Personal data; no name or email, only the pseudonymous LTI sub.
CREATE TABLE video.watch (
    lesson     uuid             NOT NULL REFERENCES video.lesson (id),
    iss        text             NOT NULL,
    sub        text             NOT NULL,
    segments   jsonb            NOT NULL DEFAULT '[]'::jsonb,
    position_s double precision NOT NULL DEFAULT 0,
    mode       text,
    updated_at timestamptz      NOT NULL DEFAULT now(),
    PRIMARY KEY (lesson, iss, sub),
    CONSTRAINT watch_segments_check CHECK (jsonb_typeof(segments) = 'array'),
    CONSTRAINT watch_position_check CHECK (position_s >= 0)
);

CREATE TABLE video.cue_response (
    lesson      uuid        NOT NULL REFERENCES video.lesson (id),
    iss         text        NOT NULL,
    sub         text        NOT NULL,
    cue_ref     text        NOT NULL,
    result      jsonb,
    answered_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (lesson, iss, sub, cue_ref)
);
