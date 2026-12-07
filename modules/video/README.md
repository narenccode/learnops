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
is no `--dry-run`, `--check` or `--config`; to undo it, revert its pull request. Its settings, `FFMPEG_PATH`,
`FFPROBE_PATH` and `FFMPEG_TIMEOUT_SECONDS` (default 7200), are read by `transcode/settings.py`; the
transcode step in #309 must use that file too.

**NOT VERIFIED on a real ffmpeg build.** The tests use a fake runner (and Python itself as the
program for the time-limit test). ffmpeg is not installed by `requirements.txt`; the build to use
waits for design question Q10.

## Captions step (FR-V-04)

```powershell
$env:PYTHONPATH = "modules/video;libs"
python -m video.captions courses/<course>/<nn>-<module>/<nn>-<lesson>   # make the captions
python -m video.captions <lesson> --dry-run      # say what would happen; runs and changes nothing
python -m video.captions <lesson> --check        # read only: exit 0 when both files are valid, 1 if not
python -m video.captions --config captions.yaml  # YAML keys: lesson, dry-run, check
```

It reads the lesson's `720p.mp4` from the media store, takes out its sound (16 kHz mono) with ffmpeg in a
temporary folder, sends that audio to the speech provider through `model_interface.transcribe(audio_path,
language="en")`, and writes `transcript.en.json` and `captions.en.vtt`. The temporary folder is always
deleted. Exit codes: 0 done, 1 problems found by `--check`, 2 error. The command line wins over the
`--config` file (decision 0020); ffmpeg settings and `SPEECH_PROVIDER` come from the environment.

- **Refused, nothing changed:** a lesson that has `lesson.json` (published; changing it waits for the
  re-process flow), a lesson without `720p.mp4`, a video without a sound track.
- **No speech:** an empty transcript and a caption file with only `WEBVTT`, and a warning to check the sound.
- **Caption limits (PROPOSED, not in the PRD):** 42 characters a line, 2 lines, 7 seconds a caption. A
  longer word is cut into 42-character pieces.
- **Never a partial result:** both files are built and checked first. On a re-run the old two files are
  copied to `.trash/<lesson>/transcript.en.<UTC>.json` and `captions.en.<UTC>.vtt`, then overwritten; if
  the second write fails, the old content is put back.
- **AI drafts:** a mentor must check the captions before the lesson is approved (C-09).

**Undo.** First run: delete `<lesson>/transcript.en.json` and `<lesson>/captions.en.vtt`. Re-run: move the
two `.trash/<lesson>/…<UTC>…` copies back over them (with the local store, a file move under `MEDIA_ROOT`).
The `.trash/` copies are not removed automatically yet.

**NOT VERIFIED** with a real ffmpeg or a real speech service: the tests use a fake runner and the fake
speech provider. Outside a test run the command stops with the speech interface's clear error, because
the local and hosted speech providers are not integrated yet and no `shared.model_calls` logger exists.

## Logs

One JSON object per line on stdout: time, level, event, request id, action, status and duration.
`user` (LTI `sub`) and `course` (LTI context id) are present and empty until LTI is wired. Only
fields on an allow-list are written, so no header, query string, media path, secret or file content
reaches the log; an exception is logged by its class name only.
