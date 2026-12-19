# B8.2 Sample Course

> **Status.** The package is written and passes the shared validator and a dataset test. Studio's own
> `.mbz` does not exist yet (Release 2). A **temporary** course was built by hand from this package on the
> Moodle 5.3 lab, for the B8.3 variants only (guide, #256): it restores and merges into the B8.1 template
> (section 5a). Nothing has been run through the checker. Labels: **PRD** = stated by
> the PRD. **Confirmed** = decided by the guide on PR #61 (2026-11-11, 2026-11-16). **Owner** = confirmed by
> the project owner on a GitHub issue (here #55 and #65, 2026-11-12). **Proposal** = the B8.2 owner's choice
> where the PRD is silent, or a value the owner marked a proposal; not a contract value. **PENDING GUIDE
> CONFIRMATION** = open decision. **PENDING MOODLE LAB** = needs a Moodle site.

## 1. Purpose and scope

**PRD §B8:** "A fictional 4-week project-based course package following B1". It is the clean baseline
for the checker (no false errors, PRD §C2.7), the input of the Studio build and restore test (PRD
§C1.7), and the parent of the planted-error variants in B8.3. Owner: Student 1. Release 0 test data.

It is a **package** (folder with `course.yaml` and Markdown bodies), not a backup. Studio builds the
`.mbz` later (FR-S-06, Release 2). Out of scope here: the `.mbz`, the B8.1 template, B8.3 variants,
B8.4 submissions.

## 2. Layout

```
testdata/b8-2-sample-course/
  README.md                 this file
  package/course.yaml       the B1 document (mode: full)
  package/weeks/01-guide.md … 04-guide.md   guide Pages (weeks 1 to 4; sections 4 to 7)
  package/weeks/01-task.md  … 04-task.md    task Assignments, each with one marking table
libs/contracts/tests/test_b8_2_dataset.py   the dataset test
```

## 3. Expected structure (plain list for the checker)

Weeks 1 to 4 are **sections 4 to 7**. The B8.1 template holds sections 1 to 3, and generated
sections for a merge test must be numbered after the template's last section, because a merge
restore keeps the name and summary of a section that already exists at that number (Owner,
Issue #55, 2026-11-12). The week titles and the idnumbers keep the week numbers. Every task:
`completion: submit`, `submission: [onlinetext, file]`, 25 points. Each week after the first
unlocks on the previous task.

| Section | Week | idnumber | Guide Page | Task Assignment | Unlocks after | Points |
|---|---|---|---|---|---|---|
| 4 | 1 | `wk-01` | `wk-01-guide` | `wk-01-task` | nothing (open) | 25 |
| 5 | 2 | `wk-02` | `wk-02-guide` | `wk-02-task` | `wk-01-task` | 25 |
| 6 | 3 | `wk-03` | `wk-03-guide` | `wk-03-task` | `wk-02-task` | 25 |
| 7 | 4 | `wk-04` | `wk-04-guide` | `wk-04-task` | `wk-03-task` | 25 |

**Section idnumbers (to update later).** `wk-01` to `wk-04` are kept because B1 v1 requires a section
`idnumber`. Issue #65 (2026-11-12) makes it optional (B1 `/contract-change`, PR #101, not merged yet); then
these idnumbers, the `course.yaml` comment, this table and the dataset test need updating. Activity
idnumbers are not affected.

Total: 4 sections (numbers 4 to 7), 8 activities, 100 points (`total_points: 100`, PRD B1.2 rule
3). Marking tables use only checks from PRD §C3.5: `http_ok:demo_url`, `repo_clone`,
`repo_file:TESTS.md`, `readme_sections:…`, `word_count:…`, and `—` for mentor judgement. Each task
body explains the submission format (A12); the marking tables follow the check format (A13).

## 4. Assumptions and decisions

| # | Item | Status |
|---|---|---|
| A1 | Weeks 1 to 4 are sections **4 to 7** (week 1 is section 4) | Owner (Issue #55, 2026-11-12): generated sections for the merge test are numbered after the template's last section (3). Using exactly 4 to 7 is the B8.2 owner's choice within that rule. The PRD's B1.1 example numbers its weeks from 1; that is an example, not a rule |
| A2 | The protected section is the B8.1 template's **section 3** (`Final project`, holding the two protected items), and B8.2 uses sections 4 to 7. It is **not** a field of `course.yaml`, and the contract and validator never hard-code it (PRD B1.4: configurable, no default). The dataset test names it in one place (`PROTECTED_SECTION`); the template's last section, which sets where the weeks start, is a separate constant (`TEMPLATE_LAST_SECTION`), because A4 (whether the built template has a later section) is still open | **Confirmed** (guide, PR #61, 2026-11-16, answer A2). The title and contents of section 3: Owner (Issue #55, 2026-11-12) |
| A3 | B8.1's README (PR #57, merged 2026-11-13) records the template's layout: section 1 `Orientation` (Page `Welcome`), section 2 `Sample week` (Page `Sample guide`, Assignment `Sample task`), section 3 `Final project` (the two protected items). The weeks are now sections 4 to 7, so they do not overlap sections 1 to 3. This resolves the earlier mismatch with B8.1 | Owner (Issue #55, 2026-11-12), as recorded in PR #57 (merged 2026-11-13) |
| A4 | What the template holds beyond section 3. The owner's rule is that generated sections are numbered after the template's last section, and the owner gives the last section as 3 ("numbers after 3"). No later template section is stated | Sections 1 to 3: Owner (2026-11-12). **No later section:** the built B8.1 template has sections 1 to 3 only (decision 0009), and the weeks merged into sections 4 to 7 on Moodle 5.3 (section 5a, 2026-11-29) |
| A5 | Each weekly task is 25 points, total 100 | Confirmed (guide, PR #61, 2026-11-16, answer A8) |
| A6 | **Course totals.** B8.2 alone declares its own total: `total_points: 100` (4 tasks of 25). The restored merged course declares an independent total of **200** (B8.1's 100-point `Final project` plus B8.2's 100). That target is supplied to the model builder and written to `course.total_points`; CK-03 never derives it from the computed activity or gradebook total. Which test uses which: **100** is used by `test_course_is_full_mode_with_a_total_of_100` and `test_each_task_is_worth_25_and_the_tasks_add_up_to_the_total` (this package alone); **200** is declared here and is used by no test in this pull request: it is the target the builder is given for the restored merged course, so the checker's CK-03 on that course and the lab merge test use it later. On Moodle 5.3 the merged course's gradebook total is 200 (section 5a, 2026-11-29) | **Confirmed** (guide, PR #61, 2026-11-16, answer A6). B8.1's points: Proposal (Owner, Issue #55, 2026-11-12). The merged total on Moodle 5.3: 200 (section 5a) |
| A7 | `full` mode never contains the protected items (PRD B1.4), so a restored B8.2 has no final project, feedback, completion criteria or badge. On this package alone **CK-07 and CK-08 are not applied** (there is no template to compare): they are reported as not applied, not as a pass and not as errors. On the restored merged course they apply, and the checklist's "0 errors" line means the merged course | **Confirmed** (guide, PR #61, 2026-11-16, answer A7) |
| A8 | Fictional theme, titles and shortname `SAMPLE-DOC-101` | **Confirmed** (guide, PR #61, 2026-11-16, answer A8) |
| A9 | No `command:` checks (the PRD reads them from "the course's check config", which B1 does not define) | Confirmed (PR #61) |
| A10 | No start dates, no H5P, URL or Label activities (B7 practice is optional) | Confirmed (guide, answer A8) for start dates, H5P and external URLs |
| A11 | Package in a `package/` subfolder so this README stays outside it | Confirmed (guide, answer A8: no package or subfolder changes) |
| A12 | **Submission format** (grading design Q6, `docs/design/grading.md` §4.3a). Online text with labelled lines `Repository: <URL>`, `Demo: <URL>` and `Report:` followed by the report text to the end. Labels are case-insensitive, one per line. A file named `report.md` or `report.txt` is the report when there is no `Report:` section. `http_ok:demo_url` reads `Demo`, `repo_clone` reads `Repository`, `word_count` reads the report. Each task body says how to label each part, and says which part a check reads only for the checks its own marking table has (the dataset test checks this per week) | Confirmed (PR #61). Written into PRD B1.3 and the new B1.5 (with the five examples and shared test vectors) by PR #87, a `/contract-change` that is open and waits for the guide; the B1 freeze is 2026-11-20. B8.4 (PR #31) must use the same format |
| A13 | **Check format** (grading design Q9, §4.3b). One B1.3 marking table per task, only §C3.5 checks, `;` between checks, `readme_sections:` a comma list matched case-insensitively against README heading text, `word_count:` a whole number | Confirmed (PR #61). Written into PRD B1.3 (check formats) by PR #87, the same pull request as A12 |
| A14 | **Moodle 4.5 for the B8.2 restore and merge tests.** Release 0 has one template, the 5.3-built one (B8.1), so these tests run on Moodle 5.3 only. Moodle 4.5: not tested; waived for Release 0 (B8.2 restore and merge tests only; see [0010](../../docs/decisions/0010-b8-2-sample-course.md) and the [register](../../docs/decisions/README.md)). C-03 returns in Release 1, when the template is rebuilt on 4.5. This extends the B8.1 deviation, which is recorded in `docs/decisions/0009-b8-1-template-course.md` (PR #95, merged) and stays B8.1 only. Recorded in the decision record and the `docs/traceability.md` row of this data set | **Confirmed** (guide, PR #61, 2026-11-16, answer A5) |

## 5. Protected items in a sections-only merge

The sections-only variant (the four weeks, as sections 4 to 7) is merged into a course made from the B8.1
template, whose sections are 1 to 3 (A1 to A4). Afterwards the final project, course feedback, completion
criteria and badge must be unchanged: same `idnumber`s, same count, criteria intact (PRD §C1.7). The expected
list, the merge-test procedure and the clean-up are B8.1's (its README §7, PR #57; the owner's sequence of
2026-11-13). It was run on Moodle 5.3 on 2026-11-29 with the temporary course of section 5a.

**Expected result after the merge (the plan; the results are in the table and section 5a).** Sections 1 to 3 are the template's,
unchanged. Sections 4 to 7 are the four B8.2 weeks, added beside them. The protected items are
unchanged. The course total is 200 (A6): a declared target, B8.1's 100 plus B8.2's 100.

| Item | Status |
|---|---|
| Studio builds the sections-only variant (FR-S-07, Release 2); how it is made in Release 0 | **By hand on the Moodle 5.3 lab, temporary**, for the B8.3 variants only (guide, [#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7221502872), 2026-11-27). Replaced by Studio's own `.mbz` in Release 2 (section 5a) |
| Protected items unchanged after the merge, on Moodle 5.3 (4.5: not tested, A14) | **PASS** on Moodle 5.3, 2026-11-29: Final project, Course feedback, course completion and badge equal before and after (section 5a) |
| Sections 4 to 7 added beside the template's sections 1 to 3, which stay unchanged (A1 to A4): the numbers do not overlap | **PASS** on Moodle 5.3, 2026-11-29 (section 5a; PRD App-C item 2) |
| Course total 200 after the merge (A6) | **PASS** on Moodle 5.3, 2026-11-29 (section 5a) |
| The target total the checker uses for the merged course (CK-03) | 200, declared independently and never derived from the activities (A6); CK-07 and CK-08 apply to the merged course (A7) |

## 5a. Temporary Release 0 baseline (hand-built on Moodle 5.3)

**Decision.** The guide, on [#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7221502872)
(2026-11-27, point 1): for Release 0, a temporary B8.2 course is built by hand on Moodle 5.3 from this
package, **for the B8.3 variants only**. The B8.2 owner builds it, and the B8.3 owner reviews it against
the package. It is fictional test data, and Studio's own `.mbz` replaces it in Release 2. It is **not** the
`.mbz` of PRD C1.7 or FR-S-06, and it is not used for anything else.

**How it was made (2026-11-29, Moodle 5.3 lab site, Akshita, Student 1).** Moodle's own screens and its
Backup and Restore pages were used, and nothing on the site was changed outside the four test courses
(14, 15, 16 and 20). **v2 (2026-11-30)** changed one setting; see "v2: marking workflow" below.
- **Course 14 (course A):** created from `package/`. It has short name `SAMPLE-DOC-101`, format Custom sections,
  completion tracking on and no end date. Sections 1 to 3 are empty and untitled, and sections 4 to 7 hold weeks 1 to 4.
  - **Each week:** a Page `Week N guide` (`wk-0N-guide`, no completion) and an Assignment `Week N task`
    (`wk-0N-task`). Each task takes online text and file submissions, is graded Point with a maximum of 25,
    has no dates, and has completion "Make a submission" only. **Use marking workflow: Yes** since v2
    (PRD B1.2 rule 4); it was No in v1.
  - **Unlock rules:** weeks 2 to 4 are restricted by "Activity completion: Week N−1 task must be marked complete".
  - **Bodies:** pasted from the rendered Markdown on GitHub. Each marking table arrived as an HTML table.
  - **Not created:** completion criteria, badge, final project, feedback or users.
- **Section `idnumber`s are not stored.** The section records in both backups have no `idnumber` field, so
  `wk-01` to `wk-04` are not in Moodle (they are optional in B1, #101). Activity `idnumber`s are stored.
- **Full backup:** of course 14 (users, role assignments, comments, user completion, logs and grade
  history off). It is restored as a new course (course 15). **PASS:** weeks 1 to 4 in sections 4 to 7, 8 activities with
  their `idnumber`s, 25 points each, the unlock rules, total 100.
- **Sections-only backup:** of course 14, holding sections 4 to 7 and their 8 activities only. General (section 0)
  and sections 1 to 3 are left out, and users and badges are off.
- **Merge:** a fresh restore of `testdata-b8-1-v1` (course 16; course 7 untouched). The sections-only file was
  merged in with "Merge the backup course into this course". **PASS, every check:**
  - Final project (`final-project`, 100 points, "Receive a grade" only) and Course feedback (`course-feedback`,
    "Submit feedback" only) are unchanged;
  - course completion is still Final project and Course feedback, ALL, with no week task added;
  - the badge `Template course badge` is still not available;
  - sections 1 to 3 are unchanged and weeks 1 to 4 are in sections 4 to 7;
  - there is one `Announcements` forum, and the total is 200.
- **Merged backup:** of course 16 (as the full backup, plus badges). It was read without restoring:
  - 8 sections and 14 activities;
  - no `users.xml`;
  - the badge present, status not available;
  - the course completion criteria refer only to the cmids of `final-project` and `course-feedback`;
  - grade maximum 200.

  The CK-08 fixture maker (#262) accepts it in `--dry-run` for `final-project` and `course-feedback` and
  refuses `wk-01-task` (no criterion).
- **First attempts, replaced:** the first full-backup download was never saved, so the backup was taken
  again. The first merged backup was taken before the merge (no weeks in it), was deleted from the laptop
  and is not used.

**v2: marking workflow (2026-11-30).** The B8.3 owner's review of course 14 (#256, 2026-11-29) found every
field matching the package except one. **Use marking workflow** was No on the four tasks, but PRD B1.2 rule 4
requires it, and CK-10 fires on a backup without it. The guide's assistant confirmed the reading on
[#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7255514005). The step was missing from the
build checklist. The fix:
- **Course 14:** marking workflow set to Yes on `wk-01-task` to `wk-04-task`, and nothing else changed. Each task
  was checked again: max 25, "Make a submission" only, ID numbers unchanged.
- **Full backup v2:** of course 14, with users off.
- **Merge v2:** a new sections-only backup of course 14 was merged into a **new** restore of `testdata-b8-1-v1`
  (**course 20**). Courses 15, 16 and 7 were not touched. **PASS, every check:**
  - the four week tasks have marking workflow Yes;
  - Final project (marking workflow Yes) and Course feedback are unchanged;
  - course completion is only those two, ALL;
  - the badge is not available;
  - there is one Announcements forum, and the total is 200.
- **Merged backup v2:** of course 20, with users off and badges on.
- **Read without restoring:**
  - in both v2 files, `markingworkflow` is 1 on the four week tasks, and there is no `users.xml`;
  - the merged v2 file has 14 activities, and its completion criteria refer only to `final-project` and
    `course-feedback`; the badge is not available and the grade maximum is 200.
- **Sections-only v2: not kept.** It was taken with "Include enrolled users" left on, so it held the builder's
  own user record. It was deleted from the laptop and from course 14's backup area, and it was not handed over.
  The merged v2 file was taken with users off and holds no user data.
- **v1 is replaced.** The v1 files below were handed over on 2026-11-29. They are kept only as a record, and the
  B8.3 variants must not use them.
- **The v2 full backup was not restored as a new course.** Course 15 is the restore check of v1. v2 differs
  from v1 only in the four marking-workflow settings.

| File | What it is | Size (bytes) | SHA-256 |
|---|---|---|---|
| `b8-2-sample-course.temporary.v3.mbz` | **Current** temporary B8.2 baseline, v3 (restored and backed up again on 15 December 2026) | 15,158 | `67a2783bfad785b0f61cafbff40f11c6ade33be5f86479bc5a30bb288a40fe8e` |
| `b8-2-merged-with-b8-1.temporary.v3.mbz` | **Current** merged B8.2 + B8.1 baseline, v3, for CK-07 and CK-08 | 24,223 | `e54dd575652d3c5a2b8be30171f24ac94a9f64e46e5ba5fa2f82c1b3905cd88d` |
| `b8-2-sample-course.temporary.v2.mbz` | v2, replaced by v3 (full course, course 14) | 15,034 | `ac3a4adc0e8c2b389463bb8cff99c83fccf17ee780db5ce0067ab662de9487f0` |
| `b8-2-merged-with-b8-1.temporary.v2.mbz` | v2 merged, replaced by v3 (course 20) | 25,559 | `3a03ffaf272f4d39ca0c17b53a9426ef084462d16e5ac806b84653b7fc3bccb3` |
| `b8-2-sample-course.temporary.mbz` | v1, replaced (marking workflow off) | 14,980 | `1e9e840461b661c9c0035c0cd72365b520e435c7f60393fb0bffc34e3adabfd9` |
| `b8-2-sections-only.temporary.mbz` | v1 sections-only, the file merged into course 16; replaced | 13,823 | `619997e6a90cc6d4f0623b0ca7a93cc5dce7a0dccd6b92bb110dda6a0e579687` |
| `b8-2-merged-with-b8-1.temporary.mbz` | v1 merged (course 16), replaced (marking workflow off) | 23,931 | `8da093862398566a4b239c640d3013908c35bddeda330995a5b6626a1b8b449f` |

**v3 variants** (release `testdata-b8-3-v3`; built from the v3 baselines):

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `ck-01-unreachable-by-past-date.mbz` | 16,467 | `3194c21520e45fce9d720cb236e5f3ba416e2ddc58051e83add6080a1acd293e` |
| `ck-04-unlock-missing-activity.mbz` | 14,904 | `0595ff8f0a754fab3120532e3368b1992963e3df24184eb09a32ea4df848ca1e` |
| `ck-05-circular-unlock.mbz` | 16,235 | `63e08d2d1dae805379e6a50ec65e46f2a5b625cded32d9404911769ee84f528e` |
| `ck-06-duplicate-idnumber.synthetic.mbz` | 14,796 | `05c680916f283e9167159893922596ee80f1583e6f36ff91500442ef071132fe` |
| `ck-06-invalid-idnumber.mbz` | 16,372 | `f491992459aca04558aed478ddc2f2ee49aac6fa06a69f882a3c62c3333e6fe7` |
| `ck-07-protected-item-changed.mbz` | 23,830 | `21851770b4abe0e8d6b5e4f16dd2e166b06e7c9e0a44f931bd4a7d3896358f06` |
| `ck-08-completion-criteria-missing-item.synthetic.mbz` | 23,622 | `eccd23b38a5348f315a8aee82a565b075f78cd73bdc26f71670c57075c9563a1` |
| `ck-10-no-marking-workflow.mbz` | 16,570 | `41d2a43218f8289d71b1856855f2fab128c6d52f4961d032f4c63c13351346cf` |
| `ck-11-graded-practice-h5p.mbz` | 1,256,021 | `da95728a701c8af295443db8a59af94adaec6198c10e385c9cf21a418827ba64` |
| `ck-13-unlock-without-completion.mbz` | 14,730 | `641c0f1dffeb8329236626cd8c3a9040634c590bbbc381ac07ff208c44ffacff` |

**Where the files are.** None is committed (`*.mbz` is ignored). The v1 files were handed to the B8.3 owner on
[#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7252039773) (2026-11-29), and the two v2
files on [#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7272081726) (2026-11-30). Only
the v2 files are for the release `testdata-b8-3-v1` (guide, #256 point 3). Like the B8.1 file, they carry the
private lab address and nothing else about the lab. The address is not written anywhere in the repository.

**v3 (15 to 18 December 2026).** The two v3 baselines and ten variants (below) are published unedited as the release
`testdata-b8-3-v3` (the guide, [#112](https://github.com/narenccode/learnops/issues/112), 23 November 2026, item 4: backups are
release assets, never committed; every backup holds the site address and no setting removes it). Sizes and SHA-256 of each
file are in the release notes (`SHA256SUMS.txt`). Checked on 17 December 2026: no `users.xml`, no names or e-mail addresses,
and the only password text is Moodle's null marker. Known: hand edits lost the marking-table comment markers (one line in
decision 0019 and in the grading design); in the CK-04 and CK-11 variants the editor moved table header rows from `<thead>`
into `<tbody>` (visible text identical, the checker reads both). The merged baseline's "Sample task" assignment is the
B8.1 template's.

**Not done or not verified.**
- **v2 approved:** the guide approved the two v2 files as the temporary clean baseline for the B8.3 variants
  ([#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7283924722), 2026-11-30). Both are
  published in the release `testdata-b8-3-v1` (2026-11-30). GitHub's SHA-256 digests of the two assets equal
  the values in the table above.
- **v3 not approved by the guide as the baseline.** The approval above (#256, 30 November 2026) is for v2. No
  comment on #256 or #112 approves v3 as the baseline; the v3 files are the current ones by the B8.3 owner's decision,
  to be confirmed by the guide.
- **CK-10 and the template's `tpl-sample-task`: settled.** Its marking workflow is off, but its grade type is
  None. The guide (same comment) defined "graded" as grade type Point or Scale, so CK-10 does not apply to it,
  and the merged baseline gives no CK-10 finding from the template. The definition is written into the PRD and
  the checker design by the B8.3 owner, not here. The template and course 7 are not changed.
- Role tests and the 15-minute loading time are not run.
- Moodle 4.5 is out of scope (decision 0017).
- The checker does not exist yet (Release 1).
- Screenshots and notes stay local and are not committed.

**Clean-up.** Courses 14, 15, 16 and 20 stay on the lab site until the B8.3 owner has finished the variants.
Then they are deleted one by one, each id checked first. Course 7 stays.

**Undo.** Delete the four courses as above and remove the files from the B8.3 release. No file in the
repository depends on them.

## 6. What is verified

| Check | Status |
|---|---|
| Shared validator (`libs/contracts`): schema, unique and non-protected `idnumber`s, body files exist | Passes (test `test_the_shared_validator_accepts_the_package`) |
| Rules the validator lists as not checked: one Page and one Assignment per week, unlock chain, points total, marking tables and check names, weeks numbered 4 to 7 after the template's last section (3) and no collision with the protected section (3) | Passes in the dataset test only; the shared rules do not exist yet |
| Each task body explains the submission format (A12) | Passes in the dataset test (`test_task_explains_the_confirmed_submission_format`) |
| `.mbz` built from this package (FR-S-06) | PENDING: Studio, Release 2. A temporary hand-built `.mbz` exists for B8.3 only (section 5a) |
| Restored on fresh Moodle 5.3; Moodle 4.5: not tested (A14) | **PASS** for the temporary hand-built `.mbz`, 2026-11-29 (section 5a). Studio's `.mbz`: PENDING, Release 2 |
| Checker reports 0 errors on the restored **merged** course (PRD §C1.7, §C2.7; A7); on this package alone CK-07 and CK-08 are not applied | PENDING: checker, Release 1, and the lab |
| Role tests on the restored course; loading time ≤ 15 minutes | PENDING MOODLE LAB |

## 7. Source and licence

Fictional, original content written for LearnOps, with no real learner data, real course content or third-party
material (PRD C-07). The bodies hold no links (a dataset choice, not a PRD rule). Licence: **Apache-2.0**, the same
as the repository (PRD C-11, root `LICENSE`), confirmed by the guide on PR #61. No consent is needed. The entry in
`testdata/README.md` points here.

## 8. Run and undo

Run: `python -m pytest libs/contracts/tests/test_b8_2_dataset.py -q`.
Undo: delete `testdata/b8-2-sample-course/`, `libs/contracts/tests/test_b8_2_dataset.py`, the B8.2
section of `testdata/README.md`, the B8.2 section of `docs/traceability.md` and the decision record. No code or other data
set depends on them yet. B8.4 will retarget to these marking tables (PR #31, open item O1).
