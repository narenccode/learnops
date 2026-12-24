# Timed grading protocol (PRD G-4, acceptance A2; design §11.2, Q46)

**Status: PROVISIONAL, NOT RUN.** This is the procedure for the grading-time study. The definitions come from design §11.2 (Q46, the guide's
pilot definitions, issue #186, 23 Nov 2026) and are settled when the design is approved. Points marked **(proposed)** are this protocol's
choices, not decisions. No session has been timed. Owner: Module 3 (Grading). Test data only: the B8.4 synthetic submissions, no real learner.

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

1. **Fix the subset.** Choose the B8.4 submissions to time and write their ids down before any session. **(proposed)** At least 10, spread over
   the four kinds in the set (strong, partial, weak, incorrect), all from the set that has mentor reference grades. The guide may change the number.
2. **Draft them.** Run the drafts for all of them on the lab, with whatever model the study uses, and check that each shows in the review view.
   Record the model and the date. No grade is released: the assistant only writes drafts for review.
3. **Plan the order (counterbalancing).** Within each kind, sort the ids and alternate: the first is manual first, the second assisted
   first, the third manual first, and so on. Write the plan in the sheet's order column before the session (section 4). The two orders must
   differ by at most one submission.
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

If something goes wrong (the page fails, the model is not ready, the mentor is interrupted for most of the time), mark the row in a note **outside the
sheet**, do not time it, and re-run that submission in the same mode later. Do not delete a row to improve a figure.

## 4. The recording sheet

A CSV file with this header and one row per timed submission (see `modules/grading/README.md`, "Timed grading study"):

```
mentor,submission,mode,session,start,end,idle_gaps,idle_seconds,machine_seconds
```

| Column | Meaning |
|---|---|
| `mentor` | a label such as `mentor-01`, never a name |
| `submission` | the B8.4 id, such as `s001` |
| `mode` | `manual` or `assisted` |
| `session` | `1` or `2`: the sitting; each submission has one of each mode, in different sessions |
| `start`, `end` | ISO 8601, to the second, for example `2026-12-28T10:05:00`; both with a time zone or both without |
| `idle_gaps`, `idle_seconds` | how many pauses over 3 minutes, and their total seconds (0 and 0 if none) |
| `machine_seconds` | assisted rows only: the time the assistant took to make the draft (optional) |

The sheet holds **no submission text, no feedback and no names**. Keep it with the study record, not in a mentor's mailbox.

Example (invented numbers, not a result):

```
mentor-01,s001,manual,1,2026-12-28T10:00:00,2026-12-28T10:11:20,0,0,
mentor-01,s001,assisted,2,2026-12-29T10:00:00,2026-12-29T10:04:10,0,0,95
```

## 5. After the sessions (owner)

1. **Cross-check the assisted end times** **(proposed)** against the time of the last approve or edit in the assistant's own audit record for that
   submission. A difference of more than a few seconds is written down and the sheet value is kept as recorded, with a note.
2. **Validate the sheet** (this prints no figures):

   ```
   PYTHONPATH=libs python -m grading.timing times.csv --check
   ```

3. **Print the report** (writes nothing), then write it to a new file:

   ```
   PYTHONPATH=libs python -m grading.timing times.csv --dry-run
   PYTHONPATH=libs python -m grading.timing times.csv --out report.md
   ```

4. **Record** the data set (ids), the method (this document and its date), the date, the mentors' labels, the model and who measured, as design §11.2
   requires. Numbers come from the sheet, never from memory or estimates.

## 6. What the report says, and what it does not

- **Pass rule (Q46):** median assisted time at least 50 % below the median manual time on the same submissions.
- **Also shown:** the 95 % interval, the reduction for each order, the counterbalance, and the idle time left out. With about ten submissions the
  interval is wide; the report says when it reaches below the target. The guide judges the result at the gate.
- **Limits to state with any result:** a student acting as mentor, if that is who timed it (as for the B8.4 reference grades, decision 0016); a small
  number of submissions; the same mentor seeing a submission twice; one model; the drafts made in advance.
- **Not measured here:** whether the grade is right (that is the within-one-band agreement, G-5), the draft's wrong-answer rate, and cost.

## 7. Undo

The study changes nothing in Moodle, the database or the grading assistant. To undo, delete the recording sheet and the report file.

## 8. Open points (for the guide, not decided here)

- The size of the subset, and whether a student acting as mentor is acceptable for the pilot timing as it was for the reference grades.
- A view event in the review view (when a mentor opens a submission) would let the assisted start come from the tool's logs, as design §11.2 says.
  It is a change to the module and its data map, so it needs the guide's agreement; until then the start is the mentor's recorded time.
