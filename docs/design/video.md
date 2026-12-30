# Design document: Video pipeline

**Module:** video — Student 4, Video Pipeline
**Owner:** Nagashree V (GitHub: vnaags) · **Peer reviewer:** Harshithamanjunatha
**Release(s):** Release 3 (core), Release 5 (stretch)
**Status:** Approved

`Status` values: `Draft` → `In review` (peer reviewing) → `Approved`. **Only the guide sets
`Approved`**, in a pull request the guide merges. Feature code for this module starts only when the
status is `Approved` (foundation work listed in §13 under "Release 0" is allowed earlier).

> Reading key: design content marked with a PRD section in brackets is taken from `docs/PRD.md`; the
> structure follows `docs/design/TEMPLATE.md`. Where the PRD is silent, this revision wrote a
> **Proposed** design. The guide's assistant answered the numbered questions **Q1–Q16** on 2026-11-19
> (PR #140, §12); items he confirmed are marked **Confirmed (Qn)**. The answers address those
> questions, **not the approval**. The owner marked this document `In review` on 2026-11-25; the
> guide approved it, with his answer to Q17, in [this comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189)
> (posted 2026-11-26). Only the guide sets `Approved`, by merging the pull request that records it.
> Items marked **Proposed** keep that label. Nothing here changes a contract or the PRD.

## 1. Purpose and scope

The video pipeline accepts large lecture videos and live-class recordings and processes them into the standard lesson folder (B6), with captions, transcript, chapters, summary, slide index and manifest, ready for Moodle to play by relative path. It is built so the future dual-stream player (F-1) needs no rework [§C4.1]. A mentor uploads a 700 MB lecture from the browser and the upload resumes if the connection drops; a live-class recording appears in the right course folder with captions and chapters without the mentor doing anything; the mentor sees the processing status of every lesson and can fix a wrong chapter title; an administrator can re-run processing for a lesson after a pipeline upgrade [§C4.2].

**PRD chapter and goals:** PRD §C4 — Video pipeline; problem P4 (videos are hard to handle and to use: large files are hard to upload; lectures and live-class recordings have no captions, chapters or index) [§A2]. Goals [§A3], all delivered in Release 3: G-6 — caption word error rate on Indian-English lectures (B8.5), measured and reported, target fixed from the first baseline run (App-C 7); G-7 — time from a 90-min recording becoming available to captions, chapters and index ready ≤ 30 min; G-8 — a 700 MB file through a proxy that limits requests to 100 MB, with one interruption, succeeds and resumes.

**Out of scope** (PRD §C4.11, complete list): the dual-stream player (F-1) and importing BigBlueButton's separate streams (F-2), both of which belong to the extension track (§C6); live streaming; video editing.

## 2. Requirements covered

Requirement wording is copied from PRD §C4.3. The "approach" and "components" columns repeat only what other PRD sections state about the requirement.

| Requirement | Release | Approach in one line | Main components |
|---|---|---|---|
| FR-V-01: Resumable chunked upload (tus protocol), chunk size configurable (default 90 MB, below a 100 MB proxy limit), max file 4 GB; accepts mp4, mov, mkv, webm. | R3 | Upload page with drag-and-drop, per-file progress, resume after reload [§C4.4]; size limit, type check by content, stored outside any web root until processed [SEC-05]. | Upload page [§C4.4]; `video.upload` [§C4.5] |
| FR-V-02: Upload form chooses course (from LTI context), module and lesson (number + title → slug); accepts optional `camera` and `screen` tracks (stored and listed, not processed beyond validation in v1). | R3 | Lesson folder follows the B6.1 path template; slugs lowercase ASCII, hyphens, immutable [§B6.1]; `camera`/`screen` are reserved track roles [§B6.3], listed in the manifest in addition to the required `main` track (`720p.mp4`) [§B6.2, §B6.3], never instead of it in v1 (see §4). | Upload page [§C4.4] |
| FR-V-03: Transcode to `720p.mp4` (H.264/AAC) when needed; optional `360p.mp4`; extract `poster.jpg`. | R3 | ffmpeg for transcode and poster [§C4.5] in worker containers [OPS-10]; `360p.mp4` behind a feature flag [§B6.2], listed with role `main-low` [§B6.3]; `poster.jpg` is required [§B6.2] but has no manifest field in B6.3 (see §4). | Workers; ffmpeg |
| FR-V-04: Transcribe via B5.4; write `transcript.en.json` and `captions.en.vtt`. | R3 | `speech.transcribe(audio_path, language="en")` [§B5.4]; transcript in the B5.4 segment shape [§B6.2]; transcription runs in workers [OPS-10]. B5 is merged (PR #25, not frozen), together with `libs/model_interface` and its speech part (see §4); the speech engine behind the lab endpoint is not chosen (Q9, parked). | Workers; speech interface |
| FR-V-05: Chapters via B5.1 from the transcript; write `chapters.json`; mentor can edit titles. | R3 | `model.run(task, inputs, output_schema)` [§B5.1]; `chapters.json` is `[{start, end, title}]` [§B6.2]; chapters editable on the lesson detail page [§C4.4]. AI output is a draft until a mentor approves it [C-09, §9]. | Model interface; lesson detail page |
| FR-V-06: Summary via B5.1; write `summary.en.md` (feature flag). | R3 | `model.run` [§B5.1]; optional file behind a feature flag [§B6.2]. | Model interface |
| FR-V-07: Slide index: detect slide changes, write `slides.json` and thumbnails (feature flag, on by default). | R3 | ffmpeg for scene detection [§C4.5] in workers [OPS-10]; `slides.json` is `[{t, thumb, text?}]`, thumbnails 320 px wide [§B6.2]. | Workers; ffmpeg |
| FR-V-08: Write `lesson.json` (B6.3) last, only when all required files exist. | R3 | Outputs written to a temporary folder and moved into place atomically [§C4.5]; partial outputs never exposed [§C4.8]. | Worker step `manifest` (last step of a job; see §5 and §13) |
| FR-V-09: BigBlueButton intake: poll recordings via the BigBlueButton API (shared secret), fetch the **video** format output, map it to course and cohort using the recording metadata set by Moodle's BigBlueButton activity, and process it into the live-class path. | R3 | Live-class path `courses/{course_slug}/live-{cohort}/{nn}-{topic_slug}/` [§B6.1]; lab BigBlueButton has the video recording format enabled [§A11]; metadata fields verified in Release 0 [App-C 4]. The single **video** format output becomes the lesson's `main` track; the folder holds the same required B6.2 files as an uploaded lesson [§B6.2]. Separate camera and slide streams are F-2, out of scope [§C4.11]. `source.kind` for intake is `bbb`, with no `uploaded_by` (§4, Q5). | `bbb-poll` worker (Proposed, §3); BigBlueButton adapter |
| FR-V-10: Status page per course: queued / processing (step) / ready / failed, with retry. | R3 | Failed step shown with reason and retry [§C4.8]; long operations show progress and can be left and resumed [UI-04]. | Status list [§C4.4]; `video.job`, `video.step` [§C4.5] |
| FR-V-11: Re-process a lesson (new `pipeline_version`) without changing its path or deleting the previous outputs until the new ones are complete. | R3 | `pipeline_version` is recorded in the manifest's `processing` object [§B6.3]. Proposed: a re-process is a new job that writes into a new temporary folder and swaps it in only when every step has succeeded and, for a lesson that already has approved outputs, a mentor has approved the new ones [C-09, §9]; until then the lesson stays `ready` and the previous (approved) outputs keep being served (§5). | Worker steps; administrator-only route (§6) |
| FR-V-12: Storage adapter: local folder or S3-compatible bucket, chosen by configuration (EXT-04). | R3 | Swapping a backend is configuration, not code [EXT-04]. | Storage adapter |
| FR-V-13: Embed snippet: give the mentor the relative path and an HTML snippet (video + captions track) to paste into a Moodle Page. | R3 | Copy-snippet button on the lesson detail page [§C4.4]; media stored by relative path [C-08]; the snippet is given only for a lesson a mentor has approved [C-09, §9]. | Lesson detail page [§C4.4] |
| FR-V-14: *(Stretch)* Checkpoint questions per chapter via B5 → B7 items (separate activity) and `cues.json` entries. | R5 | AI-drafted only, mentor-approved, ungraded; may start at any time [§C5]. Not designed here; to be added to this document before its code starts. | Model interface; B7; `cues.json` |
| FR-V-15: Retention: raw uploads and BigBlueButton intake files are deleted a configurable number of days after the lesson is ready (default 30); published lesson folders are never deleted automatically; a CLI lists and, with confirmation, removes lessons older than a configurable age (default off). | R3 | CLI with `--dry-run`, `--check` and a documented undo [C-05, OPS-05]. | CLI |

Deferrals: none from Release 3, the release this document designs. FR-V-14 is deferred to Release 5 by the PRD [§C4.10] and is not designed here.

Release 3 also includes a harness smoke test for this module [§D1]. The integration harness is Module 2's [§C2].

## 3. Architecture

The diagram shows the components and flows named in PRD §A8, §A10, §C4.5, OPS-10 and FR-V-12. **Confirmed** (Q1, Q2, Q3): PostgreSQL (the fixed database) holds the persistent job queue, so no queue product is added; a separate `bbb-poll` worker container polls BigBlueButton and only enqueues jobs; workers read and write media only through the storage adapter. **Confirmed** (Q11): the tus protocol is served by a separate `tusd` server, not written in FastAPI.

```mermaid
flowchart LR
    MENTOR(["Mentor / Admin"]) -->|launch from course| MOODLE["Moodle 5.3<br/>(unmodified)"]
    MOODLE -->|LTI 1.3 launch| LTI["libs/lti"]
    subgraph M4["M4 Video pipeline"]
        SVC["Video service<br/>(FastAPI; serves React static build)"]
        Q[("Job queue<br/>(persistent state)")]
        WORKER["Worker containers<br/>(ffmpeg)"]
        Q -->|feeds| WORKER
    POLL["bbb-poll worker<br/>(enqueues jobs only)"] --> Q
    end
    LTI --> SVC
    BBB["BigBlueButton 3.0<br/>(unmodified)"] -->|"recordings (API)"| M4
    M4 --> MI["libs/model_interface<br/>(B5: LLM + speech)"]
    MI --> AI["AI providers<br/>local (lab) or hosted API"]
    M4 -->|storage adapter| MEDIA[("Media store<br/>local folder or S3-compatible<br/>(path template B6)")]
    M4 --> STORE[("PostgreSQL 16<br/>tool database")]
    MOODLE -->|plays media by relative path| MEDIA
```

| Part | Kind | Notes |
|---|---|---|
| Video service | Web service (FastAPI) [§A10] | Exposes `GET /health` [OPS-03]. Transcoding, transcription and scene detection never run inside web request handlers [OPS-10]. |
| Front end | React + TypeScript, built to static files served by the tool [§A10] | Upload page (drag-and-drop, per-file progress, resume after reload); status list; lesson detail (chapters editable, slide thumbnails, captions preview, copy-snippet button). Meets A14 [§C4.4]. |
| Job queue | Persistent state; survives restart [§C4.5] | Feeds the workers [OPS-10]. **Confirmed (Q1):** the `video.job` and `video.step` tables in PostgreSQL; a worker claims a job with `SELECT … FOR UPDATE SKIP LOCKED`, so no queue product is needed (CLAUDE.md §5 allows no other database). |
| Workers | Worker containers [OPS-10] | ffmpeg for transcode, poster and scene detection [§C4.5]. Steps are idempotent (re-running a step overwrites only its own outputs); outputs are written to a temporary folder and moved into place atomically [§C4.5]. Can run on a different host by configuration alone [OPS-10]. |
| BigBlueButton poller | Worker container (**Confirmed**, Q2) | `video bbb-poll` runs on a timer and calls the BigBlueButton API. **Decided by owner and peer** ([peer reviewer's answer](https://github.com/narenccode/learnops/pull/384#issuecomment-7726201917); the guide left it to us, [#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7718426687)): it downloads a new recording itself and then queues the normal `process` job, instead of one `bbb_intake` job per recording. Restart is safe (the lesson row, `uploading`, is the persistent state and the next poll downloads again) and retention reaches the file (a `complete` upload row). Each failed download is counted in a `bbb_intake` job row that no worker claims; after 3 tries the recording is given up on and `--check` lists it, and lessons left `uploading` for over a day. |
| Upload server | `tusd`, a separate server (**Confirmed**, Q11) | Serves the tus protocol for FR-V-01 (resumable, chunked). The video service owns the `video.upload` rows and the type and size checks (**Proposed:** through `tusd` hooks); the licence is checked in §8 before it is added. It is a Go program run as its own container, not a Python dependency. |
| Storage adapter | Adapter [EXT-04] | Local folder or S3-compatible bucket, chosen by configuration [FR-V-12]. |
| Retention CLI | CLI | Lists and, with confirmation, removes lessons older than a configurable age [FR-V-15]. |
| Shared libraries used | `libs/lti`, `libs/model_interface`, `libs/contracts`, `libs/media_paths` [EXT-09] | Modules import them and never copy code [EXT-09]. |

**Where the video pipeline touches other systems (PRD C-02):**
- **Moodle:** LTI 1.3 launches [§B3]; Moodle plays media by relative path [§A8]; the mentor pastes an HTML snippet into a Moodle Page [FR-V-13]. Moodle is never modified [C-01].
- **BigBlueButton:** its API, with a shared secret; the **video** format output [FR-V-09]. BigBlueButton is never modified [C-01].
- **Model interface:** all AI calls through the model interface, all speech-to-text through the speech interface [C-10].
- **Media store:** through the storage adapter [FR-V-12]; relative paths only [C-08].

**Worker on a separate host [OPS-10]:** workers can be deployed on a different host from the web services by configuration alone. **Confirmed** (Q3): workers never read the service's local disk. Raw uploads, intermediate files and outputs move only through the storage adapter, so a worker on another host needs the same S3-compatible bucket, or a shared mount when the local-folder backend is used (the guide: a remote worker needs S3 or a shared mount for local storage). The speech interface needs `audio_path` readable by the calling worker (`docs/design/grading.md` §4.2), so the worker extracts the audio into its own scratch folder first and deletes it when the transcription step ends.

## 4. Contracts

| Contract | Provided / used | Fields or functions I rely on | Change needed? |
|---|---|---|---|
| B6 Media paths and lesson manifest | Provided (owner: Student 4) [§B.0] | Path templates `courses/{course_slug}/{module_nn}-{module_slug}/{lesson_nn}-{lesson_slug}/` and `courses/{course_slug}/live-{cohort}/{nn}-{topic_slug}/`; slugs lowercase ASCII, hyphens, immutable; numbers zero-padded to two digits [§B6.1]. Lesson-folder files [§B6.2]. Manifest fields `schema`, `course_slug`, `lesson_id`, `title`, `duration_s`, `tracks` (`role`, `file`, `height`), `captions` (`lang`, `file`), `transcript`, `chapters`, `slides`, `cues`, `summary`, `source` (`kind`, `uploaded_by`, `original_name`), `processing` (`pipeline_version`, `completed_at`); all paths relative to the lesson folder; track roles `main` and `main-low` (from the B6.3 example), reserved roles `camera`, `screen`; a v1 reader ignores roles it doesn't play [§B6.3]. `media_signing.sign(relative_path, ttl_seconds=3600)`; implementations `none`, `hmac`, `s3`; the baseline pipeline never calls it [§B6.4]. Used by M1 (lesson slugs) [§C1.6], M2 (CK-12) [§C2.6] and F-1 [§B.0] | none (after Release 0: additive only, via `/contract-change`). B6.1, B6.4 (`libs/media_paths`) and B6.2/B6.3 (`contracts/`) are merged and on `main`; see below |
| B3 LTI 1.3 launch | Used | Claims `sub`, `name`, `email` (if shared), `roles`, `context` (course id, title), `resource_link`, `deployment_id`; role mapping (Instructor → Mentor, Administrator → Administrator, Learner refused by baseline tools); session bound to (`iss`, `sub`, context id), expires after 2 h idle [§B3 section 6]; `shared.course_link`, whose columns are in decision 0015 (merged, PR #209), where Video's keys are `iss` and `lti_context_id`; this design is Student 4's confirmation of those two keys under decision 0015, and confirms nothing else (§5). An unfinished upload is keyed to the same stable identity, never to a browser session id (B3 ADR section 14.3; see `video.upload` in §5) | none. |
| B5 Model and speech interface | Used | `model.run(task, inputs, output_schema)` → `result.data`, `result.meta` [§B5.1]; on invalid output one retry, then a clear error [§B5.2]; prompts are versioned files in `/libs/model_interface/prompts/`; every call logs `meta` to `shared.model_calls` [§B5.3]; `speech.transcribe(audio_path, language="en")` → `segments` (`start`, `end`, `text`, `words`), `meta` [§B5.4]. The B5 schema `contracts/model-interface.v1.schema.json` and decision `docs/decisions/0001-b5-model-interface-v1.md` are on `main` (PR #25); that decision still needs the guide's review. The speech engine behind the lab endpoint stays **PENDING** until the non-secret lab facts are recorded (`docs/decisions/0002-speech-options.md`, PR #98 merged; parked by the guide on 2026-11-23 because the lab speech endpoint does not exist yet; Q9: no IP addresses, VM addresses or credentials are recorded) | none. |
| B7 H5P practice output | Used, R5 only [§C4.6] | Standard `.h5p` file plus `course.yaml` entry (`type: h5p`, `idnumber`, `graded: false`); never graded; video checkpoints as a separate activity (default) and as `cues.json` entries [§B7] | none |
| B8.5 Lecture videos | Provided (owner: Student 4) [§B8] | ≥ 5 Indian-English technical lectures (≥ 30 min total, enough for the first word-error-rate baseline run, App-C 7) with reference transcripts; recorded with written consent or openly licensed (licence verified and recorded). Status on `main` (refreshed 2026-11-23): **COMPLETE** under decision 0004 since PR #169: five lectures, 2380 s, transcripts marked `checked`, four written consent lines. The durations, hashes, file names, official-set provenance and speaker briefings are the owner's statements, not independently verified; no word error rate has been measured. The guide's temporary exceptions (four lectures, no 1800 s total) are not used | none. |

Lesson-folder files [§B6.2]: `720p.mp4` (main track, H.264/AAC, 1280×720; required); `360p.mp4` (optional, feature flag); `poster.jpg` (required); `captions.en.vtt` (required); `transcript.en.json` (required); `chapters.json` (required); `summary.en.md` (optional, feature flag); `slides.json` + `slides/NNN.jpg` (optional, feature flag, on by default); `cues.json` (optional); `camera.mp4`, `screen.mp4` (optional; accepted and listed, not played in v1); `lesson.json` (required).

**Questions the B6 contract left open, as they stand now.** B6.2 and B6.3 are merged (PRs #32 and #93), and the PRD text now settles four of them:
- **Poster:** `poster.jpg` has no manifest field and is found by its fixed name [§B6.3]. *Settled.*
- **Required manifest fields:** `schema`, `course_slug`, `lesson_id`, `title`, `duration_s`, `tracks`, `captions`, `transcript`, `chapters` [§B6.3]. *Settled.*
- **Main track:** every manifest has exactly one `main` track, so a lesson with only `camera` and `screen` tracks is not a valid v1 manifest [§B6.3]. *Settled.*
- **Scope of the B6 schemas:** one schema each for `lesson.json`, `chapters.json`, `slides.json` and `cues.json`; `transcript.en.json` follows B5.4 [§B6.2]. *Settled.*
- **`source` for BigBlueButton intake:** `source.kind` is `bbb`; `uploaded_by` is **omitted** (B6.3 requires only `kind`); `video.lesson.created_by_sub` is null for intake. *Confirmed (Q5).*

The `chapters.json` / `slides.json` / `cues.json` rules in PRD §B6.2 (times in seconds, no overlap, `thumb` under `slides/`) are validated by `libs/contracts`; the pipeline calls the validators before it writes `lesson.json`.

No contract change is proposed. Every module validates contract data it reads and writes against the schema; invalid data is rejected with a clear error [§B.0].

## 5. Data model

Tables in schema `video` are the four the PRD names [§C4.5]. The columns and states below are **Confirmed as proposed (Q4)**; the design approval is separate. Primary keys are `uuid`; all times are UTC.

**`video.lesson`**: one row per lesson folder.

| Column | Type | Notes |
|---|---|---|
| `id` | uuid, PK | |
| `course_slug`, `lesson_id` | text | `lesson_id` is the path below the course folder, as in B6.3 (relative only [C-08]); unique together |
| `lti_context_id`, `iss` | text | keys into `shared.course_link` [§B3]; no Moodle course id stored here |
| `title` | text | |
| `kind` | text | `upload` or `bbb` (same value as `source.kind`; Q5) |
| `source_ref` | text, null | BigBlueButton recording id; unique when set, so the poller never creates a lesson twice |
| `state` | text | `uploading`, `queued`, `processing`, `ready`, `failed` |
| `duration_s` | double precision, null | unrounded, as in the manifest |
| `pipeline_version` | text, null | of the outputs now served |
| `created_by_sub` | text, null | LTI `sub`; null for intake |
| `created_at`, `ready_at`, `raw_deleted_at` | timestamptz | `raw_deleted_at` is set by retention [FR-V-15] |
| `removed_at` | timestamptz, null | set by `video remove` or by retention when the lesson goes to `.trash/`; cleared by a restore; the status list hides a lesson that has it (**Proposed**) |
| `review_state` | text | `draft` while the lesson has no approved outputs yet (its first run), `approved` once a mentor has approved the outputs now served [C-09, §9] (**Proposed**, Q17) |
| `pending_pipeline_version` | text, null | the `pipeline_version` of re-processed outputs that finished and wait aside for approval; null when none. The served outputs and `pipeline_version` do not change until approval [C-09, FR-V-11] (**Proposed**, Q17) |
| `approved_by_sub`, `approved_at` | text null, timestamptz null | the LTI `sub` of whoever approved the outputs now served, and the time; replaced by the next approval (**Proposed**, Q17) |

**`video.upload`**: one row per file of a lesson.

| Column | Type | Notes |
|---|---|---|
| `id`, `lesson_id` | uuid | FK to `video.lesson` |
| `tus_id` | text | the tus upload identifier; unique |
| `role` | text | `main`, `camera` or `screen` |
| `size_bytes`, `offset_bytes` | bigint | the offset is the resume point |
| `storage_key` | text | relative to the storage root, never a full URL [C-08] |
| `state` | text | `in_progress`, `complete`, `aborted` |
| `iss`, `lti_context_id` | text | the platform and the LTI context id of the launch that created the upload, copied from the lesson at creation; with `uploaded_by_sub` they are the stable identity of B3 section 6 and ADR 0001 section 14.3 (**Proposed**) |
| `uploaded_by_sub` | text | the LTI `sub` of the user who started the upload; null for BigBlueButton intake files (**Proposed**) |
| `created_at`, `completed_at` | timestamptz | |
| `last_activity_at` | timestamptz | set at creation and updated by the authorisation check on every allowed `PATCH` (a `tusd` hook may replace this once verified); the 30-day clock for abandoned uploads runs from it (**Proposed**) |

**Resuming an upload (Proposed).** The key that matches a resumed upload to its user is `(iss, uploaded_by_sub, lti_context_id)` plus `state = in_progress`, with an index on those columns; the tus identifier `tus_id` finds the file, not the user. The `tusd` pre-create hook writes the row with the identity of the authenticated session. When the 2-hour session has expired, the user relaunches from Moodle (a new session, the same identity); the upload page lists that user's `in_progress` uploads for that course context, and the tus client resumes from `offset_bytes`. A browser session id is never part of the key. **Where this is checked (Proposed).** Resuming is `HEAD` and `PATCH` (and `DELETE`) on an existing upload, so the `tusd` pre-create hook alone is not enough [SEC-02]. The reverse proxy sends every request under `/uploads/` to an authorisation check in the video service (an authentication subrequest) before it reaches `tusd`. The check reads the LTI session. For the creating `POST` there is no row yet, so the check takes the lesson id from the tus `Upload-Metadata` header, looks the lesson up, and trusts nothing else in the header. It allows the request only when the session is a mentor's and its course context (`iss`, `lti_context_id`) matches that lesson, or when the session is an administrator's on the same platform (`iss`), since an administrator sees every course [§A5]; the pre-create hook then writes the row. For `HEAD`, `PATCH` and `DELETE` it loads the upload by `tus_id` and allows the request only when (`iss`, `uploaded_by_sub`, `lti_context_id`) of the session match the row, or when the session is an administrator's on the same platform (`iss`) as the upload [§A5]; otherwise it answers 404, so that another user learns nothing about the upload. The CSRF header token and `Origin` check (ADR 0001 OI-20) apply to `POST`, `PATCH` and `DELETE` [SEC-09]. Whether the pinned `tusd` version has hooks for `HEAD` and `PATCH` is to be verified; the proxy check does not depend on it.

**`video.job`**: one row per run of the pipeline for a lesson.

| Column | Type | Notes |
|---|---|---|
| `id`, `lesson_id` | uuid | FK |
| `kind` | text | `process`, `reprocess`, `bbb_intake`, `bbb_poll` |
| `state` | text | `queued`, `running`, `succeeded`, `failed` |
| `pipeline_version` | text | recorded in `processing.pipeline_version` [§B6.3] |
| `attempts`, `max_attempts` | int | |
| `run_after` | timestamptz | back-off for retries and for an unreachable BigBlueButton [§C4.8] |
| `locked_by`, `locked_at` | text, timestamptz | worker claim |
| `error_code`, `error_message` | text, null | plain English, no file contents or secrets [OPS-04, UI-05] |
| `created_by_sub`, `created_at`, `finished_at` | | `bbb_poll` jobs have no lesson; the latest `finished_at` of a successful one is the "last successful poll" the status page shows [§C4.8] |

**`video.step`**: one row per step of a job: `validate`, `transcode`, `poster`, `extract_audio`, `transcribe`, `chapters`, `summary`, `slides`, `manifest`, `publish`. Columns: `id`, `job_id`, `name`, `state` (`pending`, `running`, `succeeded`, `failed`, `skipped`), `attempts`, `error_code`, `error_message`, `started_at`, `finished_at`. A step overwrites only its own outputs, so it can be re-run [§C4.5].

**Lesson state, as the status list shows it [FR-V-10]:** `uploading` → `queued` → `processing` (with the current step) → `ready`, or `failed` with the failed step and a retry. A re-process leaves the lesson `ready` and its old outputs in place; only the job shows `running` until every step succeeds. For a lesson with approved outputs the new folder then waits aside, shown as "a newer AI version is waiting for approval", and replaces the old one atomically only when a mentor approves it [FR-V-11, C-09]; a lesson that has no approved outputs yet (its first run) is written as before.

- Audit entries (who, what, when, course) for every state-changing operation go to `shared.audit_log` [OPS-06]. Chapter-title edits are audited, and the metric "manual chapter edits per lesson" [§C4.9] is counted from those entries.
- The LTI context id is mapped to the Moodle course id and stored in `shared.course_link` [§B3].
- Model and speech call metadata are logged to `shared.model_calls` by the model interface [§B5.3].
- **Migrations:** versioned and reversible [OPS-07]. **Confirmed (Q7):** plain SQL `up` and `down` scripts with a small runner; no ORM and no migration product.
- **Relative vs absolute:** any media URL stored by a tool is a relative path, never a full fixed URL [C-08]; all manifest paths are relative to the lesson folder [§B6.3]; `video.upload.storage_key` is relative to the storage root.
- **Backup and restore:** a documented procedure for the tool database and media store [OPS-08]; written with the Release 3 README. **Decided by owner and peer** ([peer reviewer's agreement](https://github.com/narenccode/learnops/pull/395#issuecomment-7729389528); the guide left it to us, [#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7729057475)): a backup is kept 30 days, then the administrator who runs the tool deletes the database dump and the media copy and records the date. Condition: revisit if Grading's retention is shorter than 30 days.
- **Personal data:** beyond what LTI provides (name, email if shared, role) the tool itself adds no personal data [SEC-06]. **Lecture video and audio, transcripts and their derived outputs can contain personal data** (the voice and face of the speaker, and spoken names). In this project they are test data only: B8.5 recordings are made by the team with each speaker's written consent, and their handling (retention, lab storage, names and transcripts, processing services) is set by `docs/decisions/0011-b8-5-data-handling.md` (PR #104) and `docs/data-map.md`. For a real deployment, the recordings, extracted audio, transcripts, captions, chapters, summaries and slide text must be treated as personal data, with the retention of FR-V-15, and the operator is responsible for consent [C-07]; the manifest records `source.uploaded_by` as the LTI `sub` [§B6.3]; `source.original_name` is not written in v1 (guide decision recorded in the schema).
- Tables `video.watch` and `video.cue_response` belong to the extension track (Release 6) [§C6.5] and are not part of this module's baseline.

## 6. Interfaces

### Web/API

Routes **confirmed as proposed (Q4)**. Every state-changing request needs CSRF protection [SEC-09]. A user sees lessons of the course they launched from; an administrator sees all [§A5]. Learner launches are refused [EXT-07].

| Route | Purpose | Allowed roles |
|---|---|---|
| `GET /health` | Status and version [OPS-03] | None required (no data returned) |
| Login initiation, launch (redirect), JWKS | LTI 1.3 endpoints, one registration per tool [§B3] | Moodle |
| `POST /lessons` | Create a lesson from the upload form: course from the LTI context, module and lesson numbers and titles become slugs; optional `camera` and `screen` [FR-V-02] | Mentor (own course), Administrator |
| tus endpoints under `/uploads/` (`POST`, `HEAD`, `PATCH`, `DELETE`), served by `tusd` behind the same proxy (Q11); **every** request under `/uploads/`, not only the creation, is authorised before it reaches `tusd` (see "Resuming an upload" in §5) | Resumable chunked upload [FR-V-01] | Mentor (own upload), Administrator |
| `GET /lessons` | Status list for the launched course [FR-V-10] | Mentor, Administrator |
| `GET /upload-settings` | The part size (`UPLOAD_CHUNK_MB`) and the largest file, so the page cuts the file the way the service is set up [FR-V-01]. Holds no lesson or person data (**Proposed**: added in Release 3 because the PRD makes the chunk size configurable and the page had it fixed at 90 MB) | Any signed-in session |
| `GET /lessons/{id}` | Lesson detail: steps, captions preview, slide thumbnails | Mentor, Administrator |
| `POST /lessons/{id}/retry` | Retry the failed step [FR-V-10] | Mentor, Administrator |
| `PATCH /lessons/{id}/chapters` | Edit chapter **titles only**; the result is validated against the chapters schema [FR-V-05] | Mentor, Administrator |
| `GET /lessons/{id}/snippet` | The relative path and the HTML snippet (video + captions track) [FR-V-13]; refused with a clear message until the lesson is approved [C-09] (**Proposed**, Q17) | Mentor, Administrator |
| `POST /lessons/{id}/approve` | A mentor approves the AI-generated captions, chapters and summary: a first run, or a re-processed version that is waiting aside (which is then swapped in atomically). Records who and when, writes an audit entry [C-09, OPS-06, FR-V-11] (**Proposed**, Q17) | Mentor (own course), Administrator |
| `POST /lessons/{id}/discard-pending` | A mentor discards a re-processed version that is waiting for approval: deletes it from `.pending/` and clears `pending_pipeline_version`; the approved outputs stay served; writes an audit entry [C-09, FR-V-11, OPS-06] (**Proposed**, Q17) | Mentor (own course), Administrator |
| `POST /lessons/{id}/reprocess` | Re-run processing with a new `pipeline_version` [FR-V-11, §C4.2] | Administrator |

**Known limitation of the approve step (accepted for Release 3 by the guide,
[15 December](https://github.com/narenccode/learnops/issues/112#issuecomment-7718426687)).** PRD C4.5 ("moved into
place atomically") is read as: each file is moved into place in one step and `lesson.json` is moved last, so the new
version takes effect when `lesson.json` changes. There is no whole-version switch, so for a short moment a reader can
see old and new files together (for example a page that links `720p.mp4` and `captions.en.vtt` directly, FR-V-13).
A failed approve is undone; a process killed in the middle leaves files to be restored by hand from
`.trash/replaced/`.

Payloads are Pydantic models. Rules: a launch with any role not listed is refused with a clear message; authorisation on every request from the LTI session: role + course context [SEC-02].

### UI baseline (PRD A14)

PRD §C4.4 says the UI "meets A14". **Proposed**; nothing is built or measured.

| ID | How the upload page, status list and lesson detail meet it |
|---|---|
| UI-01 | Plain layout in a Bootstrap-compatible component style, so the adopting site can restyle it |
| UI-02 | Works at 375×812, at 1366×768 (100 %, 125 % and 150 % zoom) and at 683×768; no horizontal scrolling. Upload progress and the status list reflow to one column on the phone profile |
| UI-03 | Keyboard operable end to end (upload, resume, retry, edit a chapter title, approve, copy the snippet); visible focus; labelled form fields; colour contrast at least WCAG 2.1 AA |
| UI-04 | Status page with per-file and per-step progress; an operation can be left and resumed [FR-V-10, FR-V-01] |
| UI-05 | Messages say what happened and what to do next (§10) |
| UI-06 | The status list and lesson detail load in under 2 s on the lab network, excluding processing jobs |
| UI-07 | English only; every user-facing string in one place in the module |

### CLI (PRD C-05, OPS-05)

Every CLI supports `--dry-run` (prints intended changes, changes nothing), `--check` (read-only status, exit code 0 = OK, 1 = problems found) and `--config <file>`; exit code 2 = error [OPS-05]. Every CLI has a documented undo [C-05].

**Confirmed (Q6)** commands (names from `modules/video/CLAUDE.md`, "Typical commands"), plus `video remove <lesson>`, which the undo of `video process` and `video bbb-poll` needs and which is **Proposed** here. Every command has `--dry-run`, `--check` and `--config`, and its own undo:

| Command | Purpose | Undo |
|---|---|---|
| `video process <lesson>` | Run the pipeline for a lesson that has uploaded files | `video remove <lesson>` puts the lesson folder in the trash prefix (below) |
| `video reprocess <lesson>` | New `pipeline_version`; old outputs stay until the new ones are complete and, for an approved lesson, approved [FR-V-11, C-09] | Re-run with the earlier `pipeline_version` while the raw files still exist; otherwise restore the previous folder from the backup [OPS-08] |
| `video bbb-poll` | Poll BigBlueButton once and enqueue new recordings [FR-V-09] | `video remove <lesson>` for a lesson it created |
| `video remove <lesson>` | Remove one lesson. It asks for a confirmation, like `video retention --apply --lessons` [FR-V-15], and warns that snippets already pasted into a Moodle Page stop playing until a restore. The folder, and any waiting `.pending/` version, moves to the `.trash/` prefix and is kept for 30 days; the `video.lesson` row is kept and gets `removed_at`, and the status list hides it [C-05] (**Proposed**; Q6 confirmed the `.trash/` undo) | `video retention --restore <lesson>` moves the folder back within the 30 days and clears `removed_at` |
| `video retention --check` | List raw files past their age and lessons older than the removal age (exit 1 when there are any) [FR-V-15] | Read-only |
| `video retention --apply` | Delete raw files past `RETENTION_RAW_DAYS`; with `--lessons` and a confirmation, remove old lessons [FR-V-15] | Raw files: none by design after the retention period (restore from backup). Lessons: moved to a `.trash/` prefix in the media store and kept for 30 days, together with any waiting `.pending/` version; `video retention --restore <lesson>` moves one back, and a waiting version comes back still waiting for approval, never served until a mentor approves it [C-09] |
| `python -m video.tracks FOLDER [--camera FILE] [--screen FILE]` (the `validate` step of the job) | Check the optional camera and screen uploads and copy them into the lesson folder as `camera.mp4` and `screen.mp4` [FR-V-02, B6.2]; **Proposed**: they must be mp4, because the PRD says "not processed beyond validation" and B6.2 names the files `.mp4` | Delete the two files and build the lesson file again |
| `python -m video.smoke` (the harness smoke test) | Check a running Video service for the Module 2 harness [§D1]: `/health` answers; a lesson is created; the test video from `testdata/` uploads; the transcode and slide steps finish; `lesson.json` exists and is valid; the lesson shows in the status list. Exit code 0 pass, 1 fail, 2 could not run (the result contract is below the table). Settings and the session value (the gateway session cookie and its CSRF token, from the harness's own LTI launch) come only from environment variables, never the command line. **The last line of stdout is one JSON object**: `status` (`pass`, `fail` or `not run`) and a list of `steps`, each with `name`, `status` and a short `detail`; no addresses, tokens or paths. It has an overall time limit. Captions and chapters are reported `not run` until the speech service and model exist, and that does not fail the result. **Decided by owner and peer** (below). Not built yet | It removes the lesson it created with `video remove <lesson>` (the folder goes to the `.trash/` prefix for 30 days, as for any removal), and says so in its output. `--dry-run` creates nothing |

**`video.smoke` result contract** (decided by owner and peer, with the harness's reader in mind: it must tell a failed test from one that could not run). For a real run, the exit code and the overall JSON `status` always go together:

| Exit code | Overall `status` | When |
|---|---|---|
| 0 | `pass` | Every required step passed. Captions and chapters may be `not run`; that does not change the result. |
| 1 | `fail` | A required step ran and failed, a required step did not finish within the overall time limit, or the cleanup (removing the lesson it created) failed. Every step after the first failure is listed as `not run`. |
| 2 | `not run` | The test could not start, so nothing about the service was checked: a required setting, the session value or the test video is missing or unreadable, or the service refuses the session (the harness's session has expired). Every step is listed as `not run`. |

- **A step's own `not run` is not the overall `not run`.** A step is `not run` when it is not part of the pass (captions and chapters until the speech service and model exist) or when an earlier step failed. In a real run the overall status is `not run` only with exit code 2, and then every step is `not run`.
- **Which steps are required:** the six in the table above (health, lesson created, test video uploaded, transcode and slide steps, `lesson.json` valid, lesson in the status list). Captions and chapters are listed in the steps but are never required in Release 3.
- **A service that does not answer `/health`** is a `fail` (the thing under test is down), not a `not run`.
- `--check` and `--dry-run` run no step, so they are not a real run: they print the same JSON line with the overall status `not run` and every step `not run`. Exit 0 means the settings are complete, and exit 2 means they are not (`--check` is read only; `--dry-run` also prints the steps it would take and creates nothing).

### Configuration (all through environment variables; `.env.example` lists every variable with a safe default or a placeholder [OPS-02])

Names already in `.env.example` are used as they are. **Confirmed (Q8):** the only new flag is `FEATURE_BBB_INTAKE`; the 360p flag keeps its existing name `FEATURE_LOWRES_360P`. The other new names are **Proposed** and are added to `.env.example` in the pull request that needs each one.

| Setting | Variable | Default | In `.env.example` |
|---|---|---|---|
| Upload chunk size | `UPLOAD_CHUNK_MB` | 90 | Yes [FR-V-01] |
| Maximum file size | `VIDEO_MAX_UPLOAD_BYTES` | 4294967296 (4 GB) | New [FR-V-01] |
| Storage backend | `MEDIA_STORAGE` (`local` or `s3`) | `local` | Yes [FR-V-12] |
| Local storage folder | `MEDIA_ROOT` | `/srv/learnops-media` | Yes |
| S3-compatible endpoint, bucket, access key, secret key | `MEDIA_S3_ENDPOINT`, `MEDIA_S3_BUCKET`, `MEDIA_S3_ACCESS_KEY`, `MEDIA_S3_SECRET_KEY` | placeholders; keys are secrets, environment only [C-06] | New |
| Media base URL, signing | `MEDIA_BASE_URL`, `MEDIA_SIGNING` | as in `.env.example` | Yes |
| Path template | `MEDIA_PATH_TEMPLATE` | B6.1 templates | Yes [§B6.1] |
| Days before raw files are deleted | `RETENTION_RAW_DAYS` | 30 | Yes [FR-V-15] |
| Lesson age for the removal CLI | `VIDEO_LESSON_MAX_AGE_DAYS` | empty (off) | New [FR-V-15] |
| Feature flag: slide index | `FEATURE_SLIDE_INDEX` | true | Yes [FR-V-07] |
| Feature flag: summary | `FEATURE_SUMMARIES` | **false** (Q8); `.env.example` says true today, so the PR that implements FR-V-06 changes it | Yes [FR-V-06] |
| Feature flag: 360p copy | `FEATURE_LOWRES_360P` | false | Yes [§B6.2, EXT-05] |
| Feature flag: BigBlueButton intake | `FEATURE_BBB_INTAKE` | false | New, the only new flag (Q8) |
| BigBlueButton address and shared secret | `BBB_URL`, `BBB_SECRET` | placeholders; the secret is environment only [C-06] | Yes [FR-V-09] |
| BigBlueButton poll interval | `VIDEO_BBB_POLL_SECONDS` | 300 | New |
| Model and speech provider | `MODEL_PROVIDER`, `MODEL_NAME`, `SPEECH_PROVIDER`, … | owned by `libs/model_interface` | Yes [§B5.2] |

No variable has been added to `.env.example` by this document.

## 7. Key decisions and alternatives

The first eight rows are decisions the PRD itself makes, so no alternatives are weighed. The nine rows after the PRD's own are this document's choices, with the alternatives considered; the guide confirmed each on 2026-11-19 (Q1–Q4, Q6, Q7, Q10–Q12). The ones marked ADR are recorded in `docs/decisions/` [WW-04].

| Decision | Alternatives considered | Why this one | Record |
|---|---|---|---|
| Resumable upload with the tus protocol, default chunk 90 MB | None (fixed by PRD) | Below a 100 MB proxy limit; uploads must resume [FR-V-01, G-8] | Follows the PRD |
| ffmpeg for transcode, poster and scene detection | None (fixed by PRD) | Fixed stack [§A10, §C4.5] | Follows the PRD |
| Whisper-family speech-to-text in the lab, through the speech interface | None (fixed by PRD) | Fixed stack [§A10]; C-10 | Follows the PRD |
| Heavy work in worker containers fed by a job queue with persistent state | None (fixed by PRD) | [OPS-10, §C4.5] | Follows the PRD |
| Storage adapter: local folder or S3-compatible | None (fixed by PRD) | Swapping is configuration, not code [EXT-04] | Follows the PRD |
| Manifest lists every track and derived file | None (fixed by PRD) | Later camera and screen tracks need no change to existing lessons [EXT-03] | Follows the PRD |
| Slide index produced now for the future player | None (fixed by PRD) | F-1 will display it [EXT-08] | Follows the PRD |
| BigBlueButton **video** recording format | None (fixed by PRD) | [FR-V-09, §A11] | Follows the PRD |
| Job queue stored in PostgreSQL (`SKIP LOCKED` claims) | A separate queue product (for example Redis-based) | CLAUDE.md §5 allows no other database; PostgreSQL 16 is fixed; one tool to back up [OPS-08]. **Confirmed** | Q1; ADR to be written |
| BigBlueButton polling in its own `bbb-poll` worker | Inside the web service; a cron job in the service container | Keeps the web service free of timers and long calls [OPS-10]; the poller only enqueues. **Confirmed** | Q2; ADR to be written |
| Workers read and write media only through the storage adapter | A shared local disk assumed everywhere | Required for a worker on another host [OPS-10, EXT-04]. **Confirmed** | Q3 |
| Chapter edits change titles only | Editing times as well | Start and end come from the transcript; the schema rules (no overlap) stay safe. **Confirmed** | Q4 |
| Lesson removal moves the folder to a `.trash/` prefix for 30 days | Immediate hard delete | The PRD requires a documented undo for every CLI [C-05]. **Confirmed** | Q6 |
| tus served by a separate `tusd` server | Writing the tus protocol in FastAPI | The protocol and its edge cases are not re-implemented. **Confirmed** | Q11; licence checked in §8 |
| A recording with no sound is refused, with one message: no audio track at the transcode step; an audio track with no speech at the chapters and summary steps | Empty captions, transcript and chapters files | The manifest needs real chapters; B5.4 allows an empty transcript, but nothing can be made from it. Refusing early says why [UI-05] | **Decided by owner and peer** ([peer reviewer's answer](https://github.com/narenccode/learnops/pull/390#issuecomment-7726202425)); the guide left it to us ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7718426687)) |
| Plain SQL `up`/`down` migrations with a small runner | An ORM or a migration product | No new framework (CLAUDE.md §5). **Confirmed** | Q7 |
| `boto3` as the S3 client | Another S3 client | **Confirmed**; licence checked and version pinned in §8 | Q12 |
| ffmpeg as a separate process, an LGPL build, no GPL-only parts | Linking ffmpeg; a GPL build | C-11. **Confirmed**; the build must be checked first (§8) | Q10 |
| No Video step requires a local GPU | A GPU-bound step | OPS-11. Transcription and chapters go through B5, to a local or a hosted provider chosen by configuration; ffmpeg transcode, poster and scene detection run on CPU (**Proposed**). A hosted production provider stays open and no B8.5 audio goes to a hosted provider | Q14 |
| The harness smoke test is `python -m video.smoke`, with the four conditions the Checker owner set (environment-only settings, one JSON line last, a time limit with cleanup, captions and chapters `not run` do not fail) | Asking the guide; a test that lives only in the harness | The test sits between this module and the harness stage, so the two owners decide it under the guide's 1 December rule ([comment](https://github.com/narenccode/learnops/issues/112#issuecomment-7310429712)); the guide reviews it at the Release 3 gate. **Decided by owner and peer** on 2026-12-16 ([the Checker owner's reply](https://github.com/narenccode/learnops/issues/112#issuecomment-7764326166)); the Checker design records the same | Issue 112 |
| No summary edit page or route in Release 3: a mentor approves or discards the whole draft, summary included | A route to read and edit `summary.en.md` (`GET` and `PATCH /lessons/{id}/summary`, audited, old file kept under `.trash/`) and a page for it | FR-V-06 only asks to write `summary.en.md` behind `FEATURE_SUMMARIES` (off by default, Q8); approve and discard already keep the AI-draft rule (C-09, Q17). A route row changes no PRD text, contract or reserved item, so it is decided by owner and peer. **Decided by owner and peer** on 2026-12-16 ([the Grading owner's reply](https://github.com/narenccode/learnops/issues/112#issuecomment-7761504545)). If summary editing is added later, an edited summary goes back to not yet approved until a mentor approves it again, the same rule as a re-process | Issue 112 |

## 8. Libraries and licences

The PRD fixes the stack but not library versions or licences. Versions below were read from the PyPI and npm package metadata on 2026-11-18; the project's own text is needed for items not marked verified.

| Library | Pinned version | Licence | Why needed | Alternative |
|---|---|---|---|---|
| FastAPI | 0.163.2 (verified; the version used by the Video demo, PR #129; it replaced 0.121.0 so that Starlette could be patched) | MIT (verified) | Web framework [§A10] | none (stack fixed) |
| Starlette (installed by FastAPI) | 1.3.1 (verified; fixes the five open Dependabot alerts and CVE-2025-62727, so FastAPI must allow ≥ 1.3.1) | BSD-3-Clause (verified) | Used by FastAPI, including `FileResponse` | none |
| OpenTelemetry API (installed by FastAPI 0.163.2, new with it) | 1.45.2 (verified) | Apache-2.0 (verified) | Required by FastAPI 0.163.2 for its native telemetry. FastAPI turns tracing, metrics and logs on by default through the *global* providers, which here are the no-op proxy providers, because only the API is installed (no SDK, no exporter) and `FASTAPI_OTEL_AUTO_CONFIGURE` is off by default. So nothing is recorded or exported, and no uploaded file content or request data is touched. Span attributes were not audited. If an SDK or exporter is ever added, FastAPI would start emitting spans, and that needs its own review (CLAUDE.md §6: never log file contents) | none |
| React | 19.3.1 (verified) | MIT (verified) | Front end, static build [§A10] | none (stack fixed) |
| TypeScript | 7.0.2 (verified) | Apache-2.0 (verified) | Front end [§A10] | none (stack fixed) |
| Playwright (Python) | 1.65.2 (verified) | Apache-2.0 (verified) | Browser tests [§A10] | none (stack fixed) |
| PostgreSQL | 16 [§A10]; minor version TO VERIFY: https://www.postgresql.org/support/versioning/ | TO VERIFY: https://www.postgresql.org/about/licence/ | Database [§A10] | none (stack fixed) |
| ffmpeg | TO VERIFY: the lab image's `ffmpeg -version` output, including its configuration line (Q10). Record the version and build configuration in the decision record and the release notes | **LGPL build, no GPL-only parts (Q10).** Called as a separate process, never linked. Many builds enable the GPL encoder libx264 (a common Windows build is one; the Lesson Processor demo, PR #129, uses `libx264` for local demonstration only and is **not** an approved build), so the chosen LGPL build must still be able to write the H.264/AAC output that FR-V-03 and B6.2 require; if the lab build is GPL, use an LGPL build, or the guide decides an exception | Transcode, poster and scene detection [§C4.5] | none (stack fixed) |
| LTI 1.3 library | See `docs/decisions/0001-lti-library.md` (Stage 1 approved by the guide as option A on 2026-11-20: PyJWT, no LTI-specific library, PyLTI1p3Next as the fallback; Stage 2 accepted as implemented, subject to a review; the implementation is not approved and the ADR is not `Approved`) [App-C 6] | Recorded there | LTI 1.3 launches [§B3] | Chosen in Release 0 |
| `tusd` (separate server) | v2.10.1 (latest release at 2026-11-19; pin it in the PR that adds it) | MIT (repository `LICENSE.txt`, read through the GitHub API on 2026-11-19; re-check the licence of the release you pin) | FR-V-01 resumable upload (Q11, **Confirmed**) | none (the guide ruled out writing the tus protocol in FastAPI) |
| Database migrations | Plain SQL scripts and a small runner of our own; no library (Q7, **Confirmed**) | Our code, Apache-2.0 | OPS-07 | none |
| `boto3` | 1.44.6 (PyPI, 2026-11-19; pin it in the PR that adds it) | Apache-2.0 (PyPI metadata, 2026-11-19) | S3-compatible backend [FR-V-12] (Q12, **Confirmed**) | none |
| Docker + Docker Compose | TO VERIFY: https://docs.docker.com/engine/release-notes/ and https://docs.docker.com/compose/releases/release-notes/ | TO VERIFY: https://github.com/moby/moby/blob/master/LICENSE and https://github.com/docker/compose/blob/main/LICENSE | Containers [§A10] | none (stack fixed) |

Licences must be permissive OSI-approved (MIT, BSD, Apache-2.0, ISC, PSF-2.0 and similar); LGPL or MPL-2.0 only unmodified; no GPL or AGPL: PRD C-11. Transitive licences for the FastAPI set are listed in `requirements-video-demo.txt` (PR #129); certifi is MPL-2.0 and must stay unmodified.

**Who records the three `TO VERIFY` rows above (PostgreSQL, ffmpeg, Docker and Compose):** Student 4, from the lab host (`psql --version`, `ffmpeg -version`, `docker --version`, `docker compose version`) and the licence pages named in each row, **before the first Release 3 pull request that depends on them** (work rows 5 and 6 in §13: row 5 the storage adapter, row 6 the data model and job queue), not by the design approval. The result goes into the matching decision record and the release notes. The ffmpeg row also waits for the guide's choice in Q10.

## 9. Security and privacy

| ID | Applies? | How it is met |
|---|---|---|
| SEC-01 LTI launch validation | Yes | Launches validated fully (signature, issuer, audience, nonce, expiry, deployment id) [SEC-01] |
| SEC-02 Authorisation per request | Yes | Role + course context from the LTI session on every request [SEC-02]; mentor: own course's lessons; administrator: all [§A5] |
| SEC-03 Service-account token | No (**Confirmed**, Q13) | The Video module calls no Moodle web service; B4 is listed as used by M2 and M3 [§B.0]. Course mapping for intake uses the metadata BigBlueButton returns, and the course link comes from the LTI launch (`shared.course_link`) |
| SEC-04 Sandbox | No | Applies to untrusted learner code in Module 3 [SEC-04] |
| SEC-05 Uploads | Yes | Size limit (max 4 GB [FR-V-01]); type check by content, not only extension; virus-free assumption documented; stored outside any web root until processed [SEC-05] |
| SEC-06 Personal data | Yes | The tool adds no personal data beyond what LTI provides (name, email if shared, role). **The media itself can contain personal data** (voice, face, spoken names) and so can transcripts, captions and slide text: in this project they are test data only, recorded with written consent and handled as in decision 0011 and the data map; a real deployment treats them as personal data under FR-V-15 [SEC-06, C-07] |
| SEC-07 Data to hosted AI | Yes | Data sent limited to what the task needs; provider and data sent documented in the data map [SEC-07] |
| SEC-08 Dependency scan | Yes | Dependencies scanned in CI; no known critical vulnerabilities at release [SEC-08] |
| SEC-09 CSRF and cookies | Yes | CSRF protection on state-changing requests; secure, same-site cookies for LTI sessions [SEC-09] |

Other handling:
- **Secrets and logs:** no secrets in the repository; configuration through environment variables [C-06]. Logs are structured JSON with request id, user (LTI `sub`), course (LTI context id) and action; no secrets or file contents [OPS-04].
- **Learner role:** refused by baseline tools [EXT-07].
- **Test data only:** test data only (§B8) [C-07]; B8.5 lectures are recorded with written consent or openly licensed; no real learner data in any set [§B8].
- **Untrusted input:** uploads, handled as SEC-05.

**AI output is a draft until a mentor approves it [C-09]** (**Proposed**; accepted by the guide as proposed, [Q17 answer](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189)).

The pipeline produces three kinds of AI output that reach learners: the transcript and captions (speech, B5.4), the chapters (B5.1) and the summary (B5.1, behind a feature flag). Checkpoint questions (FR-V-14, stretch) are already mentor-approved only. Until a mentor approves them, the first three are drafts.

- **Review state.** A lesson is `draft` until a mentor has approved its outputs, and `approved` afterwards. This is separate from its processing state (`ready` still means "processed", as in FR-V-10). Editing a chapter title does not approve it.
- **Approval.** A mentor of the lesson's course (or an administrator, Q17) approves from the lesson detail page. The approval records who and when, and writes an audit entry [OPS-06].
- **No snippet before approval.** The embed snippet and path of FR-V-13 are given only for an approved lesson. Before that, the page says "AI draft, not reviewed: approve it to get the embed snippet", and the status list shows "ready (AI draft)".
- **A re-process never publishes unapproved output.** For a lesson that already has approved outputs, a re-process (FR-V-11) finishes into a waiting place (under a `.pending/` prefix of the course folder, like the `.trash/` prefix used for removal) and the approved outputs keep being served at the lesson path, so a snippet already pasted into a Moodle Page keeps showing approved captions, chapters and summary. The lesson detail page shows "a newer AI version is waiting for approval". Approving swaps the new folder in atomically and records the approver; a later re-process replaces the waiting version. A mentor of the course (or an administrator) can also **discard** a waiting version from the lesson detail page: it is deleted from `.pending/`, `pending_pipeline_version` is cleared, the approved outputs stay served, and an audit entry is written [OPS-06]. If no version is waiting, or a re-process job is still running and has not reached `.pending/`, `discard-pending` answers 409 with a clear message, writes no audit entry and deletes nothing; it never cancels a running job. `approve` and `discard-pending` both check `pending_pipeline_version` in the same transaction, so when two people act on the same waiting version at once exactly one wins and the other gets that 409. Removing a lesson removes its waiting version with it. **Nothing under `.pending/` or `.trash/` is served as media** (**Proposed**): the course folder is the media store that Moodle plays from by relative path, so the web server and proxy configuration must expose lesson folders only, never these two prefixes; otherwise unapproved or removed files would be reachable by anyone who guesses a path.
- **What this does not do.** It does not change B6: the manifest and the lesson folder stay as the contract says, so the review state lives in `video.lesson`, not in `lesson.json`. For a **first** run, the AI files are written to the lesson folder, which has a predictable path, before anyone approves; the snippet is withheld, but someone who already knows or guesses the path could link to the files. **Accepted limitation** ([Q17 answer](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189)): a first run may sit at its path before approval, so while B6.4 signing is `none` an unapproved first-run output is reachable by anyone who guesses its path. Re-processed output is not affected, because it waits under `.pending/`, which is never served.
- **Summary.** `summary.en.md` follows the same rule (Q17).

**For `docs/data-map.md`** (every data item stored or sent, where, for how long, and why [§E6]):

| Data item | Stored where | Sent to | Kept for | Why |
|---|---|---|---|---|
| Raw uploads and BigBlueButton intake files | Outside any web root until processed [SEC-05] | Nowhere (read by workers through the storage adapter) | Configurable days after the lesson is ready (default 30) [FR-V-15] | Processing |
| Lesson folder files (B6.2) | Media store [§A8] | Played by Moodle by relative path [§A8] | Never deleted automatically [FR-V-15] | Lesson playback |
| Audio for transcription | Worker scratch folder only (**Proposed**) | Speech provider, local or hosted [§B5.4]; **B8.5 audio never goes to a hosted provider (Q14).** A hosted production provider stays open; if one is chosen, lesson audio may go to it under SEC-07 and the data map (Q14) | Deleted when the transcription step ends (**Proposed**) | FR-V-04 |
| Transcript | Lesson folder [§B6.2] | Model provider, local or hosted [§B5.2], for chapters [FR-V-05] | As the lesson folder [FR-V-15] | FR-V-04, FR-V-05 |
| Uploader LTI `sub` | Manifest `source.uploaded_by` [§B6.3]; `video.lesson.created_by_sub`; `shared.audit_log` [OPS-06] | Nowhere | As the lesson; in `shared.audit_log` **90 days, including the LTI `sub`** (Q15, **Confirmed**; recorded in the data map) | Audit |
| Upload identity: `video.upload.uploaded_by_sub`, `iss`, `lti_context_id` (**Proposed**) | `video.upload` [§5] | Nowhere | While the upload is `in_progress`, and then as long as the raw file is kept: `uploaded_by_sub` is cleared when retention deletes the raw file, with the default of 30 days after the lesson is ready [FR-V-15]; an abandoned `in_progress` or `aborted` upload row is removed with its partial file 30 days after `last_activity_at` | Lets a relaunched user resume their own unfinished upload [ADR 0001 §14.3] |
| Approver LTI `sub` (**Proposed**, C-09) | `video.lesson.approved_by_sub`; `shared.audit_log` [OPS-06] | Nowhere | As the lesson; in `shared.audit_log` 90 days, including the LTI `sub`, the same rule as the uploader's (Q15) | Records who approved the AI output [C-09] |

## 10. Error handling

Messages say what happened and what to do next, in plain English [UI-05]. All user-facing strings live in one place in the module [UI-07]. Behaviours are from PRD §C4.8 and the sections given.

| Situation | Behaviour | Recovery |
|---|---|---|
| Upload interrupted | Resumable [§C4.8, FR-V-01] | Resume after reload [§C4.4] |
| Wrong file type or size | Clear messages for type/size [§C4.8] | Accepted: mp4, mov, mkv, webm; max file 4 GB [FR-V-01] |
| Processing step fails | Failed step shown with reason and retry [§C4.8, FR-V-10] | Retry from the status page |
| Partial outputs | Never exposed [§C4.8]; `lesson.json` written last [FR-V-08] | The temporary folder is removed by the next run of that step; the status page shows the failed step with a retry |
| BigBlueButton unreachable | Retry with back-off; status shows last successful poll [§C4.8] | Automatic |
| Invalid model output | One retry, then a clear error; never a silent partial result [§B5.2] | The step fails with a message; the mentor retries from the status page. A failed `chapters` step stops the lesson from becoming ready, because `chapters.json` is required [§B6.2] (**Proposed**) |
| Session expired (2 h idle) | Session ends [§B3] | Re-launch from Moodle to continue [§B3] |
| Role not allowed / Learner launch | Refused with a clear message [§A5, EXT-07] | Use Moodle |
| Snippet requested before approval | Refused: "This lesson is an AI draft. Check the captions and chapters, then approve it to get the embed snippet." [C-09] (**Proposed**, Q17) | Review the lesson detail page, then approve |

## 11. Test plan

| Level | What is tested | Test data | Requirement IDs |
|---|---|---|---|
| Unit | Functions and validators (contracts, rules, parsers) [§E1] | Proposed: small fixture files written for the tests and the B6 example files; no real recordings [§B8] | Proposed: FR-V-01 (type and size checks), FR-V-02 (slug rules), FR-V-08 (manifest written last), FR-V-12 (storage adapter), FR-V-15 (retention age) [§C4.3] |
| Contract | Every example and generated file validates against its schema [§E1]; `lesson.json` validates against B6.3 [§C4.7] | At least one valid example file per contract [§B.0] | FR-V-08 |
| Integration (harness) | Module smoke test in the harness [§D1, §E1]; restore + role tests + module smoke tests on a fresh Moodle 5.3 site every release [§E2]; Moodle 5.3 only (decision 0017) | Proposed: B8.5 lecture videos with reference transcripts [§B8.5]; a recording from a lab course on the lab BigBlueButton [§C4.7] | Proposed: FR-V-01, FR-V-03, FR-V-04, FR-V-05, FR-V-07, FR-V-08, FR-V-09 (§C4.7 criteria 1–5) |
| End-to-end | Mentor flows in a real browser [§E1]; pasted snippet plays with captions in a Moodle Page on 5.3 [§C4.7] | Lab Moodle sites [§A11] | FR-V-13 |
| Unit (C-09) | A first-run lesson is `draft`; the snippet route is refused for a draft and returned for an approved lesson; approval writes an audit entry. **After a re-process of an approved lesson, what is served at the lesson path is still the approved version until a mentor approves; approving swaps the new version in atomically and records the approver; a later re-process replaces the waiting version; discarding a waiting version deletes it and leaves the approved outputs served (409 when nothing is waiting; approve and discard on the same version: exactly one wins; a restored lesson's waiting version is still waiting); nothing under `.pending/` or `.trash/` is served as media** | Fixture lessons; no real recordings | FR-V-05, FR-V-06, FR-V-11, FR-V-13 (**Proposed**) |
| Integration (upload authorisation) | Another mentor of the same course cannot `HEAD`, `PATCH` or `DELETE` an upload and gets 404; the user who started it can, after a relaunch with a new session; a mentor can start an upload for a lesson of their own course, and a mentor of another course or platform is refused when they `POST` for that lesson; an administrator of the same platform can continue one; a request without a valid LTI session, or with a missing CSRF token on `POST`, `PATCH` or `DELETE`, is refused | Two fixture mentors in one course context; no real recordings | FR-V-01; SEC-02, SEC-09 (**Proposed**) |
| End-to-end (UI baseline) | The mentor flow in Playwright (the stack's browser tool) at the three PRD screen profiles and the three zoom levels: no horizontal scroll, a keyboard-only path through upload, status, lesson detail and snippet, visible focus. An automated contrast and labels check for WCAG 2.1 AA (tool and licence chosen and checked first, CLAUDE.md §2.10). Page load under 2 s measured on the lab network | The lab Moodle 5.3 site [§A11] (Moodle 5.3 only, decision 0017); test videos only | UI-01 to UI-03, UI-06 [§A14]; FR-V-10, FR-V-13 (**Proposed**) |

**Acceptance criteria (PRD §C4.7) and how each is shown**:

| Criterion | Demonstration |
|---|---|
| 700 MB file uploaded through a 100 MB-limited proxy with one forced interruption: completes and plays. | Final demonstration step 3 includes a browser upload with an interruption [§E5]. Automated (**Proposed**): `test_upload_resumes_after_interruption` runs `tusd` behind a proxy limited to 100 MB, uploads a 700 MB file of generated bytes, drops the connection once, resumes from the stored offset, and checks that the final SHA-256 equals the source (Release 3). It shows "completes"; the "plays" half of that criterion stays with the final demonstration and the Moodle Page end-to-end test |
| For a 90-minute recording: lesson ready (captions, transcript, chapters, slide index, manifest) ≤ 30 min after it becomes available. | Measured for G-7 [§A3]. Automated (**Proposed**): `test_ninety_minute_recording_is_ready_within_30_minutes` runs a generated 90-minute test video (no real recording) through a worker on the lab host and logs the time from "available" to "ready"; it needs the speech endpoint, so it waits for Q9 |
| Caption word error rate measured on B8.5 and reported against the target set from the first baseline run (App-C 7). | Measured on B8.5 against the App-C 7 target |
| `lesson.json` validates against B6.3; all paths relative; existing single-track lessons remain valid when `camera`/`screen` tracks are added later. | Contract tests [§E1] |
| A BigBlueButton recording from a lab course appears in the correct live-class folder without manual steps. | Final demonstration step 3 [§E5]. Automated (**Proposed**): `test_bbb_recording_lands_in_the_live_class_folder` runs the `bbb-poll` worker against a recorded API response (a fake, no shared secret) and checks that one lesson is enqueued and that its path is `courses/{course_slug}/live-{cohort}/{nn}-{topic_slug}/`; the real lab recording stays the demonstration, because App-C 4 is not verified |
| Pasted snippet plays the video with captions in a Moodle Page on 5.3. | Final demonstration step 3 [§E5]; end-to-end test |

Final demonstration [§E5, step 3]: a lecture is uploaded from the browser (with an interruption); a live class runs on BigBlueButton and is recorded; both appear with captions, chapters and slide index; the snippet plays in a Moodle Page.

**Metrics (PRD §C4.9)** — processing time per minute of video; word error rate; upload success rate; manual chapter edits per lesson. Numbers come from logs or recorded sessions, never estimates; each measurement states the data set, method, date and who measured [§E3].

Traceability: every FR is mapped to test(s), demonstration step and Bloom level in `docs/traceability.md`, updated in every pull request that adds or changes an FR [§E4].

## 12. Risks and open questions

Project risks from PRD Appendix D that apply to this module:

| # | Risk | Needs the lab? | Plan or owner |
|---|---|---|---|
| 1 | Lab downtime | Yes (proposed): integration and end-to-end tests and BigBlueButton intake run on the lab [§E1] | VM images backed up; tools rebuildable with `docker compose` [App-D] |
| 2 | Contract drift between modules | No (proposed): contract tests run in CI on every pull request [§E1] | Freeze at Release 0; B.0 change rule; contract tests in CI [App-D] |
| 3 | Scope pressure | No (proposed): a planning risk handled by release order, not by lab work | Releases are independent; stretch work runs in parallel and is judged only by its own exit criteria [App-D] |

PRD Appendix C items that affect this module (results in `docs/decisions/`). **PRD §D1 and App-C now say** items 6 and 9 are verified in Release 0 and each other item in the first release that relies on it, so items 4, 7 and 8 belong to Release 3 for this module. Status on `main` as of 2026-11-20 (the rows are historical unless one says it was refreshed; row 8 was refreshed on 2026-11-23):

| App-C | Item | Needs the lab? | Status | Plan or owner |
|---|---|---|---|---|
| 4 | BigBlueButton recording metadata fields set by Moodle's BigBlueButton activity, and the video-format output location (FR-V-09) | Yes | Record merged (PR #96, decisions 0005 and 0006); **NOT VERIFIED**, no lab observation | Student 4; §13 order 4 |
| 5 | Exact H5P content-type versions on both Moodle versions | Yes | Decision 0008 exists; concerns FR-V-14 (Release 5) only | Student 1 owns B7 |
| 6 | LTI 1.3 library choice and licence (§8) | No | `0001-lti-library.md`: Stage 1 approved by the guide as option A (2026-11-20); Stage 2 accepted as implemented, subject to a review; the ADR is not `Approved` and its conditions (licence record, version pins, vulnerability scan, a named reviewer) are still open (refreshed 2026-11-25) | Guide |
| 7 | Caption word-error-rate target (G-6) from a first baseline run | Yes | PENDING; evaluation preparation is merged (#103). The B8.5 data set is COMPLETE (#169), and the guide decided on issue #186 (2026-11-23) that the word error rate is Release 3, so no measurement is due in Release 0 (refreshed 2026-11-25) | Student 4; §13 order 4 |
| 8 | Licence or consent for every B8.5 video | No | Four written consent lines in decision 0004 (PR #169, merged); the audit #104 is merged; each speaker's briefing and the official-set provenance are the owner's statements | Student 4; §13 orders 3–4 |
| 9 | Which AI features Moodle 5.3 itself provides (for overlap with chapters or summaries) | No | Decision 0012 is on `main` (PR #156). Lab result: checked on the lab Moodle 5.3 site on 2026-11-24 (PR #212): the AI features are installed but cannot run (no provider configured, both placements off); Moodle 4.5 not tested. The guide's approval of the proposed outcome is pending (refreshed 2026-11-25). **In scope (Q16):** Student 4 checks Moodle 5.3's own AI features for overlap with chapters and summaries | Student 4 |

### Guide's answers (2026-11-19, PR #140)

The answers address the questions Q1–Q16 and the sections they name; they are not the design approval.

| # | Answer | Where it is applied |
|---|---|---|
| Q1 | Yes: `video.job` and `video.step` in PostgreSQL, claimed with `SKIP LOCKED`; no queue product. | §3, §7 |
| Q2 | Yes: a separate `bbb-poll` worker that only enqueues. | §3, §7 |
| Q3 | Yes: workers use the storage adapter only; a remote worker needs S3, or a shared mount for local storage. | §3, §7 |
| Q4 | Confirmed as proposed: columns, states and routes; chapter edits change titles only; re-process is administrator-only. | §5, §6 |
| Q5 | `source.kind` is `bbb`; omit `uploaded_by`; `created_by_sub` is null for intake. | §4, §5 |
| Q6 | Yes: `.trash/` with a 30-day restore, and the proposed CLI with `--dry-run`, `--check`, `--config`; every command has its undo. | §6, §7 |
| Q7 | Plain SQL `up`/`down` scripts with a small runner; no ORM or migration product. | §5, §8 |
| Q8 | Keep `FEATURE_LOWRES_360P=false` (existing name); `FEATURE_SLIDE_INDEX=true`; `FEATURE_SUMMARIES=false`; add only `FEATURE_BBB_INTAKE=false`. | §6 |
| Q9 | Same as #98: record the non-secret lab facts (no IPs, VM addresses or credentials); the engine stays PENDING until recorded. *Update 2026-11-23: the guide parked this until the lab speech endpoint exists (PR #98, merged).* | §4 |
| Q10 | Separate ffmpeg process, never linked; an LGPL build, no GPL-only parts; send the lab image's `ffmpeg -version` configuration before relying on it; H.264/AAC must be possible from the LGPL build; record version and configuration in the decision record and release notes. | §8 |
| Q11 | A separate `tusd` server; verify its licence before adding it; do not write the tus protocol in FastAPI. | §3, §8 |
| Q12 | `boto3`; verify the licence and pin it. | §8 |
| Q13 | No Moodle service-account token; the module calls no Moodle web service. | §9 |
| Q14 | A hosted production provider stays open; if chosen, lesson audio may go under SEC-07 and the data map. B8.5 audio never goes to a hosted provider. | §9 |
| Q15 | `shared.audit_log` kept 90 days, including the LTI `sub`; record it in the data map. | §9 |
| Q16 | App-C 9 is in scope: Student 4 checks Moodle 5.3's own AI features for overlap with chapters and summaries. | §12 |

**Q17, answered** ([guide's answer](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), posted 2026-11-26): how C-09 is met for captions, chapters and summary is accepted as proposed in §9: a `review_state` on the lesson, a snippet given only after approval, and re-processed output that waits aside while the approved version keeps being served. (1) A first run may sit at its path before approval, with the exposure recorded in §9 as an accepted limitation. (2) An administrator may approve. (3) A re-process of an approved lesson waits for approval. The design text keeps its **Proposed** label.

### Still open after the answers

- **Q9, the speech engine:** stays PENDING. The guide parked ADR 0002 on 2026-11-23 (PR #98, merged): the lab speech endpoint does not exist yet, so there are no lab facts to record, and he will post the non-secret facts when it is built. No engine is chosen.
- **Q10, the ffmpeg build:** the lab image's `ffmpeg -version` output (with its configuration) must be sent to the guide first; the guide said on 2026-11-23 it is needed when the Release 3 pipeline relies on an LGPL build. Until then the H.264/AAC output from an LGPL build is not shown to be possible. **Compliance status:** the Lesson Processor demo (PR #129) runs whatever ffmpeg is installed locally or by `apt` in CI, and encodes with `libx264`, which is a GPL encoder. The guide recorded a narrow exception for the demo only on 2026-11-22 (decision 0013, PR #129): ffmpeg runs as a separate program, nothing is added to `requirements.txt`, and the status stays "ffmpeg with libx264 is GPL; not an approved production build". The exception ends when the demo is removed or replaced and is not a precedent: the demo is a local demonstration, and its encoder must not be read as the build chosen for the pipeline. The production build is the LGPL build of Q10, once its configuration is shown. **Fallback (Proposed, for the guide):** if the lab build cannot produce H.264/AAC without GPL parts, one of: (a) an LGPL ffmpeg build with an H.264 encoder whose licence the guide approves (the candidate and its licence are read and recorded first, CLAUDE.md §2.10); (b) a narrow written exception for the pipeline, like decision 0013 but limited to it; or (c) a change of the output codec, which is a PRD change that only the guide can make. Until one of them is chosen, the transcode step (work row 9, FR-V-03) does not start.
- **Q14, a hosted production provider:** not chosen.
- **`tusd` and `boto3`:** licences read on 2026-11-19; versions are pinned in the PR that adds each one.
- **Approval:** the guide approved this document ([comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), posted 2026-11-26); it takes effect when he merges the pull request that sets `Status: Approved`.

Other items stay in §4 and §13: the B8.5 evidence, App-C 4 (lab run) and App-C 7 (WER baseline) need lab work, not a decision.

## 13. Work breakdown

One requirement (or one tightly related group) per pull request. Feature work starts only when this document says `Status: Approved`. Items marked "Release 0" are foundation work the PRD places in Release 0 [§D1] and may start earlier. Release 3 depends on Release 0; Release 5 depends on Releases 2 and 3 [§D1].

| Order | Pull request | Requirements | Depends on | Notes |
|---|---|---|---|---|
| 1 | B6 contract: schema and at least one valid example | B6 (contract) | none | **Release 0.** **Merged**: B6.3 PR #32, B6.2 PR #93. Frozen at the end of Release 0 |
| 2 | `media_paths` shared library, including B6.4 with the `none` implementation | B6.1, B6.4 | 1 | **Release 0.** **Merged**: PRs #84, #85, #86 (split of #38) |
| 3 | B8.5 lecture videos | B8.5 | none | **Release 0 test data.** Dataset checker and tests merged (#82, #89, #99, #125); the data (five lectures, 2380 s, transcripts, four consent lines) merged in #169 and the status is COMPLETE under decision 0004 |
| 4 | Appendix C verification of items that concern the video pipeline | App-C #4, #7, #8 (and #6, #9, which are Release 0) | Lab; 3 for #7 and #8 | **Release 3** for #4, #7, #8 (PRD App-C: the first release that relies on them); #6 and #9 are Release 0. #4 record merged but NOT VERIFIED (#96); #7 preparation merged (#103); #8 audit #104 merged and four written consent lines in #169 (merged); speech ADR #98 (merged; parked by the guide because the lab speech endpoint does not exist yet). Preparation may start earlier |
| 5 | Storage adapter | FR-V-12 | Q3, Q12 (decided); 2 | Release 3. Moved before the upload because the upload stores through it |
| 6 | Data model and job queue: migrations, `video.lesson/upload/job/step`, worker loop | §C4.5, OPS-07, OPS-10 | Q1, Q4, Q7 (decided); 5 | Release 3 |
| 7 | Resumable upload | FR-V-01 | Q11 (decided: `tusd`); 5, 6 | Release 3 |
| 8 | Upload form | FR-V-02 | 7; B3 launch | Release 3 |
| 9 | Transcode and poster | FR-V-03 | Q10 (open: LGPL build check, fallback in §12); 6 | Release 3 |
| 10 | Transcription and captions | FR-V-04 | Q9 (parked: the lab speech endpoint does not exist yet); 6; B5 | Release 3 |
| 11 | Chapters | FR-V-05 | 10 (chapters are made from the transcript) | Release 3 |
| 12 | Summary | FR-V-06 | 10; Q8 (decided: off by default) | Release 3. Feature flag |
| 13 | Slide index | FR-V-07 | 9 | Release 3. Feature flag, on by default |
| 14 | Manifest | FR-V-08 | 9, 10, 11 (all required B6.2 files) | Release 3. `lesson.json` written last |
| 15 | Status page | FR-V-10 | 6 | Release 3 |
| 16 | Re-process | FR-V-11 | 14 | Release 3. The swap waits for approval when the lesson has approved outputs (C-09, row 17) |
| 17 | Embed snippet, review state and the approve route | FR-V-13; C-09 (proposed, Q17) | 14 | Release 3. Builds `review_state`, `pending_pipeline_version`, `approved_by_sub` and `approved_at` (§5) and `POST /lessons/{id}/approve` and `POST /lessons/{id}/discard-pending` (§6) |
| 18 | Retention | FR-V-15 | Q6 (decided); 14 | Release 3 |
| 19 | BigBlueButton intake | FR-V-09 | App-C #4 verified; Q2, Q5 (decided); 14 | Release 3 |
| 20 | Harness smoke test | Release 3 [§D1] | 1–19 | The harness is Module 2's |
| 21 | README, `.env.example`, changelog, traceability, data map, release notes | §D2 items 5–7, §E4, §E6 | All | Release 3 exit criteria |
| 22 | *(R5, stretch)* Checkpoints | FR-V-14 | Frozen after Releases 2 and 3 are frozen [§D1] | Release 5. Design added before its code starts |

Demonstration code outside this plan: the paths demo (PR #117, merged) and the lesson processor demo (PR #129, merged 2026-11-23) are local demonstrations, not the Release 3 pipeline. The guide answered on PR #129 (2026-11-19) that the demo may merge as an **explicit one-PR demonstration exception** to CLAUDE.md §6a.2 and §7 item 7. That exception covers that PR only (the `libx264` use in it has its own narrow recorded exception, decision 0013, guide, 2026-11-22, limited to the demo): this design is `In review`, no design approval is implied, and feature work for the Release 3 pipeline waits until this document says `Status: Approved`.

## 14. Review and approval

- [x] Owner: I understand and can explain every section.
- [x] Peer reviewer: checked against the PRD chapter and the contracts; comments resolved.
  - Limits of the peer check: it was a first pass against PRD C4, the contracts the module provides and uses, `modules/video/CLAUDE.md` and the template. It does **not** cover the "verified" library versions and licences, the ffmpeg build (Q10 is the guide's), `tusd` hook behaviour, BigBlueButton metadata (App-C 4, a lab item), the B6 schema details, or `.env.example` against §6. The design was read as it stands on `main` after #240 (merged; commit `46e6301`), including the check for the creating `POST`, the CSRF and `Origin` rule, the same-platform administrator rule and `last_activity_at`; no advice item is left open. The peer check is not the guide's approval.
- [x] Guide: approved (sets `Status: Approved`) ([comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189)).

## 15. Addendum: FR-V-14 checkpoint questions (Release 5, stretch)

**Status: Approved.** The guide approved this addendum on 29 December 2026 on issue 112 ([comment](https://github.com/narenccode/learnops/issues/112#issuecomment-8184268576)), after the peer approval of #645, and gave the go for pull requests 1 to 5 of 15.9, in that order. `FEATURE_CHECKPOINTS` stays off by default, and the default of 3 questions per chapter stays provisional until the G-9 lab run. The approval in section 14 covers sections 1 to 13 (Release 3).

### 15.1 Scope

FR-V-14: "Checkpoint questions per chapter via B5 → B7 items (separate activity) and `cues.json`
entries." PRD C5 adds: AI-drafted only, mentor-approved, ungraded, no points or leaderboards. B7 rules
R1 to R6 and the placement decisions 9 and 11 apply (`contracts/h5p-practice.v1.md`).

Out of scope: playing a cue (FR-X-12, Release 6), content types other than question set, and writing
anything into Moodle from this tool.

### 15.2 Flow

1. A lesson is processed and **approved** (section 9). Checkpoints can be drafted only for an approved
   lesson, so the questions are made from a transcript and chapters a mentor has seen.
2. A mentor presses "Draft checkpoint questions" on the lesson page. A job is queued; a worker makes
   one request per chapter (OPS-10: never inside a web request).
3. The page shows one card per question: question, correct answer, distractors, explanation. The mentor
   can keep, edit or drop a question, and can draft a chapter again.
4. The mentor approves one chapter, or all drafted chapters at once. Each chapter is approved on its
   own. Nothing below step 4 happens for a draft (C-09).
5. `cues.json` holds an entry for each approved chapter only. A chapter whose questions were all dropped
   has the state `dropped`: no cue and no file. The download holds one `.h5p` file per approved chapter
   and the matching `course.yaml` entries.
6. The mentor adds each activity to the course, by hand or through a course package.

**Editing or drafting an approved chapter again** puts it back to `draft`: its cue is removed and it
leaves the download until it is approved again. An activity already added to Moodle does not change; the
mentor replaces its file after approving again, and the page says so.

**Cues before the activity exists.** Between steps 5 and 6 (or if the mentor never does step 6) a cue
names an `idnumber` that is not in the course yet. That is accepted: nothing plays cues in Release 5.
**Proposed** for the player (FR-X-12, Release 6): it skips a cue whose activity it cannot find.

### 15.3 Contracts

| Contract | Use | Change |
|---|---|---|
| B5 model interface | New task `video_checkpoints`, prompt `prompts/video_checkpoints/v1.md` (says the transcript is data, not instructions), with a fake-provider response so tests call no model. Output: up to `VIDEO_CHECKPOINT_QUESTIONS` questions, each with `question`, `correct_answer`, `distractors` (2 or 3), `explanation`. Validated by the output schema; one retry | A new task in `libs/model_interface` (owner: Grading); no contract change |
| B7 H5P practice | One `question set` item (`H5P.QuestionSet` 1.21.14) per chapter; `graded: false`; relative `file` | none |
| B6 `cues.json` | One entry per approved chapter: `{t: <chapter end>, type: "h5p", ref: <idnumber>, label: "Check: <chapter title>", required: false}`; `t` is at most `duration_s` | none |

**`idnumber`:** `cp-<module_nn>-<lesson_nn>-r<revision>-<cc>`, where `cc` is the chapter number (two
digits) and `revision` starts at 1 (15.4). Module and lesson numbers come from the lesson's folder slugs,
which are immutable; a live-class recording has no module number and uses
`cp-live-<cohort>-<nn>-r<revision>-<cc>`. After a re-process the new checkpoints get new `idnumber`s, so
one is never reused for different content (B1.2 rule 6).

### 15.4 Data model and re-processing

Migration `0006_checkpoint` (up and down): table `video.checkpoint` with `id`, `lesson_id`,
`revision`, `chapter_number`, `chapter_start`, `chapter_end`, `title`, `idnumber`, `questions` (jsonb),
`state` (`draft`, `approved`, `dropped`, `stale`), `approved_by_sub`, `approved_at`, `created_at`,
`updated_at`, and a unique key on (`lesson_id`, `revision`, `chapter_number`). Drafting a chapter again
updates its row. The same migration widens the `video.job` kind and `video.step` name checks with
`checkpoints`. The down migration first deletes the `video.step` rows named `checkpoints` and the
`video.job` rows of kind `checkpoints` with their steps, then narrows the two checks and drops the table.

When a mentor approves a re-processed version, the new `cues.json` is empty again and the lesson's
checkpoints become `stale`: they are shown as "made for an earlier version", and nothing is drafted or
published by itself. The next drafting uses the next `revision`. `pipeline_version` cannot be used for
this, because a re-process with unchanged code keeps the same value. Titles edited after drafting are
used for the cue label at approval.

`cues.json` is replaced through the storage adapter in one step. `lesson.json` already names it, so the
manifest does not change. Every approve and edit writes an audit entry (OPS-06).

### 15.5 Interfaces

All five routes check that the caller is an administrator or a mentor of **the course the lesson
belongs to**, not only that the lesson exists (the same check as the review routes); changes need CSRF.

| Route | Purpose |
|---|---|
| `GET /lessons/{id}/checkpoints` | The cards and their state |
| `POST /lessons/{id}/checkpoints/draft` | Queue drafting, for all chapters or one (`chapter`) |
| `PATCH /lessons/{id}/checkpoints/{chapter}` | Edit or drop questions |
| `POST /lessons/{id}/checkpoints/approve` | Approve one chapter (`chapter`) or all drafts; rewrites `cues.json`. Pressing it twice changes nothing the second time |
| `GET /lessons/{id}/checkpoints/download` | Zip of the `.h5p` files and a `course.yaml` fragment; refused until approved. The page says to set each activity's grade type to **None** |

CLI: `video checkpoints <lesson>` drafts from the command line, with `--dry-run`, `--check` and
`--config`; it never approves. Undo: `video checkpoints <lesson> --remove` deletes the lesson's
checkpoints and empties `cues.json` (activities already added to Moodle are removed there by hand).

Configuration: `FEATURE_CHECKPOINTS` (default `false`, EXT-05), `VIDEO_CHECKPOINT_QUESTIONS` (questions
per chapter, default 3; the default is confirmed only after the G-9 lab run) and `VIDEO_CHECKPOINT_INPUT_BUDGET`
(default 4000, the same reason as chapters). Text of a chapter over the budget is condensed as for
chapters.

### 15.6 The `.h5p` file

A zip with `h5p.json` and `content/content.json` for `H5P.QuestionSet`, built at download time; no
`.h5p` file is committed (B7 R5). It carries no H5P library folders, so it relies on the libraries
installed on the Moodle site (decision 0008).

**Checked in the lab** (29 December 2026, Moodle 5.3, made-up questions): an H5P activity accepted the
file, with `H5P.MultiChoice` 1.16 inside the question set. B7 does not pin that library; `libs/h5p`
states it as a Moodle site prerequisite, with the check to repeat after content type updates.

Course Studio (FR-S-12) needs the same file format, and code is never copied between modules (EXT-09).
**Decided** (guide, 29 December 2026; Studio owner agreed): a shared library `libs/h5p`, merged in
[#655](https://github.com/narenccode/learnops/pull/655).

- One writer per content type, each taking plain models. Video built the question-set writer; Studio
  adds its types (FR-S-12: drag-and-drop or ordering, branching scenario, B7 §2) without changing it.
- The escaping rule (model text is written as text, never HTML) and the H5P library versions (B7,
  decision 0008) live in the library.

### 15.7 Security and privacy

- Questions are drafted by the **lab model only**; no new hosted-model spending. The chapter's transcript
  text is what is sent. `docs/data-map.md` gets the new rows: drafts in the tool database (kept as long
  as the lesson), transcript text to the model, approver `sub` (as for lesson approval).
- The transcript is data, not instructions (same prompt rule as chapters). Model text is shown as text,
  never as HTML, and is escaped when written into the H5P content.
- Caption errors (first baseline 16.66 %, decision 0035) can put a wrong word into a question. The mentor
  review is what catches it; a draft never leaves the tool without it.
- Learner launches are refused as for every route (EXT-07).

### 15.8 Tests and acceptance

Test data: the B8.6 practice sample (`testdata/b8-6-model-comparison/`), synthetic transcripts and a fake
model. Tests: task output validation; the question-count setting; per-chapter approval; an edit or a new
draft removing the cue; a mentor of another course refused; approve twice; budget and condensing; no draft for an unapproved lesson; cue
entries valid against B6 and within `duration_s`; nothing written or downloadable before approval;
`graded: false` and the `course.yaml` fragment valid against B1; the zip's two files; re-process leaves no
stale cue; migration up and down; `--dry-run` changes nothing.

Lab: one lesson drafted, reviewed (time recorded for G-9, ≤ 5 min per week's practice), added to a lab
course and restored ungraded.

### 15.9 Work breakdown (each at most 800 lines)

| # | Pull request | Depends on |
|---|---|---|
| 1 | `video_checkpoints` task and prompt | guide's go |
| 2 | Migration, drafting job, CLI, flag | 1 |
| 3 | Review routes, approval, `cues.json` | 2 |
| 4 | Front-end cards | 3 |
| 5 | The download (`libs/h5p` is merged, #655) | 3 |

### 15.10 Open questions

| # | Question | Who | Answer |
|---|---|---|---|
| A1 | The tool cannot add activities to Moodle (no web services here, Moodle unchanged). Is a download the mentor adds by hand enough, with a course package as the other way? | Guide | **Decided: yes** (29 December). By hand or through a course package |
| A2 | An H5P activity added by hand in Moodle gets a grade unless the mentor sets the grade type to None. Is an instruction on the download page enough? | Guide | **Decided: yes** (29 December). The download page says to set the grade type to None; CK-11 catches a graded one |
| A3 | A shared `libs/h5p` for FR-S-12 and FR-V-14 | Guide | **Decided: yes** (29 December). Built by the Video owner (#655) |
| A4 | New task in `libs/model_interface` | Grading owner | **Agreed** (peer review on #645); the guide has no objection |
| A5 | Questions per chapter: a setting, default 3, checked against G-9 (a week also holds FR-S-12's items) | Owner, peer | **Decided** as proposed: default 3. G-9 lab run on 30 December 2026: a week of 25 chapters was reviewed in 4 min 55 s for Video's part alone (made-up short chapters, developer reviewer). This is a partial result: the combined week with Studio's items and a second reviewer are still open, so the default stays 3 and G-9 is not yet shown; see `docs/releases/r5.md`. The guide has no objection |
| A6 | B1.2 rule 6 says an `idnumber` is never reused for a different activity, and a re-process can change the chapters. Is a `revision` in the `idnumber` enough? | Guide | **Decided: yes** (29 December). A new `revision`; an `idnumber` is never reused |
