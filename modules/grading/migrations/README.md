# Grading database migrations

The `grading` schema, its job queue tables, the tables for what a fetch stores and the check results, as in `docs/design/grading.md` §5.2 and §5.3. Plain SQL `up` and
`down` files, laid out as [decision 0024](../../../docs/decisions/0024-shared-migrations-layout-and-driver.md)
says: numbered from `0001` without gaps, the first creates the `grading` schema, and each touches only that schema.

| File | Creates |
|---|---|
| `0001_grading_schema` | schema `grading` |
| `0002_job` | `grading.job` (the job queue of every grading worker); indexes for claiming a due job, an expired lease, and by run |
| `0003_worker_heartbeat` | `grading.worker_heartbeat` (when each worker was last seen; `/health` counts them, PRD OPS-03) |
| `0004_assignment_key` | `grading.assignment_key`: the mentor's one-time confirmation that a Moodle `cmid` is a B1 `idnumber`; one pair per `cmid` and per `idnumber` in a course (design §5.1; guide, #186) |
| `0005_marking_table_snapshot` | `grading.marking_table_snapshot`: a parsed marking table, once per table hash |
| `0006_submission_version` | `grading.submission_version`: one learner's submission as read at a fetch, once per version key; its snapshot must be of the same assignment. Also the foreign key from `grading.job.version_id` that `0002` left out |
| `0007_submission_excerpt` | `grading.submission_excerpt`: the capped README or report, one per source per version, with `expires_at` for the retention job; index on `expires_at` |
| `0008_check_run` | `grading.check_run` (one run of the machine checks for a version, and the job that started it; index on `version_id`) and `grading.submission_check` (one row per check of the run: one of the six check names of PRD C3.5, pass, fail or error, a reason code unless it passed, short evidence of at most 500 characters, whether that evidence is the learner's text, and the time taken) |
| `0009_review_and_write` | `grading.draft_set` and `grading.draft` (one draft run per version and matching check run; a scored draft has finite nonnegative score and at least one evidence item), `grading.approval` (the mentor's approve, edit, reject and revoke events: **append-only**, triggers refuse update, delete and truncate; composite foreign keys keep events tied to the same version, draft and criterion; one event per prior event) and `grading.write_attempt` (tied to the same version as its draft set; one per idempotency key; `intent` until it ends; a refusal, conflict or mismatch says why) |
| `0011_course_assignment` | `grading.course_assignment`: the course's Moodle assignments as the last fetch saw them (name, the fetch's status, maximum grade, number of criteria), one row per `cmid` of a course; the confirmation page reads it (design §4.1, Q71). Course structure only |
| `0012_sandbox_claim` | `grading.sandbox_limit` (one row: the sandbox claim cap and lease length, changed only by the database owner) and the functions `grading.sandbox_claim()` and `grading.sandbox_extend()` (design §9.2.6); their roles are in `db/grading_sandbox_role.sql` |
| `0013_sandbox_submit` | `grading.sandbox_submit()` (design §9.2.6): stores a claimed check job's results, README excerpt and code fingerprint, or refuses the whole call; adds `readme_max_chars` and `retention_days` to `grading.sandbox_limit` |
| `0014_sandbox_search_path` | the three sandbox functions search the temporary schema last. Run it as a role that may alter them (their owner is `grading_sandbox_fn`, so a superuser) |

`grading.job` enforces the rules of design §5.3 in the database: the six job types and five statuses; one job per
idempotency key, and the key starts with its type (`fetch:…`); a `write` job has `max_attempts` 1 **and** at most
one attempt, so a second claim of it, after a lease expiry or a backoff, is refused by the database (the queue code
must also never offer it: a claim adds 1 to `attempts`); a lease has an owner and an expiry together, and a running job holds one;
only `fetch` and `similarity` jobs have no submission version; `finished_at` is set exactly when the job has ended.

## Run, check and undo

They are applied by the shared runner `libs/db_migrate` with `DATABASE_URL` set:

```
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate up --check
```

Undo, one migration per call, newest first:

```
PYTHONPATH=libs python -m db_migrate down grading --dry-run
PYTHONPATH=libs python -m db_migrate down grading
```

**A down script deletes the data of the table it drops** (every queued and finished job). Take a backup first
(`pg_dump --schema=grading`). The down of `0001` has no `CASCADE`, so it fails while any grading table is left.

## Not here yet

The page that calls the confirmation route (it fills `assignment_key`), and the check tables (the http_check worker
and the sandbox); the code that fills the draft, approval and write-attempt tables; the code that fills `similarity_flag` (`0010`; the fetch worker fills report fingerprints); database
roles and `GRANT` (open in decision 0024).

**Owner's proposals in these tables** (the design leaves them open): `version_key` is `<attempt number>:<time
modified>`, the Moodle fields that identify an attempt and its last change; `learner_ref` is the Moodle user id,
with `site_id` beside it (design §5.1); two Moodle assignments cannot map to the same B1 `idnumber` of a course;
a check's `check_key` is `<criterion number>.<check number>` in the marking table, both counted from 1; check
evidence is at most 500 characters; a check run's `job_id` may be empty for a run started by hand; a
criterion's key is its number in the marking table; `draft_set.model_call_id` has no foreign key yet:
`shared.model_calls` now exists (shared migration `0003_model_calls`), and a later grading migration adds the key; whether scores are whole numbers is the guide's Q25, so the
code checks it, not the table. The database refuses non-finite or negative scores and requires at least one
evidence item for any scored draft. In `0010`: a fingerprint is one per version, kind and method version, and a version that could
not be fingerprinted keeps an empty fingerprint with status `not_checked`; a flag stores each pair once, the
smaller version id first, only at or above its threshold; `created_at` (both tables) is for
`GRADING_RETENTION_DAYS`, `acknowledged_at` records when a mentor acknowledged a flag. That both versions of a
pair are of the same assignment is checked by the similarity worker, not the table.

## Tests

`pytest modules/grading/tests` runs the static checks without a database: every column, state list, job rule and
index is compared with the design. The PostgreSQL checks run only when `TEST_DATABASE_URL` names an **empty**
throwaway PostgreSQL 16 database and `psycopg` is installed; otherwise they are skipped.
