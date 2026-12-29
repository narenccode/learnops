# H5P

Shared Python library that writes B7 practice items as `.h5p` files, so that Course Studio
(FR-S-12) and the video pipeline (FR-V-14) use one writer per content type and neither copies the
other's code (EXT-09).

## Requirements

- FR-V-14 (part): the question-set writer. No module calls it yet.
- B7 (`contracts/h5p-practice.v1.md`): pinned library versions; practice is never graded.
- Guide's yes and go: issue #112, comment 8173691427 (29 December 2026).

## Use

```python
from h5p import Question, QuestionSet, write_question_set

data = write_question_set(
    QuestionSet(
        title="Check: Setup",
        questions=(Question(text="What is 2 + 3?", correct="5", distractors=("4", "6")),),
    )
)
```

All input is plain text. The library escapes it, so model text is never read as HTML. In titles the
characters `<` and `>` are removed. Studio adds its drag-and-drop and branching writers beside
`question_set.py`, using `package.py` for the versions, the escaping and the zip layout.

## Install, configure, run, check, undo

**Install.** Nothing beyond the root `requirements.txt` (Pydantic).

**Configure.** Nothing; the library reads no environment variable.

**Run.** It is a library with no command. Import it with `libs` on the path (`PYTHONPATH=libs`).

**Check.** `python -m pytest -q libs/h5p`

**Undo.** It returns bytes and writes no file. In Moodle, delete the activity the file was added to.
Set that activity's grade type to **None**: Moodle gives a new H5P activity a grade otherwise.

## What was checked in the lab

29 December 2026, lab Moodle 5.3, made-up questions: a hand-made file with this layout
(`H5P.QuestionSet` 1.21, `H5P.MultiChoice` 1.16, no library folders) was accepted by an H5P
activity, both questions loaded, and the correct answer scored 1/1 in the student view. The point
release of Moodle was not recorded. The same day a file written by this library was accepted too: tags typed as
text (`<b>`, `<p> & <u>`) were shown as written and not as formatting, the explanation appeared
under the correct answer, and it scored 1/1.
