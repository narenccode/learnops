# Video demonstration, Release 3

**Owner:** Student 4. **Covers:** PRD E5 step 3 and the acceptance criteria of C4.7. Test recordings only (B8.5); no real
learner data. Results and limits are in `docs/releases/r3.md`.

**Before you start:** the services are up as in the Video README ("Install"), the Video tool is registered in the Moodle test
course, and a lesson that is already `ready` exists, because a long recording takes about half an hour on a CPU host.

| Step | Do this | You should see | State on the lab (22 to 24 December 2026) |
|---|---|---|---|
| 1 | Launch Video from the test course as a mentor, then as a student | The mentor gets the lesson list; the student is refused (EXT-07) | Mentor launch seen |
| 2 | Upload a short recording; reload the page during the upload and choose the file again | The upload carries on and the lesson is queued | Upload seen; 700 MB through a 100 MB proxy **not run** (no proxy) |
| 3 | Watch the lesson list and the lesson page | Queued, the current step, then ready; a failed job offers retry | Ready seen; retry worked on 24 December |
| 4 | Open a ready lesson; change a chapter title; approve | Captions, chapters, slide index and, if `FEATURE_SUMMARIES=true`, the summary draft; approval recorded | Seen; one slide only on talking-head lectures |
| 5 | Copy the snippet into a Moodle Page | The video plays; captions switch on and off | Seen by hand, also in a learner's view (role switch, 24 December) |
| 6 | Record a BigBlueButton meeting from the test course, then run the intake | A lesson appears under the course's live-class folder | Shown only with a hand-made course link row |
| 7 | Process an approved lesson again (administrator) | The old version stays until the new one is approved | Seen |
| 8 | In the worker container: `python -m video.retention`; then, on a test lesson, `python -m video.remove courses/<course>/<module>/<lesson>` (asks for yes) and `python -m video.retention --restore courses/<course>/<module>/<lesson>` | What is due is listed; the lesson is removed and comes back | Remove seen; restore and a deleting pass not seen |

For G-7 (processing time) record the recording used, its length, the machine, the settings, the date and who measured.
