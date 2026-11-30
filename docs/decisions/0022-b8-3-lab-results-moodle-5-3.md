# B8.3 `.mbz` variants: lab results on the Moodle 5.3 lab site

**Date:** 2026-11-30 (probes 2026-11-29)
**Status:** results recorded by the Student 2 owner. The guide accepted the v2 baseline as the temporary clean baseline and answered the three questions below ([issue #256, comment 7277408243](https://github.com/narenccode/learnops/issues/256#issuecomment-7277408243) and [comment 7283924722](https://github.com/narenccode/learnops/issues/256#issuecomment-7283924722), 30 November 2026)
**Owner:** Student 2
**Requirement:** PRD B8.3, C2.3, A11; decisions 0014 (5.3 only) and 0021 (App-C 10)
**Contracts touched:** none
**Numbering:** 0022, the next free number when this was written (`main` has 0001 to 0021). It is taken again at merge if another record has merged first.

## How the files were made

Moodle 5.3 lab site (the backups say Moodle 5.3+ (Build 20261030), version 2026100500.08; the Notifications page offers 5.3.1+ (Build 20261124) as an update, not installed), shared administrator account, Moodle's own Backup and Restore screens only. No role, setting or plugin was changed. Baselines: the temporary B8.2 course and the merged B8.2 + B8.1 course, hand-built by the B8.2 owner (v2, marking workflow on; v1 replaced, issue #256). Each Moodle-built variant: restore the baseline as a new `TMP-B83-<variant-id>` course, one change on Moodle's screens, back up with user data off, compare with the baseline by idnumber. The temporary courses were deleted. Files: GitHub release `testdata-b8-3-v1` (see its notes for sizes and SHA-256). Screenshots and logs stay local.

## Results (text only; no address, token or learner data)

| Variant | Made by | What the backup holds (hand comparison with its baseline) |
|---|---|---|
| ck-01 | Moodle | `wk-03-guide` availability: date condition `<` 1 Jan 2020 00:00 (lab time zone); Moodle words it "Available until end of 31 December 2019" |
| ck-04 | Moodle | Week 3 section: its condition on `wk-02-task` plus a second one on a cm that no activity has; Moodle kept the condition ("(Missing activity)") |
| ck-05 | Moodle | Week 2 section waits for `wk-03-task`, Week 3 for `wk-02-task`; Moodle accepted the loop |
| ck-06 invalid | Moodle | `wk-01-guide` has the idnumber `Week 1 Task`; Moodle keeps it as written |
| ck-06 duplicate | **script** | Moodle refuses a second equal ID number. One `module.xml` edited (`wk-01-guide` -> `wk-01-task`); SHA-256 before and after in the report |
| ck-07 | Moodle (merged) | `final-project` max grade 100 -> 80; course total 200 -> 180 |
| ck-08 | **script** | feedback criterion `moduleinstance` 149 -> 158 (no activity has 158); only `completion.xml` differs; by idnumber the protected items equal B8.1 |
| ck-10 | Moodle | `wk-01-task` marking workflow 1 -> 0 |
| ck-11 | Moodle | H5P activity `wk-01-practice` in Week 1, grade 10; total 100 -> 110; content-bank file carries the admin display name and user id 2 |
| ck-13 | Moodle | `wk-01-task` completion 2 -> 0; Week 2 still waits for it |

Every file: no `users.xml`, no users folder, no e-mail address; `completion.xml` at the archive root.

## Moodle behaviour seen (observation, 5.3)

- A second activity with an existing ID number is refused ("This ID number is already taken"). `Week 1 Task` is accepted.
- A restriction on a deleted activity, a loop between two sections, and completion switched off on an activity that is waited for are accepted without a warning (the loop: no warning reported).
- On restore, a completion criterion whose id matches no activity is dropped without a warning (ck-08 file restored as a new course, then backed up).
- Completion condition values stored in availability: complete 1, incomplete 0, complete and passed 2, complete and failed 3.
- An activity ID number left blank is written as an empty string; one never set is written `$@NULL@$`.
- Not checked: whether Moodle checks `.ARCHIVE_INDEX` on restore (the ck-08 index is unchanged); Moodle 4.5; the CLI restore route (no server access).

## The guide's answers (issue #256, 30 November 2026)

1. **CK-10 on an ungraded assignment:** it applies only to graded assignments, where graded means grade type Point or Scale. The template's `tpl-sample-task` has grade None (the backup holds only a text-type grade item), so it is not graded and gets no CK-10 finding. The v2 files are approved as the temporary clean baseline. PRD text and design were changed in #283 (merged).
2. **Course totals in ck-07 and ck-11:** CK-03 is recorded in `also_expected` for both, and the Moodle files are not changed to hide it.
3. **The shared admin's display name in the ck-11 file:** accepted ("Admin User" is Moodle's default; user id 2 is not personal data; no username, e-mail or `users.xml`); not rebuilt.
Also for the design owner: the ck-05 Week 4 question.

## Correction to earlier records

Decision 0021 and the A11 addendum of 2026-11-28 gave 5.3.1+ (Build 20261124) as the installed version. That was the update offered on the Notifications page. Both are corrected in the same pull request as this record.

## Baseline and checker caveats

No checker was run on any file. Whether the v2 baseline gives zero findings is for the Release 1 checker to show; question 1 is answered (CK-10 does not apply to `tpl-sample-task`). This record changes no contract.
