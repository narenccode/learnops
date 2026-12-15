# The harness takes a backup file and enrols the learner and mentor itself

**Date:** 2026-12-15
**Status:** proposed by the module owner; the Studio owner agreed on issue #112 (15 December 2026); the guide sets Approved.
**Requirement:** PRD FR-C-08, C2.7
**Numbering:** 0030; taken again at merge if another record has merged first.

## Decision

- `checker integration` takes the backup to restore as `--backup <file.mbz>`. The file is a test backup kept
  outside the repository; the harness never reads it into a report and never prints its path.
- After the restore the harness enrols the learner test account as Student and the mentor test account as
  Teacher in the new course, through the browser (Moodle's manual enrolment page). The non-member is never
  enrolled. A backup holds no users (B8.2), so without this step the role tests have nobody to sign in as.
- The report names the Moodle version it ran on (5.3 only for now). Studio's `restore_state` will read it
  from there, so one result per Moodle version is already the shape of the report.
- The Studio build and its per-build JSON file stay in Release 2; that stage is reported `not run`.

## Why

Checker design section 6.2 names neither option. A run needs a backup and users in the restored course, and
both are test data of the lab, not of the repository.

## Alternatives considered

- Restore with users inside the backup: the sample course holds no users on purpose (no learner data, rule 4).
- Enrol by hand before each run: the run would not be repeatable, and the undo could not remove what the
  harness did not create.

## Undo

`checker integration --undo <run-id>` deletes the courses the run recorded. The test accounts stay; they are
removed with `python -m checker.accounts --remove`.
