# Timed grading protocol (PRD G-4, acceptance A2; design §11.2, Q46)

**Status: PROVISIONAL, NOT RUN.** This is the procedure for the grading-time study. The definitions come from design §11.2 (Q46, the guide's
pilot definitions, issue #186, 23 Nov 2026) and are settled when the design is approved. The number of submissions, who times them and how the
assisted start is recorded were answered by the guide on 23 December 2026 ([guide, #112, 23 Dec 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7990318362);
decision 0034). Points marked **(proposed)** are this protocol's choices, not decisions. No session has been timed. Owner: Module 3 (Grading). Test data only: the B8.4 synthetic submissions, no real learner.

**The question.** Is the median time to grade a submission with the grading assistant at least 50 % below the median time without it (PRD G-4)?

## 1. What is compared

| | Manual | Assisted |
|---|---|---|
| Where | Moodle, the grader's own page | the review view of the grading assistant |
| Starts | the mentor opens the submission in Moodle | the mentor opens the submission in the review view |
| Ends | the mentor saves the grade and the feedback | the last approve or edit event on that submission |
| Not counted | pauses of more than 3 minutes between actions (counted and reported) | the same; and the assistant's own job time, reported on its own |

Both times are for the **same submissions**. The assistant's drafts are made **before** the session, so the mentor's assisted time does not
include waiting for the model.

## 2. Before the first session (owner)

1. **Fix the subset.** Choose the B8.4 submissions to time and write their ids down before any session. **Ten, spread over
   the four kinds in the set (strong, partial, weak, incorrect)**, all from the set that has mentor reference grades: acceptable for a pilot (guide,
   23 Dec). A larger number is the owner's choice if time allows. The report states the number and the spread; the gate judges whether the evidence
   is enough for G-4.
2. **Draft them.** Run the drafts for all of them on the lab, with whatever model the study uses, and check that each shows in the review view.
   Record the model and the date. No grade is released: the assistant only writes drafts for review.
3. **Plan the order (counterbalancing).** Within each kind, sort the ids and alternate: the first is manual first, the second assisted
   first, the third manual first, and so on. Write the plan down **before session 1** as a short table in the study record (submission id and the mode to do
   first); it is not a column of the sheet. This is the **assigned order**. The sheet records what was done: the actual order comes from the `start` times (section 4), and section 5 compares the two. The two orders
   must differ by at most one submission.
4. **Choose the mentors and the sittings.** Session 1 and session 2 are two separate sittings. **(proposed)** The second is on another day, or by a
   second mentor, and the submissions are shuffled, so the mentor does not remember them. Record who is mentor-01, mentor-02 as labels only.
5. **Do not show the mentor the reference grades or the drafts in manual mode.** For a submission graded manually first, the mentor must not
   have seen its draft; for one graded assisted first, the draft is the first thing seen.
6. **Check the tooling:** a clock the mentor can read, the recording sheet open, and the assistant running. Test data only, on the lab.

## 3. During a session (mentor)

For each submission, in the planned order:

1. Read the next line of the plan: submission id and mode.
2. **Write the start time** (to the second) at the moment you open the submission, and do nothing else with it before that.
3. Grade it. In manual mode, open the submission in Moodle and save the grade and the feedback. In assisted mode, work in the review view and approve
   or edit the draft. Nothing the assistant does is released to learners.
4. **Idle gaps.** If you stop for more than 3 minutes (a call, a break, looking something up elsewhere), write down when the gap began and ended.
   Gaps of less than 3 minutes are working time. Count each long gap and add up its seconds.
5. **Write the end time** at the moment you save (manual) or make the last approve or edit (assisted).
6. Do not talk about the draft or the grade with anyone until the sheet row is filled.

### If an attempt goes wrong: invalid attempts and reruns

Every attempt that was started stays in the study record. **Nothing is deleted, and nothing is left out of the sheet.**

1. **Write the row anyway,** with the start and the time it stopped, and mark it `invalid` with a `reason` and who authorised it (section 4).
2. **Objective reasons only (proposed).** An attempt is invalid only when: the page or the tool failed so the mentor could not go on; the model's
   draft was missing in an assisted attempt; the mentor saw the draft or a reference grade before a manual attempt (a breach of section 2, step 5);
   or the idle time is more than half of the attempt's elapsed time. A long time, a wrong grade, or a result the owner does not like is **never** a reason.
3. **Decide at the time.** The decision is written in the sheet before the next submission is started, never after a report has been printed.
4. **Who authorises (proposed).** Someone other than the mentor who made the attempt: the peer reviewer or the owner. Their label goes in
   `authorised_by`. The guide did not set this; it is this protocol's rule.
5. **A rerun is the same submission and mode again,** with the next `attempt` number. The invalid attempt stays in the sheet next to it, so each
   rerun is linked to what it replaces by submission, mode and attempt number.
6. **A rerun adds familiarity** (the mentor has seen the submission before). The report counts the reruns and shows the result with and without
   the pairs that include one (section 6).

## 4. The recording sheet

This is **recording sheet v2**. A CSV file with this header and **one row per grading attempt**, valid or invalid (see `modules/grading/README.md`, "Timed grading study"):

```
mentor,submission,mode,session,attempt,status,reason,authorised_by,start,end,idle_gaps,idle_seconds,machine_seconds
```

| Column | Meaning |
|---|---|
| `mentor` | a label such as `mentor-01` (lower-case letters, digits and `-`, at most 32), never a name |
| `submission` | the B8.4 id, such as `s001`; text from a submission is refused |
| `mode` | `manual` or `assisted` |
| `session` | `1` or `2`: the sitting the attempt was made in. It is **not** the order: a rerun can be made in a later sitting than the first try |
| `attempt` | `1` for the first try of this submission in this mode, `2` for the first rerun, and so on |
| `status` | `valid` or `invalid` |
| `reason` | empty for `valid`; for `invalid`, one of `tool-failed`, `draft-missing`, `saw-draft-first`, `interrupted` |
| `authorised_by` | empty for `valid`; for `invalid`, the label of who decided, in the same form as `mentor` (never the mentor of that attempt) |
| `start`, `end` | ISO 8601, to the second, for example `2026-12-28T10:05:00`; both with a time zone or both without. For an invalid attempt, `end` is when it stopped |
| `idle_gaps`, `idle_seconds` | how many pauses over 3 minutes, and their total seconds (0 and 0 if none) |
| `machine_seconds` | assisted rows only: the time the assistant took to make the draft (optional) |

The sheet holds **no submission text, no feedback and no names**. Keep it with the study record, not in a mentor's mailbox. Each submission has,
in the end, one valid manual attempt and one valid assisted attempt; a pair is matched by the submission id. **Two kinds of order are kept apart:** the
**assigned order** is the plan made before session 1 (section 2, step 3); the **actual order** is which of the two valid attempts started first, read
from `start` (both in the same time zone). They differ when a rerun is made after the other mode was done.

Example (invented numbers, not a result): the first assisted try failed, and was run again.

```
mentor-01,s001,manual,1,1,valid,,,2026-12-28T10:00:00,2026-12-28T10:11:20,0,0,
mentor-01,s001,assisted,2,1,invalid,tool-failed,peer-01,2026-12-29T10:00:00,2026-12-29T10:01:30,0,0,
mentor-01,s001,assisted,2,2,valid,,,2026-12-29T10:06:00,2026-12-29T10:10:10,0,0,95
```

The analysis tool (`python -m grading.timing`) reads exactly these columns. It refuses the older nine-column sheet, and it refuses a row whose label or id is not in the form above: a row it would drop stops the figures, so nothing is reported from an incomplete sheet.

## 5. After the sessions (owner)

1. **Cross-check the assisted times** against the approve and edit times in the assistant's own audit record for that submission (guide, 23 Dec).
   The start is the mentor's own recorded time. A difference of more than a few seconds is written down and the sheet value is kept as recorded,
   with a note.
2. **Compare the plan with the sheet.** For each submission, the mode first in the plan (the assigned order) against the valid attempt that started
   first (the actual order). Write down every submission where they differ, and keep the plan with the study record.
   The tool selects pairs by this rule: only `valid` attempts count; an `invalid` attempt never pairs; a submission with two `valid` attempts in one mode
   is an error (a rerun replaces an invalid attempt only); a submission without one valid attempt in each mode is named and left out.

   Run the commands below from `modules/grading` (the tool lives there). Write the plan from section 2, step 3, as `plan.csv` with the header
   `submission,first`, where `first` is `manual` or `assisted`, and keep `times.csv`, `plan.csv` and the report outside the repository. The commands below use `/path/to/` for your study folder; replace it with the real folder, so no file is read from or written to `modules/grading`.

3. **Validate the sheet** (this prints no figures):

   ```
   PYTHONPATH=../../libs python -m grading.timing /path/to/times.csv --plan /path/to/plan.csv --check
   ```

4. **Print the report** (writes nothing), then write it to a new file:

   ```
   PYTHONPATH=../../libs python -m grading.timing /path/to/times.csv --plan /path/to/plan.csv --dry-run
   PYTHONPATH=../../libs python -m grading.timing /path/to/times.csv --plan /path/to/plan.csv --out /path/to/report.md
   ```

5. **Record** the data set (ids), the method (this document and its date), the date, the mentors' labels, the model and who measured, as design §11.2
   requires. Numbers come from the sheet, never from memory or estimates.

## 6. What the report says, and what it does not

- **Pass rule (Q46):** median assisted time at least 50 % below the median manual time on the same submissions.
- **Also shown:** the 95 % interval, the reduction for each order, the counterbalance, and the idle time left out. With about ten submissions the
  interval is wide; the report says when it reaches below the target. The guide judges the result at the gate.
- **Attempts, order and pairing:** every attempt is counted, and every `invalid` attempt is listed with its reason and who authorised it. Figures use
  the valid attempts. A submission without one valid attempt in each mode is left out of the figures and named. Pairs are matched by submission id.
- **Carryover, which alternating the order does not remove:** the same submission graded twice is easier the second time. The report shows the
  reduction **separately for each assigned order** (manual first, assisted first), as the main result, and again for the **actual order** as a
  check. It names every pair where the two differ (a rerun made after the other mode). It shows the gap between the orders, and says the pooled
  figure is read with that gap in view. A separate group of comparable submissions would avoid carryover; this design does not, and says so.
- **Prior exposure and reruns:** an earlier attempt on the same submission, valid or invalid, before its first valid attempt is an exposure the plan did
  not count on (the planned second sight of the other mode is not one). The report counts the pairs with one, shows the result with and without them,
  and counts the reruns.
- **A second mentor:** if the two sittings were by different mentors, the report says how many pairs had the same mentor twice and how many had two, and
  that a different mentor in the second sitting brings a difference of speed between people that this design cannot separate from the effect of the
  assistant.
- **Limits to state with any result:** **"student acting as mentor, not a mentor"**, if a student timed it (decision 0034; decision 0016 covers the
  Release 0 grades only), and that a mentor's time may differ; **the assisted start is self-recorded** (the mentor wrote it down; it is not taken from
  the tool); the number of submissions and their spread over the four kinds; the same mentor seeing a submission twice; one model; the drafts made
  in advance. The label travels with the figure.
- **Not measured here:** whether the grade is right (that is the within-one-band agreement, G-5), the draft's wrong-answer rate, and cost.

## 7. Undo

The study changes nothing in Moodle, the database or the grading assistant. To undo, delete the recording sheet and the report file.

## 8. Decided by the guide, and what stays open

Answered on 23 December 2026 ([guide, #112, 23 Dec 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7990318362)), recorded in
[decision 0034](decisions/0034-timed-grading-study-pilot.md):

- **How many:** ten, spread over the four kinds, for a pilot (section 2).
- **Who times it:** a student may act as the mentor; the report says "student acting as mentor, not a mentor" (section 6).
- **Start of the assisted time:** the mentor's own recorded start, checked against the approve and edit times in the audit record. No "opened" event,
  no migration and no data-map entry now. The report says the start is self-recorded (sections 5 and 6).

**Proposed here, not decided by the guide:** the reasons that make an attempt invalid, who authorises it and a rerun (section 3), the columns that keep
invalid attempts and reruns in the sheet (section 4), and how the report shows order, reruns and a second mentor (section 6). They came from the
review of this protocol and are for the guide to accept or change at the gate.

Still open: whether G-4 is met. The guide decides that at the Release 4 gate, from the report.
