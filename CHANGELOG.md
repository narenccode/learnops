# Changelog

All notable changes to LearnOps, by release. The newest release is first. Release notes with limitations
are in `docs/releases/`.

## Release 3 (in preparation; not tagged) — Video

### Added

- Video pipeline steps: transcode, captions, chapters, summary, slide index and lesson file, run by a job queue.
- `libs/media_storage`: local folder or S3-compatible bucket.
- Upload file checks, lesson status and retry routes, re-processing, chapter title edits, the embed snippet,
  and retention with remove and restore.
- Lesson folder names and the lesson record; backup and restore steps.

### Known limitations

See `docs/releases/r3.md`: no upload, no web pages, and nothing verified on the lab.

## Release 1 (in preparation; not tagged or accepted)

Module 2, the course quality release. Written 15 December 2026 and updated on 18 December 2026 after the lab runs. "On main" means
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
  (SEC-02, SEC-05, SEC-09, OPS-10). **The web page is not built.**
- **`libs/lti`, `libs/gateway_session`** (B3, SEC-01, SEC-02, EXT-07): LTI 1.3 launch validation and a gateway
  with server-side sessions. Launches from the live lab Moodle were checked on 17 and 18 December: a mentor is accepted, a learner is refused.
- **Shared database** (OPS-07): a reversible migration runner, `shared.course_link` and `shared.audit_log`,
  and `libs/audit_log` to write an entry (OPS-06).

### Changed

- Contract B2: `grade_item` is `null` for an assignment whose grade type is None (additive); the optional
  `grade_item.type` (#335); CK-12 flags every URI scheme except `data:` (#320). The last two were merged with
  the guide's approval.

### Known limitations

The mentor web page of FR-C-09 is not built. The acceptance criteria (PRD C2.7) are met on the lab, not yet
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
