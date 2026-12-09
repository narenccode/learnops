# Grading assistant (`modules/grading`)

Module 3, PRD C3, Release 4. Design: `docs/design/grading.md` (Approved).

**Status: one piece of FR-G-01.** Only the submission-content reader exists. There is no command,
web page, worker or database yet, and nothing here contacts Moodle.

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

## Tests

```text
pytest -q modules/grading/tests
```

## Configuration and undo

No settings, and nothing is stored or sent, so there is nothing to undo.
