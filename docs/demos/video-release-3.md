# Video demonstration, Release 3 (draft, not yet runnable)

**Owner:** Student 4. **Covers:** PRD E5 step 3 and the acceptance criteria of C4.7.

**It cannot be run end to end yet:** the upload, the web pages and the lab services are missing. This is the
order it will follow, and what each step waits for. Test recordings only (B8.5); no real learner data.

| Step | What is shown | Waits for |
|---|---|---|
| 1 | A mentor opens the Video tool from a Moodle course; a learner is refused (EXT-07) | LTI tool registered on the lab Moodle |
| 2 | A 700 MB lecture is uploaded through the 100 MB-limited proxy, with one interruption | Upload server and form; proxy on the lab |
| 3 | The status page shows queued, the step, then ready; a failed job is retried | Status routes (#374) and a page |
| 4 | Captions, chapters and slide index appear; the mentor edits a chapter title and approves | Approve (#386), its route, lab speech and model services |
| 5 | The snippet is pasted into a Moodle Page and plays with captions | Snippet (#385), its route, media server with CORS |
| 6 | A live class is recorded on BigBlueButton and appears in its live-class folder | Intake (#384), lab BigBlueButton, recording metadata (App-C 4) |
| 7 | A lesson is processed again; the old version stays until approval | Re-process (#387) |
| 8 | Retention lists what is due; a lesson is removed and restored | Retention (#383) |

Record for G-7 (processing time) and C4.7: the recording used, its length, the machine, the date and who measured.
