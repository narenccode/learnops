# Grading assistant (`modules/grading`)

Module 3, PRD C3, Release 4. Design: `docs/design/grading.md` (Approved).

**Status: part of FR-G-01.** The submission-content reader and the `grading fetch` command (read-only:
`--dry-run` and `--check`) exist. There is no web page, worker or database yet, so nothing is stored.

## Submission content (PRD B1.5)

```python
from grading.submission_content import NotDefinedInV1, read_submission_content

content = read_submission_content(onlinetext, "html", {"report.md": text})
content.repository.value   # or content.repository.error: "field_missing" / "field_repeated"
content.report.words       # the report's word count (B1.3 word_count)
```

It passes every case of `contracts/test-vectors/submission.v1.json`. Online text from Moodle 5.3 is
editor HTML: each `<p>` and `<br>` ends a line, and a no-break space counts as a space.

**Refused, not guessed.** B1.5 leaves some input "not defined in v1". The reader raises
`NotDefinedInV1` with a `reason` for any HTML element other than `<p>` and `<br>`, any character
reference (such as `&amp;`, which the Moodle editor writes for `&`), and a no-break space in a report
file. The caller shows "grade this submission in Moodle". **Known limitation:** a report that
contains `&`, `<` or `>` is refused until B1.5 defines character references.

Labels are matched in ASCII only, ignoring case: a look-alike letter (such as the long s in
`Repoſitory:`) is not a label. A raw newline inside an HTML paragraph ends a line here, although the
editor would show it inside one; B1.5 leaves line endings open.

## `grading fetch` (FR-G-01, read-only)

```text
cd modules/grading
PYTHONPATH=../../libs python -m grading fetch --site moodle53 --course-shortname <name> --dry-run
PYTHONPATH=../../libs python -m grading fetch --site moodle53 --course-shortname <name> --check
```

Settings come from the environment (`MOODLE53_URL`, `MOODLE53_WS_TOKEN`; see `libs/moodle_ws`). `--config
<file.yaml>` takes the keys `site`, `course-shortname`, `dry-run` and `check`; the command line wins
(decision 0020).

- `--dry-run` reads Moodle (the course, its assignments, the submissions of the assignments to grade) and
  lists, per assignment, whether it would be graded and why not; per submission, whether it was submitted
  and which of the repository, demo and report were found, or the reason code. Exit 0, or 2 on an error.
- `--check` tests that Moodle answers: exit 0 if OK, 1 if the course is not found, 2 on an error.
- **A normal run is refused (exit 2) before Moodle is contacted:** fetched submissions cannot be stored
  until the grading database exists (design §13 row 13).
- The output holds counts, ids, statuses and reason codes only: never submission text, links, names or
  the token. Control characters in Moodle's names are replaced, and so is any character the output
  cannot encode (for example an arrow on Windows when the output is redirected to a file).

**Rules:** a team-submission assignment, one that is not graded in points (a Scale assignment is graded
in Moodle; guide, 7 Dec 2026), one whose description Moodle does not show yet, and one with marking
workflow off are skipped, with the reason. Only submitted work is graded, and only in a marking state a
draft can be written over (the guarded write's own states): a submission already ready for release or
released is listed with its state, not graded, and not counted "to grade" (B4 R3). A mentor's own
unreleased grade (B4 R16) is not in Moodle's submissions answer, so only the write can refuse that.

**Not done yet:** the marking table (Moodle sends it as HTML; the shared parser reads the Markdown form
only, and the HTML form is to be agreed with Course Studio), the report file download, suspended
learners (Moodle leaves their rows out; lab check 11), and storing. **Not run against a Moodle site.**

**Undo:** nothing is stored or sent, so there is nothing to undo.

## Tests

```text
pytest -q modules/grading/tests
```

## Configuration and undo

The reader has no settings. Nothing in this module stores or sends anything yet.
