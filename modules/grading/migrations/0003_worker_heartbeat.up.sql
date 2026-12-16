-- grading.worker_heartbeat: when each worker was last seen (design §5.2; PRD OPS-03: /health counts
-- the workers with a recent heartbeat). Worker and host names only; no learner data.
CREATE TABLE grading.worker_heartbeat (
    worker    text        NOT NULL CHECK (worker <> ''),
    host      text        NOT NULL CHECK (host <> ''),
    last_seen timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (worker, host)
);
