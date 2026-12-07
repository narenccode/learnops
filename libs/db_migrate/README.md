# Database migrations (`libs/db_migrate`)

The one migration tool of the repository: plain SQL `up` and `down` scripts and a small runner of our own, with
no ORM and no migration product (confirmed by the guide,
[issue #186](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318)). PRD OPS-07, OPS-05.

## Install

Python 3.12 and PostgreSQL 16. From the repository root: `pip install -r requirements.txt`.

## Configure

Set `DATABASE_URL` to the tool database, with an account that may create schemas and tables (`.env.example`).
`--config <file>` takes the keys `dry-run` and `check`
([decision 0020](../../docs/decisions/0020-cli-config-file-and-precedence.md)). The database address is a secret
and never goes into that file.

## Run

```
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
```

## Check

```
PYTHONPATH=libs python -m db_migrate status
PYTHONPATH=libs python -m db_migrate up --check
```

`--check` exits `0` when nothing is pending, `1` when something is, `2` on an error. `down <area> --check`
exits `0` when nothing of that area is applied and `1` when something is, naming what `down` would revert;
`down shared --check` exits `2` while a module is still applied, because `down shared` would be refused.

`up` prints each migration as it is applied. If one fails it is named and rolled back; the ones before it stay.

## Undo

```
PYTHONPATH=libs python -m db_migrate down checker --dry-run
PYTHONPATH=libs python -m db_migrate down checker
```

One call reverts the newest migration of one area. `shared` cannot be reverted while a module's migrations are
applied. **A down script deletes the data of the tables it drops**; take a backup first
(`pg_dump --schema=shared`).

## Adding a migration

- Files `NNNN_words.up.sql` and `NNNN_words.down.sql`, numbered from `0001` without gaps.
- Shared tables: `libs/db_migrate/migrations/shared/`. A module's tables: `modules/<name>/migrations/`.
- `up` applies shared first, then the modules in name order, each migration in one transaction.
- A migration touches only its own schema. A module's first migration creates that schema.
- Never edit an applied migration: the runner records a checksum and refuses it.

## Tests

`pytest libs/db_migrate` runs without a database. The SQL is tested only when `TEST_DATABASE_URL` names a
throwaway PostgreSQL 16 database; otherwise those tests are skipped. They refuse to run unless it is empty.

## Not here yet

Database roles and grants (the modules' restricted accounts), `shared.model_calls` (Module 3), a helper that writes
audit entries, retention, and the PostgreSQL service in `compose.yaml`.
