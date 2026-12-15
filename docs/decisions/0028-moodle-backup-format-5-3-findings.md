# Moodle backup format for page, assign, url and label: findings on Moodle 5.3

**Date:** 2026-12-12
**Status:** findings recorded by the Studio owner. **Moodle 5.3 only.** The guide answered on 14 December 2026 ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7695389300)) that the generator writes the 5.3 format and that there is no 4.5 half (decision 0017); see "What this does not cover".
**Owner:** Student 1 (Course Studio)
**Requirement:** PRD FR-S-06, FR-S-07, C1.5; Studio design section 12 item 2
**Contracts touched:** none
**Numbering:** 0028, the next free number when this was written (`main`'s highest is 0027). It is taken again at merge if another record has merged first.

## How the file was made

On the Moodle 5.3 lab site (the backup says release `5.3+ (Build: 20261030)`, version 2026100500.08, backup version 2026100500), a new course was made by hand with test data only:

- course full name `Studio backup study`, short name and ID number `studio-study`, topics format, completion tracking on;
- in section 1, four activities:
  - a **Page** `Week 1 guide`, ID number `wk01-guide`, one paragraph with a bold word and a link, completion "Add requirements: view the activity";
  - an **Assignment** `Week 1 task`, ID number `wk01-task`, point grade with maximum 100, **marking workflow on**, completion "receive a grade" and "make a submission", access restriction "Date from 19 December 2026";
  - a **URL** `Reference link` to `https://example.com/test` (its ID number was left empty by mistake; nothing below depends on it);
  - a **Label** `Week 1 notes`.
- a course backup with **only "Include activities and resources" ticked** (no users, role assignments, blocks, filters, comments, badges, calendar events, completion information, groups or competencies), saved as `studio-study-5.3.mbz`.

The file is **not in the repository**. It has the lab server's address inside, and the findings below are all the repository needs. SHA-256 of the file, so the findings can be tied to it: `aecf53a7d1d8c5af187f211a57800b6a78e606b5ea9ea3b8711fffe938b6061d`. It was unpacked in a scratch folder outside the repository and read file by file.

## Findings

### The container

- The `.mbz` is a **gzip-compressed tar file** (first bytes `1f 8b`; Python's `zipfile` refuses it, `tarfile` reads it), not a zip. A zip library cannot read or write it.
- It holds 13 folders and 60 files. The first entry is `.ARCHIVE_INDEX`, a text file: a first line `Moodle archive file index. Count: 72`, then one line per entry, `<path> <TAB> d|f <TAB> <size> <TAB> <time or ?>`. The last entry is `moodle_backup.log`, empty. Whether a restore needs `.ARCHIVE_INDEX` was not tested.
- File and folder names inside the archive carry the source site's ids (`activities/page_288`, `sections/section_220`). Moodle gives new ids on restore.

### Files that are always present

These are written even when empty. A generator that leaves one out has not been shown to restore:

`moodle_backup.xml`, `completion.xml`, `files.xml`, `grade_history.xml`, `gradebook.xml`, `groups.xml`, `outcomes.xml`, `questions.xml`, `roles.xml`, `scales.xml`; in `course/`: `course.xml`, `enrolments.xml`, `roles.xml`, `inforef.xml`, `completiondefaults.xml`, `contentbank.xml`; one `sections/section_<id>/` folder per section with `section.xml` and `inforef.xml`; one `activities/<module>_<id>/` folder per activity.

Each activity folder holds `module.xml`, `<module>.xml`, `grades.xml`, `grade_history.xml`, `roles.xml`, `inforef.xml`, and for `assign` and `forum` also `grading.xml`.

### `moodle_backup.xml` (the index)

- `<information>` has the file name, `moodle_version`, `moodle_release`, `backup_version`, `backup_release`, `backup_date` (Unix seconds), `original_wwwroot`, `original_course_id`, `original_course_format`, `original_course_fullname`, `original_course_shortname`, the original start and end dates, and the original context ids.
- `<contents>` lists each activity (`moduleid`, `sectionid`, `modulename`, `title`, `directory`, `insubsection`), each section (`sectionid`, `title`, `directory`) and the course. **A section's `title` here is its name when it has one, and its number as text (`0`, `1`, ...) only when it is unnamed.** The backup in this study had only unnamed sections, so it showed the number only; the B8.1 and B8.2 backups from Moodle 5.3 show the name for named sections (found by Shraddha when she reviewed this record). Whether `section.xml`'s `name` carries the same name is expected, and is to be checked on a backup with a named section.
- `<settings>` lists the root settings (`users`, `anonymize`, `role_assignments`, `activities`, `blocks`, `files`, `filters`, `comments`, `badges`, `calendarevents`, `userscompletion`, `logs`, `grade_histories`, `groups`, `competencies`, `customfield`, `contentbankcontent`, `xapistate`, `legacyfiles`), then for each section `section_<id>_included` and `section_<id>_userinfo`, and for each activity `<module>_<id>_included` and `<module>_<id>_userinfo`.

### `module.xml` (every activity)

Elements, in this order: `modulename`, `sectionid`, `sectionnumber`, `idnumber`, `added`, `score`, `indent`, `visible`, `visibleoncoursepage`, `visibleold`, `groupmode`, `groupingid`, `completion`, `completiongradeitemnumber`, `completionpassgrade`, `completionview`, `completionexpected`, `availability`, `showdescription`, `downloadcontent`, `lang`, `enableaitools`, `enabledaiactions`, `tags`. Empty values are written `$@NULL@$` where the database value is null.

| Setting made in the form | Where it is stored | Value seen |
|---|---|---|
| **ID number** | `module.xml` `<idnumber>` (assign: also `<idnumber>` of its grade item in `grades.xml`) | `wk01-guide`, `wk01-task`; empty for url and label |
| Completion tracking | `module.xml` `<completion>` | `2` for Page and Assignment (add requirements), `0` for URL and Label. Only 0 and 2 were seen |
| "View the activity" | `<completionview>` | `1` on the Page, `0` on the Assignment |
| "Receive a grade" | `<completiongradeitemnumber>` | `0` on the Assignment, `$@NULL@$` on the others |
| "Make a submission" | `assign.xml` `<completionsubmit>` | `1` |
| Access restriction | `module.xml` `<availability>`, JSON | `{"op":"&","c":[{"type":"date","d":">=","t":1797618600,"nodeUID":1797055969374}],"showc":[true]}` |
| Show description on course page | `<showdescription>` | `1` on the Label, `0` on the others |

`<downloadcontent>` is `1` for every activity. `<visible>`, `<visibleoncoursepage>` and `<visibleold>` are `1`. `<availability>` is `$@NULL@$` when there is no restriction. The JSON has a `nodeUID` field in this 5.3 file; whether a restore needs it is not known.

### Activity files

- **Page** (`page.xml`): `name`, `intro` (empty), `introformat`, `content` (the HTML, escaped as `&lt;p&gt;...`), `contentformat`, `legacyfiles`, `legacyfileslast`, `display` (`5`), `displayoptions` (a PHP-serialised string), `revision` (`1`), `timemodified`. A bold word is `<strong>`.
- **Assignment** (`assign.xml`): `name`, `intro` (escaped HTML, a line break is `<br>`), `introformat`, `alwaysshowdescription`, `submissiondrafts`, the notification flags, `duedate`, `cutoffdate`, `gradingduedate` (seven days after the due date, set by Moodle), `allowsubmissionsfromdate`, **`grade` (`100`)**, `completionsubmit`, the team and blind-marking flags, `attemptreopenmethod`, `maxattempts`, **`markingworkflow` (`1`)**, `markingallocation`, `markercount` and the rest, then empty `userflags`, `allocatedmarkers`, `submissions`, `grades` and `marks`, then `plugin_configs` (one `plugin_config` per submission and feedback plugin setting) and `overrides`. Online text was off and file submission on, which are the defaults of this site.
- **Assignment gradebook** (`grades.xml`): one `grade_item` with `itemname`, `itemtype` `mod`, `itemmodule` `assign`, `iteminstance`, `itemnumber` `0`, `idnumber` (the ID number), `gradetype` `1`, **`grademax` `100.00000`**, `grademin`, `gradepass`, the weight factors and `categoryid` of the course's grade category. `grading.xml` has one empty `submissions` area.
- **URL** (`url.xml`): `name`, `intro`, `externalurl`, `display` (`0`), `displayoptions`, `parameters` (`a:0:{}`).
- **Label** (`label.xml`): `name` (Moodle takes it from the text), `intro` (the text as escaped HTML), `introformat`. A Label has no ID number field.
- Page, URL and Label `grades.xml` hold an empty `grade_items`.

### Sections and the course

- `section.xml`: `number`, `name` (`$@NULL@$` when unnamed), `summary`, `summaryformat`, **`sequence`** (the activity ids in order, `288,289,290,291`, empty for an empty section), `visible`, `availabilityjson`, `component`, `itemid`, `timemodified`. **There is no `idnumber` for a section.** The lesson slug of the package (B1) has no place in a Moodle section, so Studio has to keep it itself.
- Section 0 holds the Announcements forum (`forum_287`), as decision 0009 found. A new course also has empty sections 2 to 4.
- `course/course.xml`: names, `idnumber`, `format`, dates, `enablecompletion` (`1`), `showcompletionconditions`, the category, and `courseformatoptions`.
- `gradebook.xml`: one course grade category (aggregation `13`, `fullname` `?`) and one `course` grade item with `grademax` 100, `grade_settings` with `minmaxtouse`.
- `completion.xml` is an empty `course_completion`: this course has no course completion criteria.
- `course/enrolments.xml` lists the course's three enrolment methods (manual enabled, guest and self disabled) with no enrolled users. `roles.xml` holds only the student role definition and `course/roles.xml` has no assignments, since users were left out.

### Dates

Dates are Unix seconds on the server's clock. `1797013800` is 12 December 2026 00:00 on this lab server and `2026-12-11T18:30:00Z`, so the lab server's time zone is UTC+5:30. The generator has to say which zone its dates are in. The generator must not assume the lab's zone.

## What the generator must do (rules from these findings)

1. Write a gzip tar archive, with `.ARCHIVE_INDEX` first and the index count equal to the number of other entries. Whether the index is required is open.
2. Write every always-present file above, empty ones included.
3. Take the ID number of each activity from the package's `idnumber` and write it both in `module.xml` and in the assignment's grade item.
4. Write the marking workflow as `markingworkflow` `1` on every task assignment (B1.2 rule 4).
5. Write the access restriction as the `availability` JSON, and a section's activity order as `sequence`. In `moodle_backup.xml`, write a section's name as its `title` when it has one, and its number only when it is unnamed.
6. Never write section 0's forum in `sections-only` mode (decision 0009, finding 1).
7. Never write completion criteria, badges or protected activities (B1.4); this course had none, so the findings show only how they look when empty.

## What this does not cover

- **Moodle 4.5.** Not covered, and no longer needed. Module rule 3 used to say the generator writes the 4.5 format, and this record was to be followed by a 4.5 reading. The guide answered on 14 December 2026 ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7695389300)) that the generator writes the 5.3 format, because LearnOps supports Moodle 5.3 only (decision 0017), and rule 3 is changed to match. The differences this record planned to look for are not pursued.
- **Restore of a file the generator wrote.** Nothing here was written by Studio; this is only what Moodle writes. The first real test is the harness's restore of a generated file.
- **Other settings:** `manual` completion (value `1`), grade by scale, a grade category other than the default, a Page with an image or file, a restriction other than a date, an activity with `completionexpected`, and `h5pactivity` (not generated in Release 2).

## Effect on other documents

- Studio design section 12 item 2: partly closed, with a pointer here.
- No contract changes. No code changes.
