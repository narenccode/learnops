# Course Studio (module 1)

Writes a course as text, checks it, and builds a Moodle backup (`.mbz`) that the administrator restores
with Moodle's own Restore. Specification: PRD §C1. Design: [docs/design/studio.md](../../docs/design/studio.md).

**Status: skeleton only (Release 2, work in progress).** Today the module has a web service that answers
`GET /health`, a build worker that starts and waits, JSON logging, configuration, and a library that turns a page body into HTML.
It has **no editor, no
packages, no LTI sign-in and no builds yet**. Its database tables exist (see Database), but no service
reads or writes them yet. The worker takes no jobs. Nothing here reads
or changes Moodle.

## Page HTML (FR-S-05, library only)

`studio.page_html.render_page(body)` turns a Page or Assignment body into safe HTML. There is no preview route or
tab yet, and the Docker image does not carry `libs/` yet, so it runs from source only.

- Headings, lists, links, tables, code, images, video and audio are kept. Media addresses stay as written (C-08).
- Scripts, styles, event handlers, frames, forms and addresses other than `http`, `https`, `mailto`, relative ones
  and `data:` images are removed (PRD SEC-05). `removed` lists what was taken out.
- For a graded assignment give `assignment_points`: the marking table is rendered as B1.3 requires. A missing or
  wrong table is listed in `problems`.
- The result is approximate: it is not how Moodle's theme will show the page.

## Install

Needs Docker with Compose, or Python 3.12 for running from source.

```bash
git clone https://github.com/narenccode/learnops.git
cd learnops
cp .env.example .env        # .env is ignored by Git and must never be committed
```

From source, in a virtual environment (Linux, macOS or WSL):

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Configure

Only environment variables are read (PRD OPS-02). They are listed in `.env.example`; none is a secret.

| Variable | Meaning | Default |
|---|---|---|
| `STUDIO_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `INFO` |
| `STUDIO_WEB_PORT` | Port on the tools host. Compose publishes it on `127.0.0.1` only | `8000` |
| `STUDIO_WORKER_POLL_SECONDS` | How often the worker wakes up | `5` |
| `STUDIO_WORKER_HEALTH_PORT` | The worker's `/health` port, inside its container only | `8001` |

A wrong value stops the service with exit code 2 and one log line that names the variable and says what
to set instead. The worker takes no command-line arguments and refuses any (exit code 2) without
repeating their text; it has no `--dry-run`, `--check` or `--config` yet. If its health port is already
taken, it stops the same way and says which variable to change. All log lines, uvicorn's included, are
JSON.

## Run

```bash
docker compose up --build
```

From source (run from `modules/studio`, two terminals):

```bash
uvicorn studio.web:create_app --factory --no-access-log --port 8000
python -m studio.worker
```

## Check

```bash
curl http://127.0.0.1:8000/health
```

Expected: `{"status":"ok","service":"studio-web","version":"0.1.0"}`. The worker answers the same route,
with `"service":"studio-worker"`, inside its own container; Compose uses it as the container health check
(`docker compose ps` shows `healthy`). To check the code, run from the repository root:

```bash
pytest modules/studio/tests
```

Logs are one JSON object per line on standard output, with `request_id`, `user`, `course` and `action`.
`user` and `course` stay empty until LTI sign-in exists. Query strings, headers, file contents and
exception text are never logged.

## Database

Studio's tables are `studio.package`, `studio.package_version` and `studio.build`
(`modules/studio/migrations/`). The shared runner applies them, after the shared tables, with the account in
`DATABASE_URL` ([libs/db_migrate](../../libs/db_migrate/README.md)):

```bash
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate up --check
```

The SQL tests run only when `TEST_DATABASE_URL` names an empty PostgreSQL 16 database. They are skipped
otherwise, and CI has no database yet.

**Undo, which deletes every package, version and build row.** Back the schema up first:

```bash
pg_dump --schema=studio --file=studio-backup.sql "$DATABASE_URL"
PYTHONPATH=libs python -m db_migrate down studio --dry-run
PYTHONPATH=libs python -m db_migrate down studio
```

## Undo

The skeleton keeps no data, so undoing it is stopping it:

```bash
docker compose down
```

To remove the images too: `docker compose down --rmi local`. Nothing outside the containers is changed.
The database undo is under Database above. Later pull requests add stored packages; their undo steps are
added here with them.
