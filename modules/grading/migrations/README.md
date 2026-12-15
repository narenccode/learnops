# Grading database migrations

The `grading` schema, its job queue tables and the tables for what a fetch stores, as in `docs/design/grading.md` §5.2 and §5.3. Plain SQL `up` and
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

The code that fills these tables (the fetch worker, the mentor's confirmation page); the remaining tables of §5.2
(checks, drafts, approvals, write attempts, similarity); database roles and `GRANT` (open in decision 0024).

**Owner's proposals in these tables** (the design leaves them open): `version_key` is `<attempt number>:<time
modified>`, the Moodle fields that identify an attempt and its last change; `learner_ref` is the Moodle user id,
with `site_id` beside it (design §5.1); two Moodle assignments cannot map to the same B1 `idnumber` of a course.

## Tests

`pytest modules/grading/tests` runs the static checks without a database: every column, state list, job rule and
index is compared with the design. The PostgreSQL checks run only when `TEST_DATABASE_URL` names an **empty**
throwaway PostgreSQL 16 database and `psycopg` is installed; otherwise they are skipped.
