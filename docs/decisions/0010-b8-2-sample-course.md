# B8.2 sample course: the guide's decisions of 2026-11-16 (PR #61)

**Status:** decided by the guide on PR #61 (2026-11-16, answers A2 to A8). **Number:** 0010, the next free number when `main` was merged into this branch (2026-11-16): `main` has 0004 and 0009 (#95), and open pull requests claim 0001 to 0003, 0005 to 0007. It is taken again at merge if another record has merged first.

- **A5, the deviation (C-03).** The B8.2 restore and merge tests run on Moodle 5.3 only in Release 0. Moodle 4.5: not tested; waived by the guide for Release 0 (extended to the B8.2 restore and merge tests, decided 2026-11-16 as A5 on PR #61; scope B8.2 restore and merge tests only). Reason: the only template for Release 0 is the 5.3-built one. C-03 returns in Release 1, when the template is rebuilt on 4.5. This extends the B8.1 deviation recorded in `docs/decisions/0009-b8-1-template-course.md` (PR #95), which stays B8.1 only.
- **Also decided.** A2: section 3 is the protected section and B8.2 uses sections 4 to 7. A6: B8.2 alone declares 100; the restored merged course declares 200, supplied to the builder and never derived from the activities. A7: CK-07 and CK-08 are not applied on the package alone (not a pass) and apply on the restored merged course. A8: theme, titles, shortname `SAMPLE-DOC-101`, the 25-point split, no start dates, H5P or external URLs and no package or subfolder change are confirmed. Release 0 test data needs no design document: its README (`testdata/b8-2-sample-course/README.md`, section 4) and this record are the record.

## Temporary Release 0 baseline (guide, #256, 2026-11-27)

**Decided by the guide** on [#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7221502872), point 1. B8.2 is a package, and its `.mbz` normally comes from Studio in Release 2. So for Release 0, a temporary B8.2 course is built **by hand** on Moodle 5.3 from the package, together with its sections-only backup, which is merged into the B8.1 template. It is made **for the B8.3 variants only**. The B8.2 owner builds it, and the B8.3 owner reviews it against the package. It is fictional test data, and Studio's own `.mbz` replaces it in Release 2. This answers the B8.2 README row "how it is made in Release 0".

**Done on 2026-11-29** by the B8.2 owner (Akshita, Student 1) on the Moodle 5.3 lab site:
- **Course 14:** built from the package.
- **Full backup:** restored as course 15. **PASS.**
- **Sections-only backup:** merged into a fresh restore of `testdata-b8-1-v1` (course 16). **PASS:** the protected items are unchanged, there is one Announcements forum, and the total is 200.
- **Merged backup:** taken of course 16.

The method, the checks, the three files with their sizes and SHA-256, what was not verified, the clean-up and the undo are in the B8.2 README, section 5a. The files are not committed; they go into the B8.3 release `testdata-b8-3-v1` (guide, #256 point 3). Decision 0014 points here.

**v2 on 2026-11-30.** The B8.3 owner's review found **marking workflow off** on the four tasks, but PRD B1.2 rule 4 requires it (confirmed by the guide's assistant, [#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7255514005)). It was switched on in course 14, and the full and merged backups were taken again. The merge went into a new restore of the template, course 20. The v2 files **replace** the v1 files for the B8.3 variants. The sections-only v2 file was not kept, because it was taken with users on. The details and both sets of SHA-256 are in the B8.2 README, section 5a. **The guide approved the v2 files as the temporary clean baseline** ([#256](https://github.com/narenccode/learnops/issues/256#issuecomment-7283924722), 2026-11-30). In the same comment he settled that CK-10 does not apply to the template's ungraded `tpl-sample-task`. Both v2 files are in the release `testdata-b8-3-v1`.
