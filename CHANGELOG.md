# Changelog

All notable changes to LearnOps, by release. The newest release is first. Release notes with limitations
are in `docs/releases/`.

## Release 3 (in preparation; not tagged or accepted) — Video

Updated 22 December 2026 after the lab runs. Contents, measured results and every open point are in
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

See `docs/releases/r3.md`. The main ones: the 30-minute target for a 90-minute recording was met once (25 min 54 s) and
only with the condensed chapters input at a budget of 4000 (merged, but the default budget is 20,000 and took 44 minutes); caption word error rate is not measured;
the BigBlueButton course link is now written by the gateway (#592, live on the lab), but the intake has not yet been checked end to end with a row the gateway wrote (the one lab check used a hand-made row); learners do not see the AI summary,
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
  path prefix and https are kept (#590: merged, **not yet deployed on the lab**; a temporary nginx line stands in).

### Known limitations

See `docs/releases/r2.md`: activities cannot be added or removed, a changed order is not saved, there is no
autosave, `sections-only` is not offered by the worker, the routes or `studio build`, and G-1 was measured once
(about 2 minutes, by the checker owner, for a ready-made package).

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
