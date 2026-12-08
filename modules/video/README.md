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

## Chapters step (part of FR-V-05)

`python -m video.chapters <lesson> [--duration-s N] [--dry-run | --check] [--config FILE]` reads
`transcript.en.json` from a lesson folder in the media store, asks the model for chapters and writes
`chapters.json`. `<lesson>` is the lesson's relative folder, for example
`courses/intro/01-basics/01-welcome`. It is a **temporary development command**: design section 6
does not list it, and `video process` will call this step once the pipeline exists.

- **Model:** only through `libs/model_interface` (task `video_chapters`, prompt
  `libs/model_interface/prompts/video_chapters/v1.md`). Segments are sorted by `start`, blank ones are
  left out, and word timings are not sent. An empty transcript, or one that is not a valid B5.4
  transcript, stops the step before any model call.
- **Published lesson:** when `<lesson>/lesson.json` exists, the step (and `--dry-run`) stops before
  any model call, changes nothing and exits 2. New AI chapters for a published lesson need a
  mentor's approval through the `.pending/` flow of design section 9, which is not built yet (C-09).
  `--check` still works on it.
- **Checks:** the answer must match `contracts/chapters.v1.schema.json`, then the B6.2 rules in
  `libs/contracts` (end after start, in order, no overlap) and end at or before the video length:
  `--duration-s` when given, otherwise the transcript's `duration_s`. `model.run()` already retries
  once when the answer breaks the schema; this step runs the model once more when the chapter rules
  fail, or when the answer has no chapters (the contract allows `[]`, but a lecture with speech
  needs at least one). **Worst case: 4 model calls.** Then it stops with a clear error and writes nothing.
- **AI draft:** the file is a draft, not reviewed by a mentor (C-09). Mentor title editing and approval
  are **not built yet**.
- `--dry-run` reads the transcript and says what would be sent and written; it calls no model.
  `--check` is read only: exit 0 when `chapters.json` is valid, 1 when it is missing or breaks a rule.
  `--config` is a YAML file with the keys `lesson`, `duration-s`, `dry-run` and `check`; the command
  line wins (decision 0020). Exit code 2 is an error.
- **Re-run and undo:** a re-run overwrites `chapters.json` (a step overwrites its own output), after
  copying the old file to `.trash/<lesson>/chapters.<UTC time>.json` (with `-2`, `-3` and so on when
  that name is taken, so no backup is overwritten). If the new run fails, the old
  file stays as it was. Undo after a first run: delete `chapters.json`. Undo after a re-run: move the
  `.trash/` copy the command printed back to `chapters.json`.

**NOT VERIFIED with a real model.** The tests use the fake provider only. Outside tests the step
cannot call a model yet: `model_interface` has no lab or hosted transport (Q19) and no
`shared.model_calls` logger, so the step stops with exit code 2 and writes nothing.

## Summary step (FR-V-06)

`python -m video.summary <lesson> (--dry-run | --check) [--config FILE]` previews or checks the summary
of a lesson. It is a **temporary development command**: design section 6 does not list it.

- **It writes nothing yet (OPS-06).** A run without `--dry-run` or `--check` is refused with exit 2
  before the store or the model is touched, because no audit entry can be recorded: the
  `shared.audit_log` table exists, but nothing writes to it. Who builds the writer is open.
- The code that makes `summary.en.md` (`step.make_summary`) is tested but no command calls it. It reads
  `transcript.en.json`, asks the model only through `libs/model_interface` (task `video_summary`,
  **PROPOSED**) and keeps a replaced file under `.trash/<lesson>/`.
- At most 4000 characters. An answer with HTML, a link, an image or a web address is refused.
- **Switched off by default:** `FEATURE_SUMMARIES=true` turns it on. When off, nothing happens; exit 0.
- **Published lesson** (`lesson.json` exists): refused; exit 2.
- **AI draft:** a mentor must check it (C-09). Approval is not built yet.
- `--config` is a YAML file with `lesson`, `dry-run` and `check`; the command line wins (decision 0020).
- **Undo:** the command changes nothing, so there is nothing to undo.

**NOT VERIFIED with a real model.** The tests use the fake provider only; there is no model transport and
no `shared.model_calls` logger yet.

## Logs

One JSON object per line on stdout: time, level, event, request id, action, status and duration.
`user` (LTI `sub`) and `course` (LTI context id) are present and empty until LTI is wired. Only
fields on an allow-list are written, so no header, query string, media path, secret or file content
reaches the log; an exception is logged by its class name only.
