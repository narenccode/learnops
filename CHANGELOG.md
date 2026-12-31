# Changelog

All notable changes to LearnOps, by release. The newest release is first. Release notes with limitations
are in `docs/releases/`.

## Release 5 (in preparation; not tagged or accepted) — Video part (FR-V-14)

Updated 30 December 2026 after the lab run. Contents, results and every open point are in `docs/releases/r5.md`; only the
guide freezes and tags (PRD D2). The Studio part (FR-S-12) is in the Studio owner's notes.

### Added

- Checkpoint questions per chapter (FR-V-14, stretch), behind `FEATURE_CHECKPOINTS` (off by default): a worker job drafts
  multiple-choice questions from each chapter's transcript text through the model interface; mentors edit, drop and approve
  them on the lesson page; the download is a zip of one `.h5p` question set per approved chapter plus a `course-fragment.yaml`;
  `cues.json` gets one `h5p` cue per approved chapter. `python -m video.checkpoints` drafts from the command line, with `--dry-run`, `--check` and `--remove`.
- Settings `VIDEO_CHECKPOINT_QUESTIONS` (default 3) and `VIDEO_CHECKPOINT_INPUT_BUDGET` (default 4000); table `video.checkpoint`
  (migration `0006_checkpoint`); `libs/h5p` question-set writer.

### Known limitations

See `docs/releases/r5.md`. The main ones: the 5-minute review target (G-9) was met for Video alone (4 min 55 s for 25 chapters,
made-up short chapters, the developer as reviewer), not for the combined week with Studio's items, and with a second reviewer;
the lesson page has no "Edit again" for an approved chapter (the service has it); a lecture-length real chapter and the step
"re-process, then approve" were not run on the lab; the restore and role tests passed on Moodle 5.3 on 31 December (25 of 25) on a hand-made backup, but the harness does not read that backup in its check stage and no check yet compares a cue ref with an activity idnumber.

### Upgrade steps

Apply the new migrations (`db_migrate up`, which also applies any waiting `shared` migration), then grant the `video` database
account access to `video.checkpoint` (Video README, section 3), then set `FEATURE_CHECKPOINTS=true` if wanted and rebuild
`video-web` and `video-worker`. Undo: set the flag to `false`; `python -m video.checkpoints <lesson folder> --remove` removes one
lesson's drafts.

## Release 3 (in preparation; not tagged or accepted) — Video

Updated 28 December 2026 after the lab runs. Contents, measured results and every open point are in
`docs/releases/r3.md`; only the guide freezes and tags (PRD D2).

### Added

- Video pipeline steps run by a job queue and a worker: transcode (720p, poster), captions and transcript through
  the speech interface, chapters and summary through the model interface, slide index, lesson file (`lesson.json`).
- A lab speech service and a lab model service in Compose (decisions 0031 and 0032), with a call log and audit rows
  that hold no text.
- Resumable uploads (tusd, hooks, upload checks), the lesson list and lesson pages for mentors and administrators,
  chapter title edits, re-processing with approve or discard of the waiting version, retry, and the embed snippet.
- Storage: a local folder or an S3-compatible bucket (`libs/media_storage`); retention on a timer, `video remove`
  and restore; backup and restore steps.
- BigBlueButton intake (off by default): a poller that downloads the recording's video file.
- `python -m video.smoke`, the ten-step smoke test.

### Known limitations

