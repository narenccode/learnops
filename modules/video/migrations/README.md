# Video database migrations

The tables `video.lesson`, `video.upload`, `video.job` and `video.step` (PRD C4.5), as in
`docs/design/video.md` section 5. Plain SQL `up` and `down` files (design Q7), laid out as
[decision 0024](../../../docs/decisions/0024-shared-migrations-layout-and-driver.md) says: numbered from `0001`
without gaps, the first creates the `video` schema, and each touches only that schema.
Decision 0024 and the runner arrive with PR #303: merge that one first, or the link above does not resolve.

| File | Creates |
|---|---|
| `0001_video_schema` | schema `video`; function `video.is_relative_path` (C-08 path check) |
| `0002_lesson` | `video.lesson` |
| `0003_upload` | `video.upload`; indexes for resuming an upload and by lesson |
| `0004_job` | `video.job` (the job queue); indexes for claiming a job and by lesson |
| `0005_step` | `video.step` |

## Run, check and undo

They are applied by the shared runner `libs/db_migrate` (PR #303, not merged yet) with `DATABASE_URL` set:

```
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate up --check
```

Undo, one migration per call, newest first:

```
PYTHONPATH=libs python -m db_migrate down video --dry-run
PYTHONPATH=libs python -m db_migrate down video
```

**A down script deletes the data of the table it drops.** Take a backup first (`pg_dump --schema=video`).
The down of `0001` has no `CASCADE`, so it fails while any video table is left.

## Not here

No database roles or `GRANT` (open in decision 0024); no foreign key to `shared.course_link`; the queue and
worker code (work row 6, part B).

## Tests

`pytest modules/video/tests` runs the static checks without a database. The PostgreSQL checks run only when
`TEST_DATABASE_URL` names an **empty** throwaway PostgreSQL 16 database and `psycopg` is installed; otherwise
they are skipped.
