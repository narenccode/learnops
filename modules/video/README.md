# Video service (`modules/video`), Release 3 (in progress)

Part of Release 3 (PRD C4, design `docs/design/video.md`). Not tagged or accepted. Run on the lab on 21, 22 and 28 December 2026;
the results and every open point are in `docs/releases/r3.md`.

- **Built and connected:** the processing steps with their job queue and worker (transcode, captions, chapters, summary,
  slides, lesson file), the lab speech and model services, the upload service (`tusd`, its hooks and the proxy check),
  `POST /lessons`, the status and review routes (chapter titles, snippet, approve, discard, process again, retry), the
  pages that call them (upload form, lesson list, lesson page, review page, snippet button), retention on a timer,
  `video remove` and restore, and the Video smoke test (`python -m video.smoke`).
- **Built, tried on the lab only in part:** the BigBlueButton intake (the commands and the `video-bbb-poll` service). A
  recording is matched to a course through `shared.course_link`; the gateway now writes that row after a verified
  mentor launch (#592). On 28 December 2026 the intake passed on the lab with a row the gateway wrote,
  with a short test meeting only; no real class recording has been tried.
- **Still missing:** emptying the replaced-files folders under `.trash/` (FR-V-15), and a learner player that shows the
  chapters, slides and summary (Release 6). **NOT VERIFIED:** everything on the lab host except what a section says was run there.

The limitations of each part are in its section below and in `docs/releases/r3.md`.

The lesson processor demo in `modules/video/demo` is separate and unchanged.

## Install

These steps install the Video service with Docker Compose on a Linux host, from a checkout of the release. **NOT VERIFIED
as a whole:** nobody has followed them on a clean host. The lab of 21 and 22 December 2026 was set up by hand.

### What you need first

- Docker with Compose, Git, and Python 3.12 (for the database migrations, which are not in the image).
- PostgreSQL 16, reachable from containers. `compose.yaml` has **no** database service.
- The LTI gateway with the Video tool registered in Moodle 5.3 ([`libs/lti/README.md`](../../libs/lti/README.md)).
  Compose does not start it. BigBlueButton recordings also need its course link writer (same file).
- One HTTPS reverse proxy that serves the gateway, Video and the media folder. It is not part of Compose.
- For captions and chapters: room for the speech and model services (the model needs 8 GiB of memory and about
  4.4 GiB of weights). See "Speech service" and "Model service" below.

### 1. Get the code

```bash
git clone https://github.com/narenccode/learnops.git
cd learnops
git checkout <release tag>
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Create the tables

Create an empty database and an owner account that may create schemas. Set `DATABASE_URL` to that account in your shell,
then:

```bash
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate status
```

This applies the shared tables and **every** module's migrations ([`libs/db_migrate`](../../libs/db_migrate/README.md)).

### 3. Create the Video database account

No migration creates it, and who creates database accounts is still open (decision 0024). This is the smallest set of
rights we read from the code, **NOT VERIFIED** on a database. Run it in `psql` as the owner:

```sql
CREATE ROLE video LOGIN;
GRANT USAGE ON SCHEMA video, shared TO video;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA video TO video;
GRANT SELECT ON shared.course_link TO video;
GRANT INSERT ON shared.audit_log TO video;
GRANT INSERT, SELECT (id) ON shared.model_calls TO video;
\password video
```

`ON ALL TABLES` covers only the tables that exist when it runs. After a migration that adds a Video table, give the account the same rights on it, for example `GRANT SELECT, INSERT, UPDATE, DELETE ON video.checkpoint TO video;` (migration `0006`); without it the service fails on that table with a permission error. Found on the lab on 30 December 2026.

### 4. Settings

`cp .env.example .env`, then set at least these (never commit `.env`):

| Variable                                  | Value                                                                  |
| ----------------------------------------- | ---------------------------------------------------------------------- |
| `VIDEO_DATABASE_URL`                      | the `video` account of step 3, with a host name containers can reach   |
| `VIDEO_LTI_GATEWAY_URL`                   | where the containers reach the gateway                                 |
| `GATEWAY_BASE_URL`                        | the address users open                                                 |
| `MEDIA_BASE_URL`                          | the https address that serves the media folder                         |
| `VIDEO_MEDIA_DIR`                         | the media folder on the host                                           |
| `VIDEO_UID`, `VIDEO_GID`                  | the owner of that folder                                               |
| `SPEECH_PROVIDER`, `SPEECH_LOCAL_URL`     | `local`, `http://video-speech:8080`                                    |
| `MODEL_PROVIDER`, `MODEL_LOCAL_URL`       | `local`, `http://video-model:8080`                                     |
| `MODEL_NAME`, `SPEECH_MODEL`              | the names of the weights you use                                       |
| `MODEL_TIMEOUT_S`                         | `3600` on a CPU host                                                   |
| `VIDEO_CHAPTERS_INPUT_BUDGET`             | empty (means 4000); raise it on a faster host: `docs/releases/r3.md`   |

Create the media folder and give it to that user. Put the speech and model weights in place as their sections say.

### 5. Build and start

Name the services, so that the other modules in `compose.yaml` are not started:

```bash
docker compose --profile speech --profile model build video-web video-upload-hooks video-worker video-speech video-model
docker compose --profile speech --profile model up -d video-web video-upload-hooks video-tusd video-worker video-speech video-model
```

Optional: `docker compose --profile retention up -d video-retention` ("Retention") and
`docker compose --profile bbb up -d video-bbb-poll` ("BigBlueButton intake").

### 6. Connect the proxy

Follow "Uploads" (the `/uploads/` check) and "Pages" (serving under a path prefix). Users launch Video from Moodle and
land on `.../app/`. Never publish `video-upload-hooks`.

### What this setup cannot change yet

- `MEDIA_STORAGE=s3`: `compose.yaml` fixes the web service, upload service and worker to the local folder, so setting it
  in `.env` has no effect there.

## Configure

The Video variables start with `VIDEO_`; `.env.example` lists them all. The ones every service needs are in the
install table above. The service and worker basics:

| Variable                     | Default | Meaning                                                                                                             |
| ---------------------------- | ------- | ------------------------------------------------------------------------------------------------------------------- |
| `VIDEO_LOG_LEVEL`            | `INFO`  | `DEBUG`, `INFO`, `WARNING` or `ERROR`                                                                               |
| `VIDEO_WEB_PORT`             | `8010`  | port on the tools host; published on `127.0.0.1` only (Studio takes 8000; inside the container the port stays 8000) |
| `VIDEO_WORKER_POLL_SECONDS`  | `5`     | how often the worker looks for a due job                                                                            |
| `VIDEO_STEP_TIMEOUT_SECONDS` | `9000`  | longest one job step may run                                                                                        |
| `VIDEO_DATABASE_URL`         | none    | the module's database account; without it the worker takes no jobs                                                  |
| `VIDEO_WORKER_HEALTH_PORT`   | `8001`  | inside the worker container; not published                                                                          |

A wrong value stops the service with exit code 2 and one JSON log line that names the variable and says what
to set instead. The worker takes no command-line arguments and refuses any (exit code 2) without repeating
their text; it has no `--dry-run`, `--check` or `--config` yet. If its health port is already taken, it stops
the same way and says which variable to change. All log lines, uvicorn's included, are JSON; uvicorn's own
access log is off because it prints the raw path and query string. Compose passes `VIDEO_WORKER_HEALTH_PORT`
through to the worker and to its health check, so a value in `.env` takes effect.

## Run without Docker (development)

```powershell
# from the repository root, with modules/video on the path
$env:PYTHONPATH = "modules/video"
python -m uvicorn video.web:create_app --factory --no-access-log --port 8010
python -m video.worker
```

## Check

- `curl http://127.0.0.1:8010/health` returns `{"status": "ok", "service": "video-web", "version": "..."}`.
  The worker answers the same route on its own port, for the container health check only.
- `docker compose ps` shows the Video services running and healthy.
- A whole lesson: the "Smoke test" section below.
- Tests: `pip install -r requirements.txt -r requirements-dev.txt`, then `python -m pytest modules/video/tests`.

## Undo

```bash
docker compose --profile speech --profile model --profile bbb --profile retention rm --stop video-web video-upload-hooks video-tusd video-worker video-speech video-model video-bbb-poll video-retention
```

That removes the containers and keeps the media folder, the database and the weights. To remove the data as well
(**this cannot be undone; back up first**, "Backup and restore"):

- Tables: `PYTHONPATH=libs python -m db_migrate down video --dry-run`, then `down video` once for each Video migration
  until `status` shows none applied. Entries in the shared tables stay.
- Account: in `psql` as the owner, `DROP OWNED BY video;` then `DROP ROLE video;`.
- Files: delete the media folder, the weights folder and `.env`.

The step commands, `video.remove` and the others each have `--dry-run`, `--check` and their own undo.

## ffmpeg helper (part of FR-V-03 only)

`video/transcode/` holds two building blocks that the transcode, captions, slide index and manifest
steps share: `runner.py` starts a program as an argument list (never a shell string) with a time
limit, and `probe.py` reads a video's size, codecs and length through ffprobe. Errors are
`TranscodeError`s whose text names no path, command or ffmpeg output.

The transcode step (`720p.mp4`, `360p.mp4`, `poster.jpg`) and its command line are described in
[`video/transcode/README.md`](video/transcode/README.md). This helper has no command line and writes nothing, so there
is no `--dry-run`, `--check` or `--config`; to undo it, revert its pull request. Its settings, `FFMPEG_PATH`,
`FFPROBE_PATH` and `FFMPEG_TIMEOUT_SECONDS` (default 7200), are read by `transcode/settings.py`,
which the transcode step uses too.

The unit tests use a fake runner (and Python itself as the program for the time-limit test). ffmpeg is not
installed by `requirements.txt`; the Docker image has the build of decision 0026 (see "As a service"), where the five
command lines and the input limit were also run on the real build with generated clips. **NOT VERIFIED:** on the `tools` host
and on a real lecture.

## Captions step (FR-V-04)

```powershell
$env:PYTHONPATH = "modules/video;libs"
python -m video.captions courses/<course>/<nn>-<module>/<nn>-<lesson>   # make the captions
python -m video.captions <lesson> --dry-run      # say what would happen; runs and changes nothing
python -m video.captions <lesson> --check        # read only: exit 0 when both files are valid, 1 if not
python -m video.captions --config captions.yaml  # YAML keys: lesson, dry-run, check
```

It is a **temporary development command**: design section 6 does not list it, and `video process` will
call this step once the pipeline exists.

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
  copied to `.trash/<lesson>/transcript.en.<UTC>.json` and `captions.en.<UTC>.vtt` (with `-2`, `-3` and
  so on when that name is taken, so no backup is overwritten), then overwritten; if the second write
  fails, the old content is put back.
- **Overlapping speech:** captions never overlap. When one starts while an earlier one is still showing,
  the earlier one is cut there. When they start less than 1 second apart (also at the same moment), their
  lines are put together in one caption, or in captions that follow one another when there are more than
  2 lines; no word is dropped. A caption that would show for less than 0.1 s is given 1 s, or until
  the next one starts (**PROPOSED**). Captions that share a group's time have no minimum show time: when
  the next speech starts soon, one can be too short to read, so a mentor should check overlapping speech.
- **What `--check` checks:** that both files are present and readable: the transcript against B5.4, and
  the caption file's header, time lines, end after start, and text. It does **not** enforce the proposed
  limits or look for overlaps, so captions a mentor corrects by hand are not reported as broken because of them.
- **No audit entry yet (OPS-06):** this temporary command writes none. **PROPOSED:** the job runner that
  will call the step writes it, when it is built.
- **AI drafts:** a mentor must check the captions before the lesson is approved (C-09).

**Undo.** First run: delete `<lesson>/transcript.en.json` and `<lesson>/captions.en.vtt`. Re-run: move the
two `.trash/<lesson>/…<UTC>…` copies back over them (with the local store, a file move under `MEDIA_ROOT`).
The `.trash/` copies are not removed automatically yet.

**Real run (the worker, or the command by hand).** The `local` speech provider is the lab whisper.cpp server
(decision 0031). The command needs `SPEECH_PROVIDER=local`, `SPEECH_LOCAL_URL`, `SPEECH_MODEL` and
`VIDEO_DATABASE_URL`: every speech call is logged to `shared.model_calls` (provider, model, time, audio length,
cost; never the audio or the words), so without the database address, or with a database that is down, the
command stops **before** it takes out any sound and says so. The Compose worker passes the `SPEECH_*` settings
(empty unless set) and the pipeline passes `VIDEO_DATABASE_URL` to this step. The hosted speech provider is not
integrated.

**Scratch folder.** The video copy and the 16 kHz WAV live only in a temporary folder that is deleted when the
step ends, also when ffmpeg, the speech call or the write fails (tests with a fake runner and a fake provider).
It is **not** removed when the process is killed (`SIGKILL`) or the machine stops: such a folder stays in the
container's temporary space until the container is replaced.

**Run for real on the lab on 19 Dec 2026**, on a generated 8 s tone video (test data, no speech), with the real ffmpeg
and the real speech service: after a success and after a failure (speech service unreachable) the scratch folder was
empty and the lesson folder held only the expected files (decision 0031, "Gate 2 results"). The run needs the
database account to have INSERT on `shared.model_calls` and SELECT on its `id` column (the logger's `RETURNING id`),
and the speech task name fix of PR 491. **NOT VERIFIED:** the accuracy of the words, a long lesson, and a process
killed with SIGKILL (its scratch folder stays). The tests themselves still use a fake runner and the fake provider.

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
- **Long lessons are condensed.** The segments are sent as they are while their estimated size (characters
  divided by 3) fits `VIDEO_CHAPTERS_INPUT_BUDGET` (empty means 4000, the budget that met the 90-minute target on
  the CPU lab). A longer transcript is cut into equal time blocks and each block keeps only its first
  30 words, in the same `{start, end, text}` shape, so the prompt is unchanged. The chapters are then coarser:
  the model sees the start of each block, not all of it. `--dry-run` says when the input was condensed. Run 6
  (22 December 2026) failed because a 90-minute transcript was 63,532 tokens against that window. **At 4000 most
  ordinary lessons are condensed:** it starts at about 8 to 10 minutes. Up to about 10 minutes little or no text is
  lost; at 20 minutes the model sees only about half to 60% of the words, at 30 minutes a third to 40%. (From the
  condensing code run on made-up lessons at 110 and 150 words a minute, not measured on real transcripts.) Chapter
  quality at this budget has not been judged. A faster host can raise it; 20000 still fits the lab model's 32,768-token window.
  `python -m video.chapters` reads the variable from the environment; a bad value is refused in words.
- **Published lesson:** when `<lesson>/lesson.json` exists, the step (and `--dry-run`) stops before
  any model call, changes nothing and exits 2. New AI chapters for a published lesson need a
  mentor's approval through the `.pending/` flow of design section 9 (`POST /lessons/{id}/approve`, C-09).
  `--check` still works on it.
- **Checks:** the answer must match `contracts/chapters.v1.schema.json`, then the B6.2 rules in
  `libs/contracts` (end after start, in order, no overlap) and end at or before the video length:
  `--duration-s` when given, otherwise the shorter of the transcript's `duration_s` and the
  length of `720p.mp4` (the sound can run a few milliseconds past the picture). `model.run()` already retries
  once when the answer breaks the schema; this step runs the model once more when the chapter rules
  fail, or when the answer has no chapters (the contract allows `[]`, but a lecture with speech
  needs at least one). **Worst case: 4 model calls.** Then it stops with a clear error and writes nothing.
- **AI draft:** the file is a draft, not reviewed by a mentor (C-09). Mentor title editing and approval
  are on the review routes (`PATCH /lessons/{id}/chapters`, `POST /lessons/{id}/approve`).
- `--dry-run` reads the transcript and says what would be sent and written; it calls no model.
  `--check` is read only: exit 0 when `chapters.json` is valid, 1 when it is missing or breaks a rule.
  `--config` is a YAML file with the keys `lesson`, `duration-s`, `dry-run` and `check`; the command
  line wins (decision 0020). Exit code 2 is an error.
- **Re-run and undo:** a re-run overwrites `chapters.json` (a step overwrites its own output), after
  copying the old file to `.trash/<lesson>/chapters.<UTC time>.json` (with `-2`, `-3` and so on when
  that name is taken, so no backup is overwritten). If the new run fails, the old
  file stays as it was. Undo after a first run: delete `chapters.json`. Undo after a re-run: move the
  `.trash/` copy the command printed back to `chapters.json`.

**Call log.** A real run logs its model call to `shared.model_calls` (provider, model, time, tokens, cost; never the
transcript or the answer), on a connection of its own, so it needs `VIDEO_DATABASE_URL`. Without the address, or
with a database that is down, the command stops **before** the model is called, says so, and writes nothing (exit 2).
`--dry-run` and `--check` call no model and connect to nothing. The pipeline passes `VIDEO_DATABASE_URL` to this step.
The database account needs INSERT on `shared.model_calls` and SELECT on its `id` column, as for the speech step.

**Verified on the lab, 21 Dec 2026 (made-up lesson, local model, decision 0032).** The tests use the fake provider and a
fake connection; the real run wrote a `shared.model_calls` row for each call (task, attempt, outcome, token counts,
latency, model, prompt version; no transcript or answer text) and, for the summary, an `audit_log` entry with names only
(OPS-06). **Not a mislabel, but worth knowing:** when the chapter rules refused the first answer, the step ran the
task a second time (`RUNS = 2` in `video/chapters/step.py`). Each run counts its own schema retries from 1, so the two
rows seven minutes apart are both `attempt 1`; the log does not show that the second was a re-run by the step.
Not measured: real recordings.

## Summary step (FR-V-06)

`python -m video.summary <lesson> [--dry-run | --check] [--config FILE]` makes, previews or checks the
summary of a lesson. It is a **temporary development command**: design section 6 does not list it.

- **A run writes `summary.en.md` and one audit entry (OPS-06).** It needs `VIDEO_DATABASE_URL`, and refuses
  before the store or the model is touched without it. The entry is recorded in the same transaction as
  the write: no entry, no file. If only the final commit fails, the earlier file is put back (or the new one
  removed). If that also fails, the message says which file to restore or delete by hand. If the database
  saved the entry but the answer was lost, the log can hold an entry for a change that was put back.
- Ctrl+C during the commit also puts the file back. A killed process cannot: check the audit log after one.
- The database account needs `INSERT` on `shared.audit_log`. No migration grants it: database roles and grants,
  and who creates them on the `tools` host, are still open in decision 0024. **NOT VERIFIED** on the lab database.
- The entry names `system:video-summary` and the lesson folder's slugs. A command has no LTI course, so the
  course context id is empty.
- It reads `transcript.en.json`, asks the model only through `libs/model_interface` (task `video_summary`,
  **PROPOSED**) and keeps a replaced file under `.trash/<lesson>/`.
- **Long lessons are condensed**, as for chapters: while the segments' estimated size fits `VIDEO_SUMMARY_INPUT_BUDGET` (empty means 20000) they are sent as they are; a longer transcript is cut into equal time blocks that keep their first 30 words. The summary is then based on the start of each block. `--dry-run` says when the input was condensed. Not run on a real long lesson yet.
- At most 4000 characters. An answer with HTML, a link, an image or a web address is refused.
- **Switched off by default:** `FEATURE_SUMMARIES=true` turns it on. When off, nothing happens; exit 0.
- **Published lesson** (`lesson.json` exists): refused; exit 2.
- **AI draft:** a mentor must check it (C-09). Approval is `POST /lessons/{id}/approve` on the review routes.
- `--config` is a YAML file with `lesson`, `dry-run` and `check`; the command line wins (decision 0020).
- **Undo:** copy the earlier file back from `.trash/<lesson>/`, or delete `summary.en.md`. The audit entry
  stays.

- **Call log.** The model call is logged to `shared.model_calls` (never the transcript or the answer) on a second
  connection of its own, so the record stays if the audit transaction rolls back. A real run stops before the model
  is called when that connection cannot be made (exit 2, nothing written). The database account needs INSERT on
  `shared.model_calls` and SELECT on its `id` column.

**Verified on the lab, 21 Dec 2026 (made-up lesson, local model, decision 0032).** The tests use the fake provider and a
fake connection; the real run wrote a `shared.model_calls` row for each call (task, attempt, outcome, token counts,
latency, model, prompt version; no transcript or answer text) and, for the summary, an `audit_log` entry with names only
(OPS-06). The summary step makes one model call, with no step-level re-run, so its run wrote one row (`attempt 1`).
Not measured: real recordings.

## Checkpoint questions (FR-V-14, part)

`video/checkpoints/step.py` drafts the questions of one chapter with the model task
`video_checkpoints` (design 15.3). Every answer is a draft for a mentor (C-09). Questions with
repeated answers or a link are left out. A link is a web address, a name ending `.com`, `.org`,
`.net` or `.edu`, or a Markdown link; other bare names are not detected. HTML or code from the
lecture is kept as plain text.

```
python -m video.checkpoints courses/<course>/<module>/<lesson> [--chapter N] [--dry-run | --check | --remove] [--config FILE]
```

- **Needs** `FEATURE_CHECKPOINTS=true` (default `false`), an approved lesson, its `chapters.json` and
  `transcript.en.json`, and `VIDEO_DATABASE_URL`. It makes one model request per chapter and saves each
  result in `video.checkpoint` as a `draft`. It never approves.
- **Revisions.** The first drafting is revision 1, and drafting a chapter again replaces its draft. When a
  lesson's rows are all `stale`, the next drafting starts the next revision, so an activity `idnumber` is
  never reused. An approved chapter is kept as it is; drafting one again is refused until the approval routes
  exist.
- **`--dry-run`** shows the plan and calls no model. **`--check`** says which chapters have no questions or
  are stale (exit 1), and changes nothing. **`--remove`** is the undo: it deletes the lesson's checkpoint rows
  (with `--dry-run` it only counts them); it needs only that the lesson exists, so it still works after the lesson stopped being approved, and it does not read the media store; activities already added to Moodle are removed there by hand.
- **The worker job (OPS-10):** drafting for a whole lesson runs in the worker, not in a web request. `video.checkpoints.jobs.queue_drafting(db, lesson_id, chapter, by_sub)` adds one job of kind `checkpoints` for a ready, approved lesson (a second press of the same scope, all chapters or the same chapter, while one is queued or running returns the same job; another scope gets its own job). The worker takes it after the pipeline jobs, makes one model request per chapter as the command does, and records the job and one `checkpoints` step. There are no retries (`max_attempts` 1): a chapter that fails is named by its number in the job's error ("Chapters 2, 3 were not drafted. Draft them again.") and the mentor presses the button again. The chapter, if only one, is kept in `pipeline_version` as `checkpoints:<n>`. A job whose worker stopped is failed after the step time limit plus 10 minutes. Compose passes `FEATURE_CHECKPOINTS`, `VIDEO_CHECKPOINT_QUESTIONS` and `VIDEO_CHECKPOINT_INPUT_BUDGET` to `video-worker`. No route queues it yet (the next pull request), so only code and tests call `queue_drafting` for now.
- **`--config FILE`:** a YAML file with the keys `lesson`, `chapter`, `dry-run`, `check` and `remove`. The command line wins, also when it turns an option off: `--no-dry-run`, `--no-check` and `--no-remove` override a `true` in the file.
- **Errors:** every message says what happened and what to do and holds no lesson text, chapter title, folder name or raw error text; a model failure shows only its type. `--dry-run` names the revision it would use.
- **Exit codes:** 0 done or OK, 1 a chapter was not drafted or `--check` found a problem, 2 error. A model or provider failure on one chapter is recorded for that chapter (its type only) and the other chapters are still tried.
- Every draft and every removal writes an audit entry without lesson text (OPS-06); model calls are logged to
  `shared.model_calls`.

| Variable | Used for | Default |
|---|---|---|
| `VIDEO_CHECKPOINT_QUESTIONS` | Most questions per chapter, 1 to 10 | 3 (G-9 lab run, Video's part alone: 4 min 55 s, a partial result; `docs/releases/r5.md`) |
| `VIDEO_CHECKPOINT_INPUT_BUDGET` | Most estimated tokens of a chapter's transcript per call | 4000 |

Compose does not pass these two, or `FEATURE_CHECKPOINTS`, to the worker yet; the pull request that adds the worker job does.

## Lecture player page (FR-X-02 and FR-X-03, part; Release 6)

The page `#/play/{id}` plays a ready lesson from `GET /lessons/{id}/player`; the lesson page links to it only when
that route answers (it exists only with `FEATURE_PLAYER=true`).

- With a `camera` and a `screen` track there are six layouts; the last one chosen is remembered per course in the
  browser. With one track the `main` video plays alone. Sound comes from the screen track.
- One play button, position bar and speed (0.5× to 2×) drive both videos. While playing, the camera is nudged or
  moved to stay within 100 ms of the screen, and both pause while either is loading. **The drift has not been
  measured in a browser.**
- Slide thumbnails and a chapter list move both videos; the present one is marked, and chapters have marks on the
  position bar.
- Captions are off until a language is chosen. When caption files come from another address than the page, the
  media server must allow that address (CORS), or the video does not load.
- A transcript panel (`GET /lessons/{id}/player/transcript`) follows the lecture, seeks on a click and can be
  searched. It is not shown when the lesson has no usable transcript.
- Low-data mode plays the `360p` copy (`main-low`) alone, or without one turns the camera off; a lesson with one video and no copy says reduced quality is not
  available. The page offers it
  after two stalls within a minute. How much data it saves has not been measured.
- Each shown pane has a **Full screen** button. A cue leaves full screen so that its question can be seen. At phone
  width the panes stack and the controls are larger.
- A divider between the two panes is dragged or moved with the arrow keys; chapters and transcript sit beside the
  panes on a wide screen; the thumbnail strip can be closed.
- If the camera fails the slides play on; if the screen track fails the `main` video is shown.

## Lesson of a Moodle activity (FR-X-01, part; Release 6)

With `FEATURE_PLAYER=true`, a mentor who opens the tool from a Moodle activity chooses which lesson that activity
opens (only a ready one can be saved); later launches from it go straight to the player. `GET` and `PUT /placement`; the choice is kept in
`video.placement` (migration `0007`; undo: `db_migrate down video`, which deletes the choices). Learners cannot use
it yet.


## Expiring media addresses (FR-X-11, part; Release 6)

`MEDIA_SIGNING=hmac` (with `MEDIA_SIGNING_SECRET`) or `s3` makes the player's addresses expire after
`MEDIA_URL_TTL_S` seconds; the page takes new ones a minute before and carries on playing. If none have arrived
when they expire, it says to open the lecture again from the Moodle course, stays at the same place and keeps asking. The default `none` gives
plain addresses, so FR-X-11 is not met with it.

With `hmac`, **the addresses protect nothing until the media proxy checks them.** The proxy sends each media request
to `GET /media-auth` with the browser's path and query in `X-Original-URI`, as it does for `/uploads-auth`; 204 allows,
403 refuses. That proxy change has not been made or tried on the lab, and it needs the guide's agreement: the Moodle
snippets use plain addresses, so the check must not cover the paths they read.

## Watch progress (FR-X-13, part; Release 6)

With `FEATURE_PLAYER=true` and `FEATURE_PLAYER_PROGRESS=true`, `GET` and `PUT /lessons/{id}/progress` read and save the
signed-in person's watched time ranges. The player page saves them every 15 seconds and on pause, and starts where
the person stopped. What is not yet saved is sent when the tab is closed, though a browser may still drop it. If the
session has ended the page says to open the lecture again from Moodle, and keeps the place in the browser for that person only (issuer and subject, so two people on one browser never
resume at each other's place). Each save carries an `order`, higher than the one before:
the tabs of one browser share the count, and it starts from the stored one, so a device with a slow clock is not
ignored. One save is on its way at a time, except the one sent as the tab is left, which cannot wait and also sends
again what an unanswered save carried. The server keeps the position and layout of the save with the highest `order`;
a save arriving late only adds its ranges (a save with no `order` still overwrites). Two tabs that count the same
at once are settled by a random name each page sends (`writer`), whichever arrives first. A page whose save lost
sends its position and layout once more with a higher `order`, so the page that saved something last holds the position. What is done before the first read is answered is kept and sent when the answer says progress is on;
a page being left sends at once. Leaving the tab saves also a seek
made while paused. Learners cannot use it.
Migration `0008` adds the tables and `0009` the `order` column (undo: its `.down.sql`).

Delete the progress of one lesson or one person (`--check` and `--dry-run` change nothing; a real run asks for `yes`):

```
python -m video.progress remove --lesson courses/<course>/<module>/<lesson> --dry-run
python -m video.progress remove --sub <LTI sub> --iss <platform issuer>
```

**A deletion cannot be undone except from a database backup.** A removed lesson's rows are deleted when it is purged,
30 days after removal.

## Activities during the lecture (FR-X-12, part; Release 6)

The player pauses at each moment of `cues.json`. Approved checkpoint questions are drawn by the player
(`GET /lessons/{id}/activities/{ref}`); nothing is graded or stored. A picture is shown; a `url` cue is framed only
from a host listed in `PLAYER_ACTIVITY_HOSTS`; any other activity links to the course in Moodle. A required quiz
must be answered to go on, and seeking past it stops at it; going back is allowed. If its questions cannot be loaded it stays shut, with a
button to try again. Cues at the same moment open one
after the other. What has been done is remembered only until the page is left.

A required cue for another Moodle activity only asks the viewer to see the link: **Continue** is enabled once the link
is shown, whether or not it was opened. The player cannot tell whether the activity was completed in Moodle, so
`required` does not mean completion there. A required checkpoint quiz is different: every question must be answered.

## Reviewing checkpoint questions (routes, FR-V-14 part)

With `FEATURE_CHECKPOINTS=true` (Compose passes it to `video-web`, default `false`; with it off the routes do not exist) the web service has these routes for a mentor or administrator of the lesson's course (a lesson of another course is "not found"; every change needs the CSRF header):

| Route | Does |
|---|---|
| `GET /lessons/{id}/checkpoints` | The cards of the current revision (chapter, title, times, state, questions) and whether a download is possible |
| `PATCH /lessons/{id}/checkpoints/{chapter}` | Saves the edited questions of a chapter. Each question is checked (no link, answers differ, limits as the model's answer). An empty list drops the chapter. Editing an approved chapter makes it a draft again and takes its cue away. |
| `POST /lessons/{id}/checkpoints/approve` | Approves one chapter (`{"chapter": N}`) or every drafted chapter (no body), then rewrites `cues.json` from the approved chapters only, in one step. Pressing it twice changes nothing the second time. |
| `GET /lessons/{id}/checkpoints/download` | The zip of the **approved** chapters only: one `.h5p` file per chapter and a `course.yaml` fragment, built at download time and never kept, so a draft, edited, dropped or stale chapter is never in it. Titles are the ones in `chapters.json` now. Refused in words ("No chapter is approved yet…") when nothing is approved. A read, so no CSRF header; sent as a `no-store` attachment (`checkpoints.zip`). After adding each file to the course, set the activity's grade type to **None**. |
| `POST /lessons/{id}/checkpoints/draft` | Queues the drafting of every chapter (no body) or one (`{"chapter": N}`) and returns `{"queued": true, "job": id}`; the worker does the model calls. Pressing it twice returns the job already waiting. A lesson that is not ready and approved is refused (409). |

Approving a re-processed version of a lesson makes its checkpoints `stale` ("made for an earlier version") and leaves `cues.json` empty; nothing is drafted or published by itself. Every approve and edit writes an audit entry without lesson text. If the commit fails after `cues.json` was written, the old file is put back, and every approve and edit rebuilds the file from the approved rows, so it heals itself. The draft route queues the drafting job; the worker makes the questions.

**The lesson page (FR-V-14 part).** For a lesson that is ready and approved, `LessonDetailPage` shows a "Checkpoint questions (AI draft)" section (`pages/CheckpointsSection.tsx` with the cards of `CheckpointCards.tsx`). It loads `GET lessons/<id>/checkpoints`; when the service has `FEATURE_CHECKPOINTS` off that route is a 404 and the section is not shown at all, and an answer that is not a list of cards is ignored. A mentor can draft all chapters or one again (`POST .../draft`, which queues the job: the page says it can take a few minutes and has a Refresh button), edit and save a chapter (`PATCH .../<chapter>`), approve one chapter or all drafts (`POST .../approve`) and download the zip (`GET .../download`). Every question is shown as plain text and written by React as text, never as markup.

## Manifest step (FR-V-08)

`python -m video.manifest <lesson> --title TEXT [--dry-run | --check] [--config FILE]` checks the lesson's
files and writes `cues.json` (an empty list, if there is none) and then, **last**, `lesson.json`. It is a
**temporary development command**: design section 6 does not list it.

- **Required:** `720p.mp4` (1280x720, H.264, AAC), `poster.jpg`, `captions.en.vtt`, `transcript.en.json`,
  `chapters.json`. **Listed when present:** `360p.mp4`, `camera.mp4`, `screen.mp4`, `slides.json`,
  `summary.en.md`.
- Nothing is written when a file is missing or invalid, or a chapter, slide or cue time is past the video
  length. A lesson that already has `lesson.json` is refused.
- The lesson folder must be `courses/<course>/<part>/<part>`; another `MEDIA_PATH_TEMPLATE` is not read yet.
- `source` is left out (no uploader is known yet). `pipeline_version` is `1.0.0` (**PROPOSED**).
- **Publishing is not approval:** AI files are still drafts until a mentor approves them (C-09, `POST /lessons/{id}/approve`).
- **Undo:** delete `lesson.json`, and `cues.json` if the command says it wrote it.

**NOT VERIFIED** with a real ffprobe or a real lesson: the tests use a fake runner.

## Camera and screen tracks (FR-V-02)

The upload form takes an optional camera video and an optional screen video next to the lecture. They are **not
processed** (PRD FR-V-02), so each must already be an **mp4**: the upload service refuses another type with a message
saying to export it as mp4. After the lecture's transcode is queued, the first step of the job, `validate`, checks
each one again and copies it into the lesson folder as `camera.mp4` or `screen.mp4` (B6.2), where the manifest step lists
it. A re-process does the same in the waiting folder, so the new `lesson.json` still lists them.

`python -m video.tracks FOLDER [--camera FILE] [--screen FILE] [--dry-run | --check] [--config FILE]`: FOLDER ends in
`courses/<course>/<module>/<lesson>`. Everything is checked before anything is written (a file that is missing, a link,
empty, over 4 GB, or not an mp4 by its first bytes is refused); each file is copied to a part file and renamed, so a
failure leaves no half file; the source stays for retention (FR-V-15). An audit entry is recorded first (OPS-06), so
without `VIDEO_DATABASE_URL` nothing is written. Exit codes: 0 done or OK, 1 `--check` found a problem, 2 error.
`validate` is optional: if it fails, the lesson still becomes ready without the track, and the status page shows the
reason. With no camera or screen file it is skipped. **Undo:** delete `camera.mp4` and `screen.mp4` and build the lesson
file again. **NOT VERIFIED:** on real recordings; only fake mp4 files were used.

The page sends the camera and screen files first and the lecture last, because the job starts when the lecture is done
and must find the others. A client that uploads the lecture first may find its camera file missing.

## Slide index step (FR-V-07)

`python -m video.slides <lesson> [--threshold N] [--dry-run | --check] [--config FILE]` finds slide changes
in `720p.mp4` with ffmpeg and writes `slides.json` and 320 px thumbnails `slides/001.jpg`, ... It is a
**temporary development command**: design section 6 does not list it.

- **On by default** (`FEATURE_SLIDE_INDEX`). When `false`, a run changes nothing and exits 0.
- The first frame is always a slide. **PROPOSED:** a change needs a scene score above 0.3 (`--threshold`)
  and at least 2 s since the last slide. No slide text is extracted.
- **Published lesson** (`lesson.json` exists): refused; exit 2.
- ffmpeg settings: `FFMPEG_PATH`, `FFPROBE_PATH`, `FFMPEG_TIMEOUT_SECONDS`.
- **Undo:** first run: delete `slides.json` and `slides/`. Re-run: move the files from the printed
  `.trash/<lesson>/slides.<UTC>/` folder back.

**Checked:** the ffmpeg arguments were run by hand with the proposed LGPL build (n8.1.3) on a generated
15 s clip with two changes: slides at 0, 5 and 10 s, 320x180. **NOT VERIFIED:** the step itself against a
real ffmpeg, and real lecture slides (the threshold is untested on them).

## Job queue (OPS-10)

With `VIDEO_DATABASE_URL` set and `MEDIA_STORAGE=local`, the worker claims queued `process` jobs from
`video.job` and runs transcode, captions, chapters, summary, slides and the lesson file, each as its own program,
recording every step in `video.step`.

- A required step that fails queues the job again after 60 s times the attempts made, until `max_attempts`; then
  the job and lesson are `failed`. Steps that already succeeded are not run again.
- Summary and slides are optional: a failure is recorded and the job goes on. A switched-off one is `skipped`.
- A job left `running` by a stopped worker is queued again after the step time limit plus 10 minutes.
- Each step gets only the settings it needs: no database password or other service's key unless it uses it.
- A worker whose job was recovered stops, and cannot change the new holder's steps.
- Claim, success, retry, failure and recovery each write an audit entry (`system:video-worker`, OPS-06).
- Nothing creates `process` jobs yet; the upload (FR-V-01) will.
- **Process again (FR-V-11):** `python -m video.reprocess courses/<course>/<module>/<lesson>` (`--check`,
  `--dry-run`, `--config`) queues a `reprocess` job for a ready lesson whose raw upload still exists. The
  lesson stays ready. The new files are written under `.pending/<folder>/`: an approved lesson's wait there for
  approval; a draft lesson's replace its folder only when the run has finished, and the old folder is kept at
  `.trash/<folder>/reprocess-<job id>/`. **Undo:** set the job's state to `failed` before it runs; for a draft
  lesson that has run, move that old folder back.
- **Undo:** stop the worker. To run a lesson again, set its job's `state` to `queued`.
- **Image test** (builds the image, so it runs only when asked):
  `DOCKER_IMAGE_TESTS=1 python -m pytest modules/video/tests/test_video_image.py`. It starts every step in the
  built image and runs the chapters step to a written file with the fake model provider.
- **ffmpeg is in the image** (FR-V-03, decision 0026): the pinned LGPL static build (`ffmpeg-n8.1.3-1018-g945159fc5b`,
  with libopenh264 and the native AAC encoder), unmodified and run as a separate program. A build stage
  (`modules/video/docker/fetch_ffmpeg.py`) downloads it over https, refuses it unless its SHA-256 matches, and takes out
  only `ffmpeg`, `ffprobe` and the licence text (`/usr/share/doc/video-ffmpeg/LICENSE.txt`). The image sets
  `FFMPEG_PATH`, `FFPROBE_PATH` and `FFMPEG_H264_ENCODER=libopenh264`, so nothing is needed in `.env`. To change the
  build, change `FFMPEG_URL` and `FFMPEG_SHA256` in the Dockerfile together (they are `ARG`s, so `--build-arg` also works),
  and update decision 0026. **Undo:** revert the pull request; the image then has no ffmpeg.
  **For the lab and the test data only** (the guide, 8 December): the release has no source archive, so do not hand this
  image to anyone, and the H.264 patent point is open for real learners.
- **The input limit:** every ffmpeg and ffprobe call that reads an upload carries
  `-protocol_whitelist file -format_whitelist mov,matroska,webm` (`video/transcode/limits.py`), so an upload can only be a
  local MP4, MOV, Matroska or WebM file. An AVI, an HLS playlist (which could name a web address) and an ffconcat
  list are refused with "Format not on whitelist". A refused file ends the step as a failed step with the usual safe message.
- **Checked on the real build, in this image, on a laptop:** `ffmpeg -version` (no `--enable-gpl`, no `--enable-nonfree`),
  both encoders, the five command lines (transcode, remux, poster, audio, slides) on a generated 6-second clip, and the
  input limit (MP4, MOV, MKV and WebM allowed; AVI, HLS and ffconcat refused). **NOT VERIFIED:** on the `tools` host, on a real
  lecture, picture quality and speed (G-7), and with a real speech service or model.

## Lesson names and record (part of FR-V-02)

`video.lessons` turns the upload form's module and lesson numbers and titles into the B6.1 folder
(`courses/<course>/01-<module>/02-<lesson>`) and records the lesson as `uploading`, with an audit entry. A
second lesson with the same folder is refused. **`POST /lessons`** (JSON: `module_number`, `module_title`,
`lesson_number`, `lesson_title`) is the route behind the upload form. It takes the platform and course from the
checked session, never from the form, and names the course folder from the course's short name in
`shared.course_link`; a course with no name on file there is told to open Video once from Moodle as a teacher.
It needs the sign-in check (a mentor or administrator, SEC-02) and the CSRF header and `Origin` (SEC-09); the
answer is `201` with `id`, `lesson` and `folder`, `409` for an existing lesson, `422` for a bad form. **The upload form
calls it.** **Undo:** delete the lesson row; no file is written.

## Uploads (FR-V-01, part of FR-V-02)

Resumable chunked uploads use the tus protocol. Three pieces work together; the upload page uses them.

- **`video-tusd`** (`tusproject/tusd`, pinned, MIT) receives the chunks and keeps the unfinished file under
  `tus/` in the media folder. Published on `127.0.0.1` only (`VIDEO_TUSD_PORT`).
- **`video-upload-hooks`** (`video.uploads.hooks_web`) answers tusd. Before an upload starts it checks the session
  (mentor of the lesson's course, or an administrator of the platform), the page (`X-LearnOps-CSRF` and `Origin`,
  SEC-09), the name and size (`video.uploads.checks`) and that the lesson waits for that file, then writes the
  `video.upload` row and an audit entry. When the file is finished it checks the **first bytes** against the
  extension (SEC-05), moves it to `raw/<lesson id>/<role>.<ext>` and, for the main file, queues the lesson for
  processing (`process` job). A file that is not a video is deleted and the upload marked `aborted`. If the database fails after the file was moved, the file is put back in `tus/` and the upload stays `in_progress`; the same finish call again completes it (it also finds a file already in `raw/`). If the upload was stopped meanwhile, the moved file is removed unless a completed upload recorded that same raw file. Two finish calls that overlap are safe: the one that finds the file already moved carries on. **It has no
  ports and must never be published:** the finish and stop calls carry no session.
- **`GET /uploads-auth`** (in `video-web`) is the check the reverse proxy makes before **every** request under
  `/uploads/` (SEC-02). Another person's upload answers 403, the same as one that does not exist, so no one learns it exists. It is 403 and not 404 because nginx's `auth_request` accepts only 2xx, 401 and 403 from the check and turns any other status into a 500.

**Virus scanning (SEC-05 assumption).** Uploads are **not** scanned for viruses or other malware. The tool assumes that
a mentor or administrator uploads only a recording they made or are allowed to use, and that the machine that made it is
clean. What it does check: the size limit, the extension, the first bytes (a real video container) and, in the transcode
step, that ffprobe and ffmpeg can read the whole file; a file that fails is not published. A file stays under `tus/` and
`raw/`, outside any web root, and is never served as it was uploaded. A site that needs a scan adds one in front of
the media folder (for example ClamAV on the upload folder); the tool has no setting for it.

The reverse proxy is not part of Compose. With nginx it looks like this (keep `/uploads-auth` internal):

```
location = /uploads-auth {
    internal;
    proxy_pass http://127.0.0.1:8010/uploads-auth;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header X-Original-Method $request_method;
    proxy_set_header X-Original-URI $request_uri;
}
location /uploads/ {
    auth_request /uploads-auth;
    client_max_body_size 100m;
    proxy_request_buffering off;
    proxy_pass http://127.0.0.1:8020;
}
```

**Behind a path prefix (the lab serves Video under `/video/`).** Set `VIDEO_ROOT_PATH=/video` (see "Serving") **and**
`VIDEO_TUSD_BASE_PATH=/video/uploads/`, so that `/uploads-auth` strips the prefix before it looks the upload up and `tusd`
builds its upload addresses with it (`-behind-proxy` supplies the host and `https`). The upload location is **not** stripped:
`proxy_pass` has no path, so `tusd` sees the same address the browser used. The page already uses a relative address
(`../uploads/`), so it needs no setting. The sibling of the page block in "Serving", in the same file:

```
location = /video-uploads-auth {
    internal;
    proxy_pass http://127.0.0.1:8010/uploads-auth;
    proxy_pass_request_body off;
    proxy_set_header Content-Length "";
    proxy_set_header X-Original-Method $request_method;
    proxy_set_header X-Original-URI $request_uri;
}
location /video/uploads/ {
    auth_request /video-uploads-auth;
    client_max_body_size 100m;
    proxy_request_buffering off;
    proxy_http_version 1.1;
    proxy_set_header Host              $host;
    proxy_set_header X-Forwarded-For   $remote_addr;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-Host  $host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header Forwarded         "";
    proxy_read_timeout 300s;
    proxy_send_timeout 300s;
    proxy_pass http://127.0.0.1:8020;
}
```

**The page also reads its login token from `<prefix>/lti/session`** (a relative link). Without a rule for it, that request falls
into `location /video/` and reaches `video-web`, which has no such route, so every upload is refused. An exact-match rule wins
over `location /video/`, so it disturbs nothing else. It goes to the gateway, with the same proxy headers as its default rule:

```
location = /video/lti/session {
    proxy_pass http://<gateway address>/lti/session;
    proxy_http_version 1.1;
    proxy_set_header Host              $host;
    proxy_set_header X-Forwarded-For   $remote_addr;
    proxy_set_header X-Forwarded-Proto https;
    proxy_set_header X-Forwarded-Host  $host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header Forwarded         "";
}
```

After the reload, `curl -sk -o /dev/null -w '%{http_code}' https://<host>/video/lti/session` prints `401` (the gateway answered,
there is no login); `404` means the rule is missing.

**Verified on the lab tools machine, 18 December 2026** (generated test files, lab Moodle launch as a mentor; the checks wrote
their findings in issue 112):

| Check | Result |
|---|---|
| Upload of a 123 MB file through nginx | the SHA-256 of the uploaded `main.mp4` equals the original; the page says "Uploaded. The lesson is queued" |
| 700 MB upload, `docker compose restart video-tusd` at about half | the page asked to choose the same file again; it **resumed from where it stopped**, not from 0%; the two SHA-256 are equal |
| About 3.7 GB upload | the two SHA-256 are equal |
| Learner launch | refused with 403 `launch_role` (checked by Shraddha on the gateway) |
| Smoke test (`python -m video.smoke`) through the prefix | health, create lesson, upload, transcode and status list **passed**; captions, chapters, slides and `lesson.json` **not run** (no speech service) |

Two findings from these runs:

- **The worker image must be rebuilt after this change.** The smoke test runs inside `video-worker`. An image built before
  this change refused a base address that ends in `/video`. `docker compose build video-worker`
  from the current checkout fixed it.
- **The smoke test's cleanup is too early on a lab without a speech service.** It removes its lesson straight after the
  transcode step, but the `transcribe` job is still waiting or being retried, so `video remove` refuses the lesson as busy.
  After the lesson showed "Failed (Failed at: transcribe)", `python -m video.remove <lesson folder>` worked (the folder goes
  to the trash for 30 days). A follow-up should make the cleanup wait or accept the failed state; it is not part of this change.

**NOT VERIFIED:** an upload that is cut by something other than a `video-tusd` restart (for example a network drop or a
restart of nginx), and uploads of files above 4 GB.

`UPLOAD_CHUNK_MB` (default 90, at most 95) is the size of each part the browser sends, to stay under that 100 MB limit. The page
asks the service for it (`GET /upload-settings`, any signed-in session, answer `{chunk_bytes, max_bytes}`) before every upload, so
changing the setting needs a restart of `video-web` and no new build. If the page cannot read it, nothing is sent, because
guessing a size could break the proxy limit. A value above 95 or not a whole number stops `video-web` at start.
Both upload services run as `VIDEO_UID:VIDEO_GID`, which must own `VIDEO_MEDIA_DIR`. S3 media storage is **not
set up for uploads**: the hook service needs `MEDIA_STORAGE=local`, and tusd's own S3 settings are not added.
**Lab, 17 December 2026:** `tusd` v2.10.1 started with the flags in `compose.yaml` once `-progress-hooks-interval`
was written as a time with a unit (`5s`); a bare `5000` made it print its help and stop. Compose now also gives the
worker and the web service the database address, the media folder and its owner (before, the worker started but took
no jobs). **NOT VERIFIED:** a real `tusd` talking to the hooks (the payloads follow its documentation, the tests use
copies of them; the hook service needs the gateway, which was not running), the proxy example, a 4 GB upload, a
resume after a restart. **Undo:** stop an upload with the tus `DELETE`; a finished file is removed
with `python -m video.retention --apply` after the retention period.

## Pages (front end, PRD C4.4)

The pages are React and TypeScript (strict), built with Vite to static files, in `modules/video/frontend/`.
Each file box on the upload form takes a video dropped on it or chosen with the file chooser (the chooser stays for the keyboard and screen readers). One video at a time, ending in mp4, mov, mkv or webm; anything else is refused in words. The ending is only a first check: the service checks the content (SEC-05).

Three pages (`#/upload`, `#/lessons`, `#/lessons/<id>`): the upload form (FR-V-02 with the camera and screen
files), the status list with retry (FR-V-10) and the lesson page with its steps, chapters with editable titles
(FR-V-05), slide thumbnails, a captions preview, approve / discard a waiting version / process again
(administrator only, FR-V-11, C-09) and a copy-snippet button for an approved lesson (FR-V-13). Media addresses are
put together from `media_base_url` and `folder` of the lesson detail (C-08); without them the page says to ask the
administrator to set `MEDIA_BASE_URL`. There is no summary page: the design has no summary route (see the pull request). They call the service's own
routes with relative links, send the CSRF token from `/lti/session` on every change, and send files in
90 MB parts with a small tus client (`src/tus.ts`) that carries on after a reload. The usual npm tus client is
not used: one of its packages has no licence on the registry, which the C-11 check refuses.

```powershell
cd modules/video/frontend
npm ci --ignore-scripts      # exactly what package-lock.json says, no install scripts
npm run dev                  # local page with reload
npm run lint; npm run typecheck; npm run format:check; npm test; npm run build
```

- **Vulnerability scan:** CI runs `npm audit --audit-level=critical` on the lock file (the guide's request with the
  first lock file, #366). It needs the npm registry, so it runs in CI and when you run it by hand, not offline.
- **Packages** are pinned exactly in `package.json` and `package-lock.json`. The licence rule and the check of
  every package's licence are in #366 (PRD C-11); this pull request cannot merge before it. `lightningcss`
  (MPL-2.0, a Vite dependency) is used **unmodified**, which the rule allows. Tests run in `happy-dom` (MIT), not `jsdom`: `jsdom` pulls in `mdn-data` (CC0-1.0, data
  only), which the check refuses unless the guide lists it. Add a package only after reading #366.
- **Serving:** `video-web` serves the built files at `/app/` when `VIDEO_STATIC_DIR` names the folder (the
  Docker image sets it). All links in the pages are relative, so a path prefix in front of the service works. **The launch address must end in `/app/`.**
  The service redirects `/app` to `/app/` itself. Behind a proxy that serves Video under a prefix and removes it (the
  trailing slash in `proxy_pass`), set `VIDEO_ROOT_PATH` (e.g. `/video`) and `VIDEO_FORWARDED_ALLOW_IPS` (the address the proxy
  reaches the container from; for nginx on the host, the Compose network's gateway address, which
  `docker network inspect <network> --format '{{(index .IPAM.Config 0).Gateway}}'` prints; never `*`). Compose passes them to
  `uvicorn` (`--root-path`, `--forwarded-allow-ips`), so the redirect keeps the prefix and the `https` scheme. Both are off by
  default. The proxy must replace the client's `X-Forwarded-*` headers, never append. The block used on the lab, in its own
  file `/etc/nginx/snippets/learnops-video.conf` (pages and launch only; the upload route is not in it):

  ```
  location /video/ {
      proxy_pass http://127.0.0.1:8010/;
      proxy_http_version 1.1;
      proxy_set_header Host              $host;
      proxy_set_header X-Forwarded-For   $remote_addr;
      proxy_set_header X-Forwarded-Proto https;
      proxy_set_header X-Forwarded-Host  $host;
      proxy_set_header X-Real-IP         $remote_addr;
      proxy_set_header Forwarded         "";
      proxy_read_timeout 300s;
      proxy_send_timeout 300s;
  }
  ```

  **Verified on the lab tools machine, 17 December 2026:** through nginx, `/video/health` and `/video/app/` answered 200 and
  `/video/app` redirected to `https://<host>/video/app/` (without the two settings it redirected to `http://<host>/app/`).
  A mentor launch from the lab Moodle through the gateway opened the Video app at `/video/app/` the same day (by hand; the
  learner refusal was checked later, see "Behind a path prefix" under uploads). Uploads behind the prefix are handled in the
  uploads section (`VIDEO_TUSD_BASE_PATH`, the `/video/lti/session` rule).
- **Headers (SEC-05):** every page response has `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`
  and a Content-Security-Policy (own scripts and styles only; images and media from `MEDIA_BASE_URL` only when it is
  an https address; no plugins). `index.html` is never cached; hashed files under `assets/` are cached for a year.
  **Launch: a new window (the guide's decision, issue 112, 17 December 2026).** The supported launch opens the Video
  tool in a separate tab or window, as for every baseline tool, because that keeps the session cookie first-party;
  embedding it would force `SameSite=None` (SEC-09). So `frame-ancestors` stays `'self'`: the pages cannot be shown
  inside a Moodle frame. Register the tool in Moodle to open in a new window. `VIDEO_FRAME_ANCESTORS` exists only for a
  later decision to embed; leave it empty. **The launch address must end in `/app/`.**
- **Docker:** a Node stage builds the pages from the lock file; the final image holds only the built files. The Python
  stages use the Bookworm-specific tag `python:3.12-slim-bookworm` (OpenSSL 3.0). It is still a moving tag, not an
  immutable pin (pin by digest if an exact image is wanted). On the lab network the TLS start of the plain
  `python:3.12-slim` (OpenSSL 3.5) timed out, so `pip` and the ffmpeg download failed (17 December 2026). The cause is
  not known: ask whoever runs the network before going back to the plain tag.
- **Strings** are all in `src/strings.ts` (UI-07), including the page title and the message for a browser without
  JavaScript: `index.html` has `{{appName}}` and `{{noScript}}` placeholders that Vite fills from that file, in
  `npm run dev` and in the build, so the message is in the HTML and shows without the React bundle. **NOT VERIFIED:** the Docker build (not run here), a browser
  at 375x812 and at 125 % and 150 % zoom (UI-02), a screen reader (UI-03), and the 2 s load time (UI-06).
- **Undo:** delete `modules/video/frontend/`; the service then serves no pages.

## Review routes (FR-V-05, FR-V-11, FR-V-13, C-09)

The web routes for the steps a mentor takes after processing (`video.review`). They call the code behind the
command line tools, so the rules are the same:

| Route                                | Who                    | What                                                                             |
| ------------------------------------ | ---------------------- | -------------------------------------------------------------------------------- |
| `PATCH /lessons/{id}/chapters`       | mentor, administrator  | `{"titles": [...]}`: new titles in order; times never change; audited            |
| `GET /lessons/{id}/snippet`          | mentor, administrator  | the relative path and the HTML to paste; refused while the lesson is an AI draft |
| `POST /lessons/{id}/approve`         | mentor, administrator  | approve the first run, or swap in a waiting version                              |
| `POST /lessons/{id}/discard-pending` | mentor, administrator  | drop a waiting version                                                           |
| `POST /lessons/{id}/reprocess`       | **administrator only** | queue a re-process; the new version waits for approval                           |

The course always comes from the session; a lesson of another course is "not found". Every change needs the
CSRF header. The service needs the same media settings as the worker (`MEDIA_STORAGE`, `MEDIA_ROOT` or the S3
ones) and `MEDIA_BASE_URL` for the snippet. **NOT VERIFIED:** the media folder mounted into `video-web` in
Compose (the Compose change comes with the upload service), the routes against a running gateway, and the pasted
snippet in Moodle 5.3.

## Lesson status (FR-V-10)

`GET /lessons/{id}` returns, besides the steps: `review_state` (`draft` or `approved`), `has_pending` (a
re-processed version waits for approval), `chapters` (`start`, `end`, `title`), `slides` (`t`, relative `thumb`
under `slides/`) `captions_preview` (the first five cues' text) and `summary` (the AI summary draft as plain text, empty when there is none; the page shows it as text, never as Markdown or HTML, so a mentor can check it before approving). They are read from the lesson's served
folder, never from `.pending/`. A missing or invalid file, or a media store that cannot be opened (a wrong or missing
setting, no folder), gives empty lists and a logged warning, so the page opens while a lesson is half processed.
A programming error is not hidden. No contract changes: these are API fields, and readers ignore unknown fields.

**Where the media is.** The detail also gives `folder` (the lesson's relative folder, for example
`courses/intro/01-basics/01-welcome`) and `media_base_url` (`MEDIA_BASE_URL` with no trailing slash). The page puts
a file's address together as `media_base_url` + `/` + `folder` + `/` + a relative path (`720p.mp4`, `poster.jpg`,
a slide's `thumb`), so the media is played from the media server and the tool stores no URL (C-08). `media_base_url`
is an empty text when `MEDIA_BASE_URL` is not set or is not a plain https address (no user name, query, fragment,
space or control character, and a host name and port that parse; a malformed value never stops the service from starting);
the page should then say so ("ask your administrator to set `MEDIA_BASE_URL`", UI-05). The list does not carry
these two. The media server must allow the Moodle site and this tool to read the files (CORS), as for the snippet.
Signing is `none`, so anyone who knows a path can open the file (design section 9).

With `VIDEO_LTI_GATEWAY_URL`, `GATEWAY_BASE_URL` (the address users open) and `VIDEO_DATABASE_URL` set, the web
service answers:

- `GET /lessons`: the launched course's lessons with state, current or failed step and its message.
- `GET /lessons/{id}`: one lesson with its steps. Another course's lesson is 404.
- `GET /bbb-poll`: `{"last_poll": <UTC time or null>}`, when the BigBlueButton poller last finished a poll without error.
- `POST /lessons/{id}/retry`: queues a failed lesson again and records an audit entry. It needs the session's token in
  `X-LearnOps-CSRF` (the `csrf_token` of `GET /lti/session`) and our own `Origin` (SEC-09).

Mentors and administrators only. These routes return data; the lesson list and lesson pages show them. The session
client is tested against the real gateway app (`libs/gateway_session`); **NOT VERIFIED** with a Moodle launch or in a
container. **Undo:** unset either variable to turn the routes off.

## Embed snippet (FR-V-13, part)

`video.snippet.core.snippet_for` gives a lesson's relative folder and the HTML (video and captions) to paste
into a Moodle Page, only for a `ready`, approved lesson of the launched course. The address is built from
`MEDIA_BASE_URL` (https) when asked and is not stored. The media server must send CORS headers for the Moodle
site. `GET /lessons/{id}/snippet` calls it and the lesson page has a copy button. **Checked by hand on the lab, 22 December 2026:** pasted into a Page of the lab Moodle (source view), the video plays and the captions show and toggle. Moodle's Video.js player took over the tag and drew a `width="100%"` video at about 125 px, so the snippet uses `width="720"` with `style="max-width:100%"`; pasted into a Page on the lab, that version shows at a normal size. The media address answered 403 until the lab's home folder could be passed through by nginx (a lab setting, not code). **NOT VERIFIED:** Moodle 5.3 itself, narrow screens, and a learner's view.

## Chapter title edits (part of FR-V-05)

`video.chapters.titles.edit_titles` replaces the titles in `chapters.json`, one per chapter; times never change.
The old file is kept under `.trash/`, the audit entry (with the number of titles changed) is recorded in the
same transaction, and a failed commit puts the old file back. `PATCH /lessons/{id}/chapters` calls it (sign-in check
and the review page). Edits of one lesson run one at a time
(a database lock), so a failed edit cannot undo another one; the later one wins and each keeps its own backup.
The chapters step does not take this lock. **Undo:** copy the
backup from `.trash/<lesson>/` over `chapters.json`.

## Audit entries of the commands (OPS-06)

`video.transcode`, `video.slides` and `video.manifest` record `<step>.start` before they write, with the
lesson folder's slugs (a transcode outside `courses/` is recorded without them). They need
`VIDEO_DATABASE_URL`; without it, or if the entry cannot be saved, nothing is written. `--dry-run` and
`--check` need no database. The entry says a run was started, not that it succeeded.

## Retention (FR-V-15)

```
python -m video.retention                      # list what is due; changes nothing
python -m video.retention --check              # exit 1 when something is due
python -m video.retention --apply              # delete due raw files and abandoned uploads
python -m video.retention --watch --apply      # the same every RETENTION_INTERVAL_HOURS (24) until stopped
python -m video.retention --apply --lessons    # also remove old lessons; asks for a typed yes
python -m video.retention --restore courses/<course>/<module>/<lesson>
python -m video.remove courses/<course>/<module>/<lesson>   # one lesson; --check, --dry-run; asks for yes
```

- **Raw upload files** are deleted `RETENTION_RAW_DAYS` (30) after the lesson is ready, never while a job waits
  or runs, and never from under `courses/`. The uploader's id is cleared with them.
- **Unfinished uploads** are removed 30 days after their last activity.
- **Lessons** are never removed automatically. With `VIDEO_LESSON_MAX_AGE_DAYS` set and `--lessons`, a ready lesson
  older than that moves to `.trash/removed/` and is hidden. Snippets for it stop playing until restored.
- Every change writes an audit entry. It needs `VIDEO_DATABASE_URL` and the storage settings.
- **A restored lesson keeps its age**, so if it is still older than `VIDEO_LESSON_MAX_AGE_DAYS` the next
  `--apply --lessons` removes it again (it asks first).
- **If a removal is killed midway** (power cut), the lesson is still listed but its files are under
  `.trash/removed/`: move them back by hand.
- **Deleting is in two parts:** a file is first held under `.trash/deleting/` and deleted only after the database
  change is committed; a failed commit puts it back. If the command says files could not be deleted, delete them
  there by hand.
- **Removed lessons** keep their files, and any version waiting for approval, in `.trash/removed/` for 30 days;
  after that `--apply` deletes them for good.
- **Undo:** `--restore` within 30 days. Deleted raw files and emptied trash come only from a backup.
- **On a timer:** `video-retention` in `compose.yaml` runs `python -m video.retention --watch --apply`. It is **off by
  default**: `docker compose --profile retention up -d video-retention`. The first pass runs at once, then every
  `RETENTION_INTERVAL_HOURS` (default 24, 1 to 168), each with a new database connection. It does what `--apply` does and
  nothing more: it never removes a lesson (that asks for a typed yes: run `--apply --lessons` by hand), and `--watch` is
  refused together with `--lessons`, `--check`, `--dry-run`, `--restore` or a `--config` that turns one on. A wrong setting
  in the first pass ends it with exit 2 (told once); a failure in a later pass is reported (the error's type only) and the
  next pass tries again. Watch it with `docker compose logs video-retention`; stop it with `docker compose stop video-retention`.
  **Undo:** stop the service; what a pass deleted is as undoable as with `--apply` (see above).
  **Seen on the lab, 21 Dec 2026:** with `RETENTION_INTERVAL_HOURS=1` the container (built from this branch) ran for 88 minutes
  with no restart. Its first pass at start said "Nothing is due." and a second pass followed on its own after the hour, also
  "Nothing is due."; nothing was removed. The lab media store held only made-up lessons, none old enough to be due, so a pass that
  deletes something was not seen there.
- **Not built:** emptying the other folders under `.trash/` (`replaced/`, `superseded/`, the per-lesson copies). They carry no
  record of when they were put there and the media store cannot list ages, so a rule for "older than N days" needs a design
  decision first (see `docs/traceability.md`). **NOT VERIFIED** on the lab host or with a real upload server.

## Approve or discard (C-09, part of FR-V-11)

`video.approval.core.approve` marks a `ready` lesson of the launched course as approved, with who and when and
an audit entry. If a re-processed version waits under `.pending/<folder>/`, it is moved into place first and
the old files go to `.trash/replaced/<folder>/`; if anything fails they are moved back.
`discard_pending` deletes the waiting version, and is refused while a run is queued or working. The backup from
the swap before is kept until the new swap is committed. `POST /lessons/{id}/approve` and `/discard-pending` call them. The files move one at a
time, so a reader in that moment can see a mix, but `lesson.json` stays until the new one replaces it. If a
failed swap cannot be put back, the message names the files. **Undo:** copy the old files back from `.trash/replaced/`.

## Backup and restore (OPS-08)

This is a **whole-tool** operation, not a Video-only one: back up the **whole** tool database (every module's
schema) **and** the media store, at the same time. A dump of only `shared` and `video` would restore a
`shared.schema_migration` table that says other modules' migrations are applied while their tables are missing.
Restoring **replaces every module's data** with what it was at the backup, so agree it with every module owner.

**Stop every writer first**, for both backup and restore: every module's web service and worker, the LTI
gateway, database migrations, and any command or scheduled task that writes (for Video: the step commands,
`video.retention`, `video.remove` and `video.reprocess`).

### Back up

```powershell
pg_dump -Fc -f learnops-tool.dump "<database address>"
```

- `MEDIA_STORAGE=local`: copy the whole `MEDIA_ROOT` folder, hidden `.trash/` and `.pending/` included. Note the number of files.
- `MEDIA_STORAGE=s3`: copy **every object** in `MEDIA_S3_BUCKET`, `.trash/` and `.pending/` included, with your
  provider's copy or sync tool. Keys start at the bucket root: keep each key exactly as it is, and any object
  metadata (such as content type). Note the number of objects.

Start the services again when both copies have finished without an error.

### Restore

1. With the writers still stopped, restore into an **empty** database whose accounts (roles) already exist:

   ```powershell
   pg_restore --exit-on-error --single-transaction -d "<empty database address>" learnops-tool.dump
   ```

2. Put the media **from the same backup** back: the whole folder at `MEDIA_ROOT`, or every object into an empty
   `MEDIA_S3_BUCKET` under the same keys. Compare the number of files or objects with the one you noted.
3. Check that the two match, with the Video settings (`VIDEO_DATABASE_URL`, `MEDIA_*`) pointing at the
   restored copies:

   ```powershell
   python -m video.restore_check --check
   ```

   Run it from `modules/video`, with `libs` on `PYTHONPATH`. It only reads. For every completed upload it wants
   the raw file; for every ready lesson it wants `lesson.json`, each file the manifest lists, `poster.jpg` and
   each slide thumbnail. Exit code 0 means nothing is missing, 1 lists what is, 2 means it could not run. It
   checks that files are **there**, not that their bytes are unchanged.

4. Start the services only when the restore exited without an error and the check passed.

A backup holds lecture recordings and personal data. Who may read it, how long it is kept and how it is
deleted are in `docs/data-map.md` ("Backups"). **Retention of source media does not remove backup copies.**
The database dump and restore were **tried** on a throwaway PostgreSQL 16; the check is tested on a local
folder with fake data. **NOT VERIFIED:** the media copy steps, the lab, the module's restricted account, and
**restoring from S3**.

## Speech service (lab candidate, decision 0031)

`compose.yaml` has `video-speech`: the whisper.cpp HTTP server built from the pinned tag by `modules/video/docker/speech/Dockerfile`
(no ffmpeg and no model inside). It is **off by default**. It was built and run on the lab, and the three gates of the decision (resources, audio handling, network) are recorded `VERIFIED` in decision 0031, **peer confirmation pending**; no B8.5 (real recording) audio is sent until the peer has confirmed all three. Until then only a generated test file is used.

```
docker compose --profile speech build video-speech     # downloads the source at the pinned commit; checks it
docker compose --profile speech up -d video-speech
docker compose --profile speech stop video-speech       # undo: nothing else changes; weights stay where they are
```

- **Weights are not in the image and not in Git.** Put `ggml-small.en.bin` in `VIDEO_SPEECH_MODELS_DIR` (readable by uid 10001), after
  checking its SHA-256 and SHA-1 against the decision record. The folder is mounted read-only.
- **No published port.** The service is only on the internal network `video-speech`, which only the Video worker shares. Set
  `SPEECH_LOCAL_URL=http://video-speech:8080`. The server has no login, so never add `ports:` to it.
- **Caps** (decision 0031, gate 1): `VIDEO_SPEECH_CPUS` (half the cores), `VIDEO_SPEECH_MEM` (`3g`, or `5g` for `medium.en`), 64 processes,
  read-only root, no capabilities, not root.
- **Transport:** `SPEECH_PROVIDER=local` now talks to this service through `libs/model_interface` (`speech_transport.py`; set
  `SPEECH_LOCAL_URL`, `SPEECH_MODEL`, `SPEECH_TIMEOUT_S`). It is tested against a fake server only; the first lab run with a speech
  clip confirms the real answer. The call logger (`PostgresCallLogger`, table `shared.model_calls`) is built and the captions step uses it; the chapters and summary steps do not log their calls yet.

## Model service (lab candidate, decision 0032)

`compose.yaml` has `video-model`: the llama.cpp HTTP server (`llama-server`, tag `v1.2.0`, built from the pinned commit by
`modules/video/docker/model/Dockerfile`, with no model and no web app inside). It is **off by default**. The image was built on the lab on
2026-12-19 (decision 0032, "Build check"; the Dockerfile was then corrected and rebuilt the same day, and the rebuild passed, see below),
and the service was started and exercised on the lab on 19 and 21 December with **made-up text only**: the 30,000-token call, both
services busy, the memory kill and its fix, a 48-minute soak, and the network checks (decision 0032, "Lab evidence, 21 December 2026").
The three gates of the decision (resources, prompt and text handling, network) are recorded `VERIFIED` there **for the peer to confirm in
review**. **Still not verified:** a real transcript, the real chapters prompt with the interface's own validation, the call log through
the worker, and the 97-minute timing. The text above records the gate state of 21 December; what has run since is in `docs/releases/r3.md`.

```
docker compose --profile model build video-model       # downloads the source at the pinned commit; checks it
python modules/video/docker/model/fetch_weights.py ./models --dry-run   # says what would be downloaded
python modules/video/docker/model/fetch_weights.py ./models             # downloads about 4.4 GiB, keeps only files that match
python modules/video/docker/model/fetch_weights.py ./models --check     # read only: exit 0 when both files are correct, 1 when not, 2 on an error
docker compose --profile model up -d video-model
docker compose --profile model stop video-model        # undo: nothing else changes; delete the two files to remove the weights
```

- **`--config FILE`** (OPS-05, decision 0020): a YAML file with the keys `folder`, `dry-run` and `check`; the command line wins. A bad file, an unknown key or a wrong type is exit 2. The file names, sizes and hashes of the weights stay fixed in the code by decision 0032. It needs PyYAML (already pinned) only when `--config` is used.
- **Weights are not in the image and not in Git.** `fetch_weights.py` fetches the two Qwen2.5-7B-Instruct `Q4_K_M` files (Apache-2.0)
  from the publisher's Hugging Face repository at one pinned revision and keeps a file only when its size **and** SHA-256 equal the
  values in the decision record; a download that does not match is deleted. Run it only when the owner has said to download.
- **No published port.** The service is only on the internal network `video-model`, which only the Video worker shares. Set
  `MODEL_PROVIDER=local`, `MODEL_LOCAL_URL=http://video-model:8080` and `MODEL_NAME`. The server has no login, so never add
  `ports:` to it.
- **Caps** (decision 0032, gate 1): `VIDEO_MODEL_CPUS` (half the cores), `VIDEO_MODEL_MEM` (`8g`, memory and swap equal), 64 processes,
  read-only root, no capabilities, not root. The 8 GiB was checked on the lab on 21 December 2026: a 30,000-token call peaked at
  5.5 GiB, and a 48-minute soak with the settings below stayed at 4.9 GiB with no limit hit and no restart.
- **Server options:** context 32,768 tokens, one request at a time, no web page, no slots page, no metrics; `-to` is a socket timeout,
  not a limit on the whole call. **`--cache-ram 0`** turns off the server's own prompt cache: its default (8,192 MiB) is as big as the
  memory cap, and the kernel killed the server for memory on 21 December 2026 (decision 0032, "Lab evidence").
- **Time:** about 13 tokens per second for a 30,000-token prompt and about 22 for a 15,000-token one, so a 30,000-token call takes
  about 39 minutes. Set `MODEL_TIMEOUT_S` to at least 3600 on this VM; the Compose file passes it to `video-worker` (empty means the default of 120 s).
- **First lab build (2026-12-19):** the image built (156 MB) and `llama-server --version` reports commit `7b923e6`, but the build also
  **downloaded an unpinned prebuilt web UI** (`LLAMA_USE_PREBUILT_UI` is on by default). The Dockerfile now switches that off; the
  rebuild on the lab (2026-12-19) passed: no download in the log, "embedded 0 assets", same commit `7b923e6`. The web page is also
  refused at run time (`--no-webui`).
- **Gates (decision 0032):** the three gates are recorded `VERIFIED` on 21 December 2026 with made-up text, for the peer to confirm in
  review. **Still NOT VERIFIED:** a real transcript, the real chapters prompt with the interface's own validation, the call log through
  the worker, and the 97-minute timing. The restart on 21 December stays an open item in the decision. The transport and its
  total-timeout setting are in the transport pull request.

## BigBlueButton intake (FR-V-09, part)

```
python -m video.bbb            # fetch new recordings and queue them
python -m video.bbb --dry-run  # say what would happen
python -m video.bbb --check    # exit 1 when something is new; shows the last successful poll
python -m video.bbb --watch    # poll every VIDEO_BBB_POLL_SECONDS (300) until stopped
```

Off unless `FEATURE_BBB_INTAKE=true`; needs `BBB_URL` (https), `BBB_SECRET`, `VIDEO_DATABASE_URL` and the
storage settings. Each published recording with a **video** format is fetched once (from the BigBlueButton
server only) into `raw/<lesson>/`, recorded as a lesson under `courses/<course>/live-<cohort>/NN-<topic>`
with an audit entry, and queued for the normal pipeline. A download that the server cuts short (fewer bytes than its
Content-Length) or that takes over 4 hours counts as a failed try. A failed download is tried again on the next run, but only
**3 times** per recording: each failure is counted in a `video.job` row of kind `bbb_intake` (no worker claims it), and
after the third the recording is **given up on** and left alone, and its part-written file is deleted.

- **The video format's address is a player page (seen on the lab, 21 December 2026).** On the lab's BigBlueButton
  (3.0) the `<url>` of the `video` format is a web page with a player; the file (`video-0.m4v`) is named inside it,
  relative to the page. The intake therefore reads the page, takes the first `<video>` or `<source>` address that ends in
  `.mp4`, `.m4v` or `.webm`, and downloads that file, from the same server only. An address that already ends in a
  video file is used as it is. A download whose answer is a web page (`text/*`) is refused and counts as a failed try,
  so a page is never saved as `main.mp4`. **NOT VERIFIED** with another BigBlueButton version or with a page that
  adds the file by script.
- **NOT VERIFIED (App-C 4):** the recording metadata names (`video/bbb/mapping.py`) have not been seen on the
  lab. Cohort falls back to `all`.
- A recording is matched to a course through `shared.course_link`. The gateway writes that row after a verified
  mentor launch from the course (#592, decision 0015 item 5), so a course gets its row the first time a mentor opens
  Video from it. A recording of a course with no row is left until there is one. On 28 December 2026 the intake passed on
  the lab with such a row, with a short test meeting only (see `docs/releases/r3.md`).
- While BigBlueButton cannot be read, `--watch` doubles the wait, up to an hour. The last successful poll is kept
  in one `video.job` row of kind `bbb_poll`.
- **Status page:** the lesson list shows "Last check for new BigBlueButton recordings" (or that nothing has been checked yet),
  read from that row by `GET /bbb-poll` (any signed-in mentor or administrator; one time for the whole site, no course data).
  Seen on the lab on 21 Dec 2026 through the gateway, signed in as a mentor: the list says nothing has been checked yet and
  `GET /bbb-poll` answers `{"last_poll":null}`. The state with a time was not seen: it needs a finished poll (waits for the BBB fix).

**As a service.** `compose.yaml` has `video-bbb-poll`, which runs `python -m video.bbb --watch`. It is **off by
default**: `docker compose up` does not start it. To turn it on, set `FEATURE_BBB_INTAKE=true`, `BBB_URL` and
`BBB_SECRET` in `.env` (the secret is passed through from the environment, never written in the file), make sure
`VIDEO_MEDIA_DIR`, `VIDEO_UID` and `VIDEO_GID` match the media folder, then:

```
docker compose --profile bbb up -d video-bbb-poll   # start it
docker compose logs video-bbb-poll                  # what it did; says what is missing if a setting is wrong
docker compose --profile bbb run --rm video-bbb-poll python -m video.bbb --check   # last poll, what was given up on
docker compose --profile bbb stop video-bbb-poll    # stop it (undo: lessons it created stay; see below)
```

With the feature off the service prints that and exits; Compose does not restart it (`restart: on-failure:5`). A wrong
setting (the message names it) exits 2: Compose tries five times and then leaves it stopped, so `docker compose ps` shows
`Exited (2)`; fix `.env` and start it again. **After a reboot of the host it does not start by itself** (unlike the
services that use `unless-stopped`): run `docker compose --profile bbb up -d video-bbb-poll` again.

**A lab server with its own certificate authority and a name DNS does not know.** The service then fails with a
certificate error or "name not known". Add `modules/video/compose.lab-ca.yaml`, which mounts the authority's
certificate (public half) and sets `SSL_CERT_FILE` for this service only, and maps the server's name to its address.
Set `VIDEO_BBB_CA_FILE`, `VIDEO_BBB_HOST_NAME` and `VIDEO_BBB_HOST_IP` in `.env`, then add `-f compose.yaml -f
modules/video/compose.lab-ca.yaml` before `--profile bbb` in each command above. Undo: leave the second `-f` out and
recreate the service. A server with a public certificate and a DNS name needs none of this. **NOT VERIFIED on the lab yet.**
It has no port and no health check, because it is a loop and not a server; `--check` and the logs are how you look
at it. It stops between two polls, so `docker compose stop` waits up to 30 seconds and a download that is still
running is cut off; the half-written file is found and retried on the next poll. **NOT VERIFIED:** the service has not
been started against a real BigBlueButton or on the tools host (needs the lab).

- `--check` also lists recordings given up on and lessons still `uploading` after 24 hours (a download that was
  interrupted, perhaps for a recording since removed from BigBlueButton). Such a lesson keeps its lesson number
  until someone acts.
- **Find a lesson's id** from the recording id (`--check` shows both the recording and the folder):
  `SELECT id FROM video.lesson WHERE source_ref = '<recording id>';`
- **Retry a recording given up on** (after fixing the cause): `UPDATE video.job SET state = 'queued', attempts = 0,
finished_at = NULL WHERE kind = 'bbb_intake' AND lesson_id = '<lesson id>';`
- **Remove a lesson that never finished** (no file was queued, so no upload or process job exists):
  `DELETE FROM video.job WHERE lesson_id = '<lesson id>' AND kind = 'bbb_intake'; DELETE FROM video.lesson
WHERE id = '<lesson id>' AND state = 'uploading';` then delete `raw/<lesson id>/` from the media store if it is there.
- **Undo of a queued recording:** set the lesson's `removed_at`; the downloaded file is deleted by retention (FR-V-15).

## Smoke test (OPS-01)

`python -m video.smoke` runs one lesson through a running Video service the way a mentor would, for the
integration harness. It passed once on the lab tools host on 22 December 2026 (`docs/releases/r3.md`); it is not yet
inside the harness. Inside the Compose setup, run it with
`docker compose exec -e VIDEO_SMOKE_BASE_URL -e VIDEO_SMOKE_SESSION -e VIDEO_SMOKE_VIDEO video-worker python -m video.smoke`,
with the three values set in your shell (the video path is a path inside the container).

Steps: `/health` answers; a lesson is created; the test video uploads; transcode finishes; captions, chapters,
slides and `lesson.json`; the lesson is in the status list; the lesson it created is removed with `video remove`
(it stays in the trash for 30 days).

Settings are `VIDEO_SMOKE_*` in `.env.example`, plus `VIDEO_DATABASE_URL` and the media settings for the removal.
They come only from the environment, never the command line. `VIDEO_SMOKE_BASE_URL` must be https, because the session is sent with every request, and may end in the path prefix the proxy serves Video under (`https://tools.example/video`); plain http is accepted only for `localhost`, `127.0.0.1` and `[::1]`. The session value is the gateway session of a mentor
launch; the CSRF token is worked out from it.

The last line of stdout is one JSON object: `{"status": "pass|fail|not run", "steps": [{"name", "status", "detail"}]}`.
It holds no address, token or path. Exit codes: **0** pass, **1** fail (a required step failed, the time limit ran
out or the cleanup failed; the steps after it are `not run`), **2** not run (a setting or the session is missing or
refused; every step is `not run`). A step that needs the speech service (captions, chapters, slides, `lesson.json`)
is `not run`, and does not fail the test, until `VIDEO_SMOKE_CAPTIONS=true`.
The cleanup removes the lesson with `video remove`, which refuses a lesson whose last job is still waiting or retrying. Without a speech
service the `transcribe` job retries for minutes, so the cleanup tries again every `VIDEO_SMOKE_POLL_SECONDS` until the lesson can be
removed, and fails only after `VIDEO_SMOKE_TIMEOUT_SECONDS` (found on the lab on 18 December 2026, when three tries were not enough).

`--check` and `--dry-run` run no step: they print the same JSON with `not run` and exit 0 when the settings are
complete, 2 when not. **Undo:** the test removes its own lesson; restore it within 30 days with
`python -m video.retention --restore FOLDER`.

## Logs

One JSON object per line on stdout: time, level, event, request id, action, status and duration.
`user` (LTI `sub`) and `course` (LTI context id) are filled on the lesson status routes and empty elsewhere. Only
fields on an allow-list are written, so no header, query string, media path, secret or file content
reaches the log; an exception is logged by its class name only.

## Lecture player (FR-X-02, part; Release 6)

With `FEATURE_PLAYER=true` (default `false`; with it off the route does not exist) `video-web` has one route,
`GET /lessons/{id}/player`, for a mentor or administrator of the lesson's course. The page that uses it is described under "Lecture player page".

- It reads the lesson's served folder (never `.pending/`) and answers with the title, duration, mode, tracks,
  captions, chapters, slides and cues. The mode is `dual` when the lesson has both a `camera` and a `screen`
  file, otherwise `single`. `approved` is `false` for a draft.
- Media addresses are `MEDIA_BASE_URL` plus the relative path (`MEDIA_SIGNING=none`). They do not expire;
  time-limited addresses (FR-X-11) are not built.
- A lesson that is not ready, or has no usable `lesson.json` or main video, answers 409 with a message. A missing or
  invalid optional file is left out.
- **Undo:** set `FEATURE_PLAYER=false` and restart `video-web`. The route stores nothing.

## Which browser plays the lecture in tests (design risk 8)

**NOT VERIFIED.** The lecture files are H.264/AAC in MP4 (B6.2). The harness starts Playwright's own Chromium
(`modules/checker/checker/moodle_browser.py`, installed with `playwright install chromium`). Whether that build can play
H.264 has not been checked: a Chromium build without the proprietary codecs answers "no" to an MP4 like ours, and a
player test in the harness would then fail for a reason that has nothing to do with the player.

Check it where Playwright is installed (the checker's machine or CI). It plays nothing and downloads nothing:

```python
from playwright.sync_api import sync_playwright

TYPE = 'video/mp4; codecs="avc1.42E01E, mp4a.40.2"'
with sync_playwright() as p:
    for label, options in (("bundled chromium", {}), ("installed chrome", {"channel": "chrome"})):
        try:
            page = p.chromium.launch(**options).new_page()
        except Exception as error:  # Chrome may not be installed
            print(label, "could not start:", type(error).__name__)
            continue
        print(label, repr(page.evaluate(f"document.createElement('video').canPlayType('{TYPE}')")))
```

`'probably'` or `'maybe'` means the browser can play our files; `''` means it cannot.

If the bundled Chromium answers `''`, the options are: start the installed Google Chrome instead (`channel="chrome"`; it
needs Chrome on the machine that runs the tests, which is a change to the harness and to its owner's set-up), or keep the
player tests out of the harness and run them by hand in a real browser. The choice belongs to the harness owner (design
section 13, pull request 17). Nothing here changes the harness.
