# Grading database migrations

The `grading` schema and its job queue tables, as in `docs/design/grading.md` §5.2 and §5.3. Plain SQL `up` and
`down` files, laid out as [decision 0024](../../../docs/decisions/0024-shared-migrations-layout-and-driver.md)
says: numbered from `0001` without gaps, the first creates the `grading` schema, and each touches only that schema.

| File | Creates |
|---|---|
| `0001_grading_schema` | schema `grading` |
| `0002_job` | `grading.job` (the job queue of every grading worker); indexes for claiming a due job, an expired lease, and by run |
| `0003_worker_heartbeat` | `grading.worker_heartbeat` (when each worker was last seen; `/health` counts them, PRD OPS-03) |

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

The queue code (queue a job, claim it with a lease, heartbeat; design §13 row 13, next); the other tables of §5.2
(`submission_version` and the foreign key from `grading.job.version_id` come with it); database roles and `GRANT`
(open in decision 0024).

## Tests

`pytest modules/grading/tests` runs the static checks without a database: every column, state list, job rule and
index is compared with the design. The PostgreSQL checks run only when `TEST_DATABASE_URL` names an **empty**
throwaway PostgreSQL 16 database and `psycopg` is installed; otherwise they are skipped.