See `docs/releases/r3.md`. The main ones: the 30-minute target for a 90-minute recording was met twice (25 min 54 s and 29 min 25 s),
only with the condensed chapters input at a budget of 4000 (now the default; a budget of 20,000 took 44 minutes), both on a
looped recording already at 720p, with upload time not counted and chapter quality not yet evaluated; the caption word error rate (16.66 % on the first run, decision 0035) has no target yet;
the BigBlueButton course link is now written by the gateway (#592, live on the lab), and the intake passed end to end with it on 28 December, with a short test meeting only (no real class recording); learners do not see the AI summary,
chapters or slides until the learner player (Release 6); media signing is off and uploads are not scanned for viruses.

### Upgrade steps

First release of this module: apply the migrations in `modules/video/migrations` in order.

## Release 2 (in preparation; not tagged) — Course Studio

### Added

- Course packages: zip import and export, stored versions, and routes to list, read, export and create a package from an uploaded zip.
- `studio validate`: checks a package against B1.
- The marking table as HTML, and safe HTML for Page and Assignment bodies.
- A mentor reaches only the packages of the launch course; changes carry the gateway's CSRF token.
- The front-end setup: session, package list and package page, served at `/app/`.
- The outline of a package with keyboard move, the week preview in a sandboxed frame, the item form with a Markdown box and preview of unsaved text, and saving one activity's text as a new version.
- The `.mbz` writer (Moodle 5.3 format, `full` mode), the build worker, and routes to request, view, list and download builds.
- Validation of every stored version by the worker (B1 and the checker's rules).
- Reading a Moodle backup back into a course package (library).
- `sections-only` mode in the `.mbz` writer (library).
- A page that shows the validation result of a package, and a page that imports a Moodle backup.
- `studio build` (a stored version, with a build record), `studio import-mbz` and `studio record-restore`
  (records the harness's restore result).
- The Studio front-end checks in CI.
- Import of a Moodle backup runs in the worker through a queue, with `POST /api/imports` answering 202 and a page that polls.
- Studio runs on the lab tools server behind the gateway. `/app` without the slash redirects to a relative `app/`, so a
  path prefix and https are kept (#590: deployed on the lab on 28 December; the temporary nginx line was removed).
- The harness's restore result for the deployed build was recorded with `studio record-restore` in the deployed database
  (29 December). The adoption test of `r2-rc1` passed for every step that was run; the parts that were not run are listed
  in `docs/releases/r2.md`.

### Known limitations

See `docs/releases/r2.md`: activities cannot be added or removed, a changed order is not saved, there is no
autosave, `sections-only` is not offered by the worker, the routes or `studio build`, and G-1 was measured once
(about 2 minutes, by the checker owner, for a ready-made package). The guide waived these on 28 December 2026 (issue 112),
each with its end: FR-S-01 in a later release, FR-S-07 and FR-S-11 when design test row 500 passes, G-1 when the full
15-minute workflow is measured on the deployed Studio.

## Release 1 (in preparation; not tagged or accepted)

Module 2, the course quality release. Written 15 December 2026 and updated on 24 December 2026. "On main" means
merged, not accepted: the state of each requirement and criterion is in `docs/releases/r1.md`.

### Added

- **`checker check`** for a course package folder and for a Moodle backup (`.mbz`), with a text or JSON
  report and the standard exit codes (FR-C-01, FR-C-04). All thirteen rules CK-01 to CK-13 (FR-C-03) and
  the learner-path simulation (FR-C-02).
- **`checker diff`** compares two course models (FR-C-05).
- **Role tests** (FR-C-06, FR-C-07): `checker roles` runs the 5 roles × 3 screen profiles from a checked
  YAML expectations file; `checker runs delete` removes a stored run; a script creates and removes the
  fixed test accounts. Run on the Moodle 5.3 lab: 25 of 25 on 15 December and again on merged `main` on 18 December.
- **Integration harness** (FR-C-08): `checker integration` checks a backup, restores it on Moodle 5.3, enrols
  the test accounts, runs the role tests and removes the course (`--undo`), with one report. Run on the lab
  on `main` on 18 December. The planted-error assertions (B8.3, CK-01 to CK-13) are merged.
- **Mentor web service for the checker** (FR-C-09, part): upload intake, a check worker and a web API
  behind the LTI gateway, with run storage per course, CSRF checks and an audit entry per run
  (SEC-02, SEC-05, SEC-09, OPS-10).
- **Mentor web page** (FR-C-09, part): upload a `.mbz`, follow the check, read findings by severity with their
  place and fix. No Studio package upload and no role-test results yet.
- **One client id per tool** in the gateway, and an optional writer of `shared.course_link` (off by default).
- **`libs/lti`, `libs/gateway_session`** (B3, SEC-01, SEC-02, EXT-07): LTI 1.3 launch validation and a gateway
  with server-side sessions. Launches from the live lab Moodle were checked on 17, 18, 21 and 22 December: a mentor is accepted, a learner is refused.
- **Shared database** (OPS-07): a reversible migration runner, `shared.course_link` and `shared.audit_log`,
  and `libs/audit_log` to write an entry (OPS-06).

### Changed

- Contract B2: `grade_item` is `null` for an assignment whose grade type is None (additive); the optional
  `grade_item.type` (#335); CK-12 flags every URI scheme except `data:` (#320). The last two were merged with
  the guide's approval.

### Known limitations

The mentor web page of FR-C-09 is partial. The acceptance criteria (PRD C2.7) are met on the lab, not yet
accepted by the guide. Build, grading and video smoke stages of the harness are not run (Releases 2 to 4).
See `docs/releases/r1.md`.

## Release 0 (in preparation; not tagged or accepted)

Written 28 November 2026 from the contents of `main` (`8ac213e`) and updated on 1 December 2026 after decision 0023. "On main" means merged, not accepted: the
state of each item, and what is still missing, is in `docs/releases/r0.md` and
`docs/release-0/freeze-readiness-checklist.md`. Only the guide freezes and tags (PRD D2).

### Added

- **Contracts (PRD Part B), as files on `main`:** B1 course package, B2 course model, B3 LTI 1.3 launch,
  B4 Moodle web services, B5 model interface, B6 lesson manifest with slides, cues and chapters, B7 H5P
  practice. Each has a schema, examples and tests under `contracts/` and `libs/contracts/tests/`. **B1 to B8 v1 are frozen by decision 0023** (merged 1 December 2026, the guide's one review of the whole set); B4 froze earlier (decision 0018, #251) and its contract file says Frozen since #278. Each owner puts the status line in freeze form (B2 #292, B3 #293). Open points that stay open are listed in decision 0023.
- **`libs/contracts`:** validators for B1 course packages and course-level rules, and the repository-wide
  contract example validator with its CI step (EXT-09).
- **`libs/media_paths`:** B6 media path templates (Release 0 library, PRD D1).
- **Test data (B8):** folders for B8.1 template course, B8.2 sample course, B8.3 planted errors, B8.4
  synthetic submissions, B8.5 lecture videos and B8.6 model comparison. B8.3 holds 14 variants mapped to the
  rules: 4 are packages and 10 are `.mbz` variants built on the Moodle 5.3 lab and published as the GitHub release `testdata-b8-3-v1` (not in Git; decision 0022, #280). Two are scripted and labelled synthetic: CK-08 (#262) and CK-06 duplicate (#281). No checker has run on them.
- **Design documents:** studio, grading, video and checker are `Approved` (the checker design by the guide on 1 December 2026, #290; its section 12 items 28 to 32 stay open).
- **Decision records:** `docs/decisions/0001` to `0023` (two records share 0001: the LTI library and B5; see the register).
- **Repository standards:** CI (tests, lint, types, secret scan, dependency audit), pre-commit, code owners, the
  review handbook and `docs/RELEASING.md`.

### On main but not part of Release 0 (PRD D1: first release that uses them)

- `libs/model_interface` and the speech interface (Release 3), `libs/moodle_ws` (Release 1 for the Checker's
  course lookup), `libs/speech_eval`. `libs/lti` is not on `main`.

### Changed

- Nothing: Release 0 is the first release.

### Known limitations

See `docs/releases/r0.md`. In short: no Course Checker code, role tests or harness (Release 1); no restore or
role matrix has run (waived for Release 0 only, decision 0023); the B8.2 baseline and the B8.3 variants were built on the Moodle 5.3 lab (the baselines are temporary and are replaced in Release 2) and no checker has run on them. The B8.1 backup is built and published (release `testdata-b8-1-v1`, 24 November 2026).
