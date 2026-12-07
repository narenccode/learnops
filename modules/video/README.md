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
| `VIDEO_WEB_PORT` | `8010` | port on the tools host; published on `127.0.0.1` only (Studio takes 8000; inside the container the port stays 8000) |
| `VIDEO_WORKER_POLL_SECONDS` | `5` | how often the worker wakes up |
| `VIDEO_WORKER_HEALTH_PORT` | `8001` | inside the worker container; not published |

A wrong value stops the service with exit code 2 and one JSON log line that names the variable and says what
to set instead. The worker takes no command-line arguments and refuses any (exit code 2) without repeating
their text; it has no `--dry-run`, `--check` or `--config` yet. If its health port is already taken, it stops
the same way and says which variable to change. All log lines, uvicorn's included, are JSON; uvicorn's own
access log is off because it prints the raw path and query string. Compose passes `VIDEO_WORKER_HEALTH_PORT`
through to the worker and to its health check, so a value in `.env` takes effect.

## Run

```powershell
# from the repository root, with modules/video on the path
$env:PYTHONPATH = "modules/video"
python -m uvicorn video.web:create_app --factory --no-access-log --port 8010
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

## ffmpeg helper (part of FR-V-03 only)

`video/transcode/` holds two building blocks that the transcode, captions, slide index and manifest
steps share: `runner.py` starts a program as an argument list (never a shell string) with a time
limit, and `probe.py` reads a video's size, codecs and length through ffprobe. Errors are
`TranscodeError`s whose text names no path, command or ffmpeg output.

**FR-V-03 is not done.** The transcode step (`720p.mp4`, `360p.mp4`, `poster.jpg`), its settings and
its command line are in draft PR #309. This helper has no command line and writes nothing, so there
is no `--dry-run`, `--check` or `--config`; to undo it, revert its pull request. Two of its messages
name `FFMPEG_PATH` and `FFMPEG_TIMEOUT_SECONDS`; those settings are read by the step in #309.

**NOT VERIFIED on a real ffmpeg build.** The tests use a fake runner (and Python itself as the
program for the time-limit test). ffmpeg is not installed by `requirements.txt`; the build to use
waits for design question Q10.

## Logs

One JSON object per line on stdout: time, level, event, request id, action, status and duration.
`user` (LTI `sub`) and `course` (LTI context id) are present and empty until LTI is wired. Only
fields on an allow-list are written, so no header, query string, media path, secret or file content
reaches the log; an exception is logged by its class name only.
