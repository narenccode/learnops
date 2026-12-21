# Release 3 Video: lab checklist (PRD C4.7)

**Owner:** Student 4. **Status:** partly run on 21 Dec 2026 (checks 0 in part and 4, made-up clip). The other rows are **NOT RUN** until someone fills them in.
**Purpose:** one place that says what to do on the lab, in what order, what a pass looks like and what to write down,
so a lab visit takes minutes. It does not show that anything works. It names no address, host, user name,
password, key or token (PRD C-06): write `<tools host>`, `<media server>`, `<lab Moodle>` and so on, and keep the real
values outside the repository.

Use test recordings only (testdata B8.5, decision 0004). Never a real learner's video.

## Before the visit: what must exist

| Needed | From | State on 15 Dec 2026 |
|---|---|---|
| A login on the tools machine | The guide adds it on his next lab visit (public key already sent) | Waiting |
| A mentor login for the lab Moodle 5.3 site | Shraddha creates a separate mentor account and gives it to the user directly | Waiting |
| LTI gateway running on the tools machine, Video registered as a tool | Shraddha (gateway); lab Moodle administrator | Not running there yet |
| Speech service and a model endpoint | The guide | Not ready |
| ffmpeg on the tools machine (LGPL build, decision 0026) | The guide's decision (#347) | Not decided |
| A reverse proxy with a 100 MB request limit in front of `video-web` and `video-tusd` (README, "Uploads") | Tools machine | Not set up |
| A media server for `MEDIA_BASE_URL`, https, with CORS for the lab Moodle | Tools machine | Not set up |
| A BigBlueButton server with the video recording format | The guide | **Does not exist** |
| Video's database and `.env` (copy of `.env.example`; real values never committed) | Tools machine | Not set up |
| The Video web pages (upload form, status, lesson page) | Video module | Not built (setup in #414, waits on #366) |

## Order of work

1. Setup and versions (check 0).
2. Processing on a real lecture (checks 2, 3, 4): quick, needs no pages.
3. Upload through the proxy (check 1): needs the proxy, and the upload form or a tus command-line client.
4. Snippet in Moodle (check 6): needs a lesson that is processed and approved.
5. BigBlueButton (check 5): last, and only when the server exists.

## Check 0: tools machine and versions (PRD A11, design section 8)

1. Log in with your own account. `docker --version`, `docker compose version`, `ffmpeg -version` (note the build line and `--enable-` flags: it must be the LGPL build, with no `--enable-gpl`), `ffprobe -version`.
2. Start the services: `docker compose up -d` from the repository root, with `VIDEO_DATABASE_URL`, `VIDEO_LTI_GATEWAY_URL` and the media settings set in `.env`. Then `docker compose ps`: `video-web` and `video-worker` show `healthy`.
3. Apply the migrations in `modules/video/migrations` in order (`docs/releases/r3.md`, "Upgrade steps").

**Pass:** versions recorded; both services healthy; no secret printed on screen or pasted into a note.
**Record:** the versions and licences go into `docs/design/video.md` section 8 (PR #308 holds the record).

## Check 1: 700 MB upload through a 100 MB proxy, one interruption (C4.7 item 1)

**Needs:** the proxy, `video-tusd`, `video-upload-hooks`, a mentor login, a 700 MB test video.
1. In the lab Moodle open the Video tool as the mentor and create a lesson (upload form). Until the form exists, create it with `POST /lessons` and upload with a tus client; the CSRF header and cookie are needed, so use the form when it exists.
2. Start the upload. When it is about half done, cut the network for the browser (unplug or disable the connection) for about 30 seconds, then restore it.
3. The upload must resume by itself (or after a reload) from where it stopped, not from zero.
4. When it finishes, the lesson goes to `queued` and then `ready` (status page, or `SELECT state FROM video.lesson`).
5. Play `720p.mp4` from the media server.

**Pass:** completes after one interruption, the file in `raw/` has the same size and `sha256` as the source, and the processed video plays.
**Also check (README "NOT VERIFIED" list):** the proxy example works as written; the media folder permissions (`VIDEO_UID`/`VIDEO_GID`); a resume after a restart of `video-tusd`; the tusd hook flags of the pinned version; a 4 GB upload (FR-V-01).
**Record:** file size, sha256, where it was interrupted, how long, result.

## Check 2: a 90-minute recording is ready within 30 minutes (C4.7 item 2, G-7)

**Needs:** ffmpeg, the speech service, the model endpoint, a 90-minute test recording.
**Open point:** the B8.5 set is five lectures of 451, 441, 462, 538 and 488 s (2380 s in total). **No 90-minute recording exists.** The guide decides what counts: a new consenting recording, or joined B8.5 lectures (say so in the result if so).
1. Time starts when the file is available in `raw/` (upload finished).
2. Wait for the lesson to reach `ready`.
3. Read the times: `SELECT name, state, started_at, finished_at FROM video.step WHERE job_id = <job id> ORDER BY started_at;` Total = first `started_at` to last `finished_at`.
4. Look at the lesson folder: `720p.mp4`, `poster.jpg`, `captions.en.vtt`, `transcript.en.txt`, `chapters.json`, `slides/` (index and thumbnails) and `lesson.json`.

**Pass:** all files present, total at most 30 minutes.
**Record:** recording used and its length, machine, date, who measured, time per step. G-7 needs the time per minute of video.

## Check 3: caption word error rate (C4.7 item 3, App-C 7, G-6)

**Needs:** the speech service, the five B8.5 lectures and their `transcript.en.txt`, and **the guide's approval of the method and the text normalisation** (App-C 7: not approved yet).
1. Process each B8.5 lecture. Take `transcript.en.txt` from the lesson folder.
2. Compare with the reference transcript in `testdata/b8-5-lecture-videos/lectures/lecture-NN/` with the approved method.
3. The target is set from this first baseline run, so the first run only sets it.

**Pass:** a word error rate is measured for all five lectures and reported with the method.
**Record:** WER per lecture and in total, speech service and model name and version, date. B8.5 audio goes only to the lab speech endpoint (Q14), never a hosted one.

## Check 4: `lesson.json` (C4.7 item 4)

**Needs:** a processed lesson (from check 1 or 2).
1. `python -m video.manifest <lesson> --check` and `python -m video.slides <lesson> --check` (read only; exit 0 is a pass).
2. Open `lesson.json`: every path is relative, no `http`. Validate against B6.3 (the command checks it).
3. Add a `camera` track later: existing single-track lessons stay valid (this is covered by the unit tests; on the lab, run the check again on an older lesson).

**Pass:** the checks exit 0; no absolute path in any file in the folder.
**Record:** the command output (no file contents), lesson path, date.

## Check 5: a BigBlueButton recording appears in the live-class folder (C4.7 item 5)

**Needs:** a BigBlueButton server with the **video** format (it does not exist yet), a Moodle course with a BigBlueButton activity, `shared.course_link` filled for the course (nothing writes it yet), and the recording metadata names seen (App-C 4, NOT VERIFIED).
1. Hold a short test session with a test account and record it. Wait until BigBlueButton publishes it.
2. Set `FEATURE_BBB_INTAKE=true`, `BBB_URL` (https), `BBB_SECRET` in `.env`, then `docker compose --profile bbb up -d video-bbb-poll`.
3. `docker compose --profile bbb run --rm video-bbb-poll python -m video.bbb --check` shows the last poll and anything new.
4. Check that one lesson appears under `courses/<course>/live-<cohort>/NN-<topic>/` and goes to `ready` without any manual step.

**Pass:** the lesson is in the right live-class folder, once, with no manual step.
**Record:** the metadata field names and values actually seen (these update `video/bbb/mapping.py` and the App-C 4 record), version of BigBlueButton, date.

## Check 6: the pasted snippet plays with captions in a Moodle Page (C4.7 item 6)

**Needs:** an **approved** lesson (the snippet is refused for a draft), `MEDIA_BASE_URL` at an https media server with CORS for the Moodle site, a mentor login.
1. On the lesson page, approve the lesson, then ask for the snippet. It shows a relative path and the HTML.
2. In the lab Moodle open a Page, paste the HTML in the editor's code view and save.
3. Open the Page as the mentor (and as a test learner).
4. The video plays and the English captions can be turned on.

**Pass:** plays with captions on Moodle 5.3. Moodle may strip parts of pasted HTML: if it does, write down which part.
**Record:** Moodle version, browser, whether captions loaded, what Moodle changed.

## Also worth doing in the same visit

- **Backup and restore (OPS-08):** README, "Backup and restore"; `python -m video.restore_check --check` after a restore.
- **Retention:** `python -m video.retention --check`, then a lesson removed and restored on a test lesson only.
- **Learner refused (EXT-07):** open the tool as a test learner: it must be refused.

## Result table (fill in; nothing here is a result yet)

| Check | Date | Who | Machine | Recording | Result |
|---|---|---|---|---|---|
| 0 Versions and services | 21 Dec 2026 | Student 4 | `<tools host>` | none | **PARTLY RUN:** ffmpeg and ffprobe are the pinned n8.1.3 LGPL build (decision 0026): no `--enable-gpl`, no `--enable-nonfree`, H.264 encoder `libopenh264`. Services healthy (worker, model, speech, web, tusd, upload hooks, gateway, database). Not recorded: Docker and Compose versions, the migrations step. |
| 1 700 MB upload, one interruption | | | | | NOT RUN |
| 2 90 min within 30 min | | | | | NOT RUN |
| 3 Caption word error rate | | | | | NOT RUN |
| 4 `lesson.json` valid, relative paths | 21 Dec 2026 | Student 4 | `<tools host>` | made-up 20 s clip (test pattern and tone, 1280x720 H.264/AAC) | **PASS on the made-up lesson:** `video.transcode` wrote `720p.mp4` (stream copy) and `poster.jpg`; `video.manifest` wrote `lesson.json` (exit 0) and `--check` exited 0 ("valid and every file it names exists"); no `http` and no absolute path in the file. **Not real:** `captions.en.vtt` and `transcript.en.json` were made by hand (not speech output); `chapters.json` came from the real local model. `video.slides --check` and the camera/screen-track case were not run on the lab (unit tests only). |
| 5 BigBlueButton recording | | | | | NOT RUN |
| 6 Snippet plays in a Moodle Page | | | | | NOT RUN |

When a row is run, change `docs/releases/r3.md` ("Not verified" column) and `docs/traceability.md` in the same pull request,
and keep the evidence (command output without secrets, screenshots with no personal data) in `docs/decisions/evidence/`.
