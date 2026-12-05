# Video service (`modules/video`), Release 3 skeleton

Part of Release 3 (PRD C4). This skeleton gives the Video module the pieces every LearnOps service
has (PRD OPS-01 to OPS-04): configuration from the environment, JSON logs, `GET /health`, and a
Compose entry. It has **no** upload, processing, database or LTI yet; those arrive in later pull
requests, one requirement each (design `docs/design/video.md`, section 13).

The lesson processor demo in `modules/video/demo` is separate and unchanged.

## Install

```powershell
pip install -r requirements.txt -r requirements-dev.txt
```

Or with Docker, from the repository root: `docker compose up video-web video-worker`.

## Configure

Copy `.env.example` to `.env` (never commit `.env`). The Video variables start with `VIDEO_`:

| Variable | Default | Meaning |
|---|---|---|
| `VIDEO_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR` |
| `VIDEO_WEB_PORT` | `8000` | port on the tools host; published on `127.0.0.1` only |
| `VIDEO_WORKER_POLL_SECONDS` | `5` | how often the worker wakes up |
| `VIDEO_WORKER_HEALTH_PORT` | `8001` | inside the worker container; not published |

A bad value is refused at start with a message that names the variable and says what to set.

## Run

```powershell
# from the repository root, with modules/video on the path
$env:PYTHONPATH = "modules/video"
python -m uvicorn video.web:create_app --factory --no-access-log --port 8000
python -m video.worker
```

## Check

- `GET /health` on the web service returns `{"status": "ok", "service": "video-web", "version": "..."}`.
  The worker answers the same route on its own port, for the container health check only.
- Tests: `python -m pytest modules/video/tests`.

## Undo

Nothing is stored yet, so there is nothing to undo besides stopping the services:
`docker compose down` (or Ctrl+C). Later commands (`video process`, `video remove`, and the others in
design section 6) each come with `--dry-run`, `--check`, `--config` and their own documented undo.

## Logs

One JSON object per line on stdout: time, level, event, request id, action, status and duration.
`user` (LTI `sub`) and `course` (LTI context id) are present and empty until LTI is wired. Only
fields on an allow-list are written, so no header, query string, media path, secret or file content
reaches the log; an exception is logged by its class name only.
