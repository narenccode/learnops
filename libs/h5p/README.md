# H5P

Shared Python library that writes B7 practice items as `.h5p` files, so that Course Studio
(FR-S-12) and the video pipeline (FR-V-14) use one writer per content type and neither copies the
other's code (EXT-09).

## Requirements

- FR-V-14 (part): the question-set writer. No module calls it yet.
- FR-S-12 (part, slice 5): the drag-and-drop writer. No module calls it yet, and **no file it wrote has been loaded on a Moodle site** (see "What was checked in the lab").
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
characters `<` and `>` are removed, and a title or question with nothing else in it is refused. Studio adds its writers beside `question_set.py`, using `package.py` for the versions, the escaping and the zip layout.

**Drag and drop (FR-S-12, slice 5).** `write_drag_and_drop(DragAndDropSet(...))` returns the bytes of one `.h5p` file: an
`H5P.QuestionSet` whose questions are `H5P.DragQuestion` exercises. An exercise is a `Matching` (two to eight `Pair`s of
item and target) or an `Ordering` (three to eight steps; there is no ordering type in H5P, so the steps go on drop zones
labelled Step 1 to Step n). Text limits are the model task's (120, 160 and 300 characters). The items are laid out in a
fixed shuffled order, never the answer order; the same input gives the same bytes. Branching scenarios are a later slice.

## Moodle site prerequisite

A file written here carries no H5P libraries, so the Moodle site must have them installed:

| Library | Version | Where the version comes from |
|---|---|---|
| `H5P.QuestionSet` | 1.21 | Pinned by B7 (1.21.14) |
| `H5P.MultiChoice` | 1.16 | **Not in B7.** It is the library a question set holds its questions in. A prerequisite of this library, checked in the lab on 29 December 2026 |
| `H5P.DragQuestion` | 1.15 | Pinned by B7 (1.15.37). For the drag-and-drop writer only |
| `H5P.AdvancedText` 1.1, `FontAwesome` 4.5, `H5P.JoubelUI` 1.3, `H5P.FontIcons` 1.0, `H5P.Transition` 1.0, `H5P.Components` 1.0, `jQuery.ui` 1.10, `H5P.Question` 1.5 | as listed | **Not in B7.** What a DragQuestion file made on the lab Moodle 5.3 lists as its own dependencies (downloaded versions 1.1.14, 4.5.4, 1.3.45, 1.0.6, 1.0.4, 1.0.102, 1.10.22 and 1.5.57). For the drag-and-drop writer only |

**Check a site**, before first use and again after its H5P content types are updated:

1. As administrator, open **Site administration > H5P > Manage H5P content types** and confirm
   that both libraries are listed at these versions.
2. In a test course, add an H5P activity (grade type **None**) with a file written by this library,
   and answer one question.

If either step fails, do not hand out the files. The version in `package.py` changes only together
with this table, the test and a new run of these two steps. A site that has only a newer
`H5P.MultiChoice` has not been tried. Lab Moodle 5.3, 29 December 2026: step 1 showed Question Set
1.21.14 and Multiple Choice 1.16.27, and step 2 passed.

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

**Drag and drop, 2027 (FR-S-12 slice 5), from files made by hand.** Nagashree made a matching and an ordering `H5P.DragQuestion`
(1.15.37) on the lab Moodle 5.3 with made-up content, and a file with both inside an `H5P.QuestionSet` played. The writer
copies those files' structure: a test checks that every key of an exercise, an element and a drop zone is the one of the lab
files. **Not verified:** that a file written by `write_drag_and_drop` is accepted, that matching and ordering exercises load
and score, that tags typed as text are shown as written, that the layout (an estimate of how text wraps, in em) fits the
canvas, and that the instruction shown as the exercise's title reads well. Do these on the site before anything hands the
files out (design 15.6); steps 1 and 2 above apply.
