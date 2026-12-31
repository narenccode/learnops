# Design document: Dual-stream lecture player

**Module:** video
**Owner:** @vnaags · **Peer reviewer:** @Harshithamanjunatha
**Release(s):** Release 6 (extension)
**Status:** Approved (the guide, 30 December 2026, [issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-8219923690))

The guide started Release 6 and named the owner on 30 December 2026
([issue #112](https://github.com/narenccode/learnops/issues/112#issuecomment-8217632400)). The design
was reviewed as one document. Each code pull request still needs its peer approval, and a gate in §13
still blocks what depends on it. Everything here is **proposed**: nothing
is built or measured.

## 1. Purpose and scope

The player lets people watch a lecture with the camera and the teaching surface (slides, board or
screen) side by side and in step, so that slides stay readable, also on a phone. They can change the
layout and speed, move through the lecture by slide, chapter or transcript, and answer a short
activity at the moment it fits. It opens from a Moodle course. A lesson with only one video plays
too.

**PRD:** chapter §C6 (extension F-1); goals G-11 (track drift of at most 150 ms over 60 minutes) and
G-12 (low-data mode transfers at least 60 % less than dual mode).

**In scope:** FR-X-01 to FR-X-16, and player tests added to the harness (PRD §D1).

**Who can use it:** mentors and administrators. **Learner access is out of scope** until the guide
records the Learner role and contract decision (ADR 0001, OI-25; gate 1 in §13). The current B3
launch contract has no Learner role, so Learner launches stay refused (EXT-07).

**Out of scope:**

- From PRD §C6.11: live streaming; video editing; drawing on the board inside the player; offline
  download.
- BigBlueButton stream import (FR-X-17): Release 7.
- Changes to Moodle or BigBlueButton (PRD C-01).

## 2. Requirements covered

All are Release 6. None is deferred; FR-X-01 is conditional. The rows are in build order.

| Requirement | Approach in one line | Main components |
|---|---|---|
| FR-X-02 | Read the lesson through a new read-only route; two tracks give the dual modes, `main` alone gives single mode | Player route, player page |
| FR-X-03 | Six layout modes as CSS layouts over the same two video elements; last mode kept per course in the browser | Player page |
| FR-X-04 | One master clock (the track with sound); the other track is nudged or re-seeked | Sync controller |
| FR-X-05 | Speeds 0.5 to 2 in steps of 0.25, set on both tracks | Sync controller |
| FR-X-06 | Thumbnail strip from `slides.json`; click or keyboard seeks | Slide strip |
| FR-X-07 | Chapter list from `chapters.json`; marks on the seek bar | Chapter panel |
| FR-X-08 | Native `<track>` captions; on/off and language menu | Caption control |
| FR-X-15 | Segments of `transcript.en.json`: follow, click to seek, search in the page | Transcript panel |
| FR-X-11 | `hmac` and `s3` signers in `libs/media_paths`; the page renews addresses before they expire | Signer, `/media-auth` |
| FR-X-09 | Camera off and `360p` screen track; offered after two stalls within 60 s | Player page |
| FR-X-10 | Stacked or picture-in-picture at phone width; full screen per pane | Player page |
| FR-X-14 | Every control a labelled native control; transcript; reduced motion honoured | All components |
| FR-X-16 | A written recording setup; the worker transcodes both files and takes poster and slides from `screen` | Guide, worker |
| FR-X-12 | Pause at each cue; show the activity in the teaching pane | Cue pane |
| FR-X-13 | Save watched segments; completion report only after gate 2 | Progress route, tables |
| FR-X-01 | Lesson chosen by the Moodle placement (mentors); Learner launch only after gate 1 | Gateway, player |

## 3. Architecture

```mermaid
flowchart LR
    MOODLE[Moodle 5.3] -- LTI 1.3 launch --> GW[LTI gateway]
    GW -- session --> WEB[video-web]
    PAGE[Player pages in the browser] -- player routes --> WEB
    PAGE -- signed media addresses --> PROXY[Reverse proxy]
    PROXY -- signature check --> WEB
    PROXY --> STORE[(Media store)]
    WEB -- reads lesson files --> STORE
    WEB --> DB[(video schema)]
    WORKER[video-worker] -- camera, screen, 720p, 360p, poster, slides --> STORE
    WEB -. completion, flag off .-> MOODLE
```

| Part | Kind | Change |
|---|---|---|
| Player pages | Existing React and TypeScript static build in `modules/video/frontend` | New route `#/play/{id}` |
| `video-web` | Web service | Player, media check, progress and placement routes |
| `video-worker` | Worker | Two-track processing. No transcoding in a web request (OPS-10) |
| `libs/media_paths` | Shared library | `hmac` and `s3` signers |
| `libs/page_server` | Shared library | Allow listed activity sites to be framed |
| `libs/gateway_session` | Shared library | Pass on `resource_link.id`; admit Learner only for player routes |
| `libs/lti` | Shared library | Only for completion and Learner access, after a contract decision |

Moodle is reached only through LTI (C-02). The player makes no AI call and does not touch
BigBlueButton.

### 3.1 Loading a lesson

The lab proxy, as the Video README sets it up, serves video, image and caption files but not JSON.
So the page does not fetch `lesson.json` itself. `video-web` reads the served lesson folder (never
`.pending/`), validates the manifest against B6.3 and returns one answer: titles, duration, tracks,
captions, chapters, slides, cues and media addresses. Unknown fields and unknown track roles are
ignored.

| Tracks in the manifest | Result |
|---|---|
| `camera` and `screen` | Six layout modes |
| Only `main`, or only one of `camera`/`screen` | Single mode with `main` |

Picture-in-picture is drawn by the page itself, not with the browser's own picture-in-picture
window, so it behaves the same on every browser and can be swapped.

### 3.2 Synchronisation

- The **master** is the track that carries sound (`screen`, see 3.5). The other video is muted.
- Play, pause, seek and speed are applied to the master and copied to the follower.
- About four times a second the page compares the two times. Above 60 ms it changes the follower's
  speed by a few per cent; above 100 ms it seeks the follower. This is stricter than FR-X-04 asks, to
  leave room for the alignment error in the files (3.5).
- If either track is waiting for data, both pause until both can play.
- If one track fails, the other keeps playing with "camera unavailable" or "slides unavailable"
  (§C6.8). If the failed one was the master, the page plays `main` in single mode, because it has
  the sound.

### 3.3 Signed media addresses

- `hmac`: the address carries an expiry time and an HMAC-SHA-256 signature over the relative path
  and expiry. The proxy asks `GET /media-auth` to check it, the same pattern as `/uploads-auth`.
  Only relative paths are stored (C-08).
- `s3`: the store's own pre-signed address.
- `none` stays the default for the lab. FR-X-11 is **not met** with `none`.
- The page asks for new addresses before the old ones expire. It loads the new address in a hidden
  video element, moves it to the current time, then swaps, so playback does not stop.

### 3.4 Low-data mode and phones

Low-data mode stops loading the camera and plays the `360p` copy of the screen, with sound, at the
same position. After two stalls within 60 seconds the page offers it; the learner chooses. If there
is no `360p` file, the page says so and only turns the camera off. At phone width the panes stack
(screen above camera) or use picture-in-picture, and the thumbnail strip scrolls sideways.

### 3.5 Recording and processing two tracks

Today the upload form already takes `camera` and `screen` MP4 files; they are checked and listed,
not converted. In Release 6:

- A written setup for free recording software produces two files, **both carrying the same microphone
  sound**. They need not start at exactly the same moment.
- The worker transcodes both to H.264/AAC 720p.
- `720p.mp4` (the required `main` track) and `360p.mp4` are made from the screen file, so older
  pages and snippets keep working, and captions and chapters come from the same sound.
- Poster and slide index come from the screen track.
- A lesson with a single video is processed exactly as today.

**Alignment.** B6.3 has no start-offset field, so the offset is removed during processing: the worker
matches the sound of the two files and trims the start of the earlier one. It measures the offset near
the start and again near the end. Processing stops with a message, and publishes nothing, if a file has
no sound, no clear match is found, or more than 40 ms of offset would remain at either point (two
recorders whose clocks run at different speeds cannot be fixed by trimming). Whether the recording
software can meet this is gate 3. If it cannot, an offset needs a contract change.

**Drift budget for the 150 ms limit:** at most 40 ms left in the files, plus at most 100 ms between the
two players.

### 3.6 Activities and progress

At a cue the player pauses and shows the activity; "continue" resumes. A cue without `required` can
be skipped. A cue of unknown type is ignored (B6.2).

| Cue type | Shown as |
|---|---|
| `h5p` made by Video's checkpoints (FR-V-14) | The approved questions for that `idnumber`, drawn by the player's own quiz component. Nothing is graded |
| Other `h5p` | A link that opens the course in Moodle in a new window |
| `image` | The picture from the lesson folder |
| `url` | A sandboxed frame, only for hosts in the allow-list |

The player draws the questions itself because H5P cannot be bundled. Licences checked on 30 December
2026 in the public repositories:

| Component | Licence | Consequence |
|---|---|---|
| H5P core (`h5p/h5p-php-library`, `LICENSE.txt`) | GPL-3.0 | C-11 forbids shipping it with the player |
| `tunapanda/h5p-standalone` | Labelled MIT, but its `vendor/h5p` folder holds core scripts and styles | Would ship the GPL core, so not used |
| `Lumieducation/H5P-Nodejs-library` | GPL-3.0 | Not used (also a different stack) |
| Content types `h5p-question-set`, `h5p-multi-choice`, `h5p-question` (`library.json`) | MIT | Permissive, but they need the core to run |

So the player ships no H5P code. Its quiz component shows Video's own approved questions. The `.h5p`
files made for Moodle (FR-V-14) are unchanged and Moodle runs them with its own H5P.

Progress is the list of watched time ranges and the last position, saved every 15 seconds and on
pause. Completion is watched ranges divided by duration.

**Reporting completion to Moodle is not built until gate 2 is passed.** B3 has no agreed grade-service
claim, and the report may create a gradebook item. Gate 2 needs the guide's contract decision, the
contract change in its own pull request, and a lab check on Moodle 5.3 showing what appears in the
gradebook and that protected completion criteria are unchanged. Saving progress does not depend on it.

### 3.7 Launch and Learner access

B3 gives the placement (`resource_link.id`) and course, not a lesson. When a mentor first opens a
placement they choose a lesson of that course; the choice is stored and later launches from the same
placement open it. This needs no new launch field, but the session object Video gets from
`libs/gateway_session` does not carry `resource_link.id` today, so that library must pass it on.

Learner access waits for gate 1. The order is then:

1. The guide records the decision: how Learner appears in the launch result.
2. The contract change (B3 schema, examples, PRD text, tests) is made in **its own pull request**
   through `/contract-change`.
3. Only then is Learner access built.

Existing Video routes stay protected **by default**. `libs/gateway_session` keeps accepting only
mentor and administrator unless a caller asks for more, and only the player's learner routes use a
second session checker that asks. Upload, list, review, retry, checkpoint and settings routes keep
the default one and are not changed. A test walks every route of the app with a Learner session and
requires a refusal for each route that is not on a written allow-list, so a route added later is
covered too. Learners see only **approved** lessons of the course they launched from (C-09).

## 4. Contracts

| Contract | Provided / used | Fields or functions I rely on | Change needed? |
|---|---|---|---|
| B6.2 lesson files | Used; produced (E) | `chapters.json`, `slides.json`, `cues.json`, `transcript.en.json`, `camera.mp4`, `screen.mp4` | None |
| B6.3 manifest | Used | `tracks[].role/file`, `captions[]`, `duration_s` and the file paths | None |
| B6.4 signing | Provided | `sign(relative_path, ttl_seconds)` | None to the interface; address parameters are configuration |
| B3 LTI launch | Used | `role`, `context.id`, `resource_link.id`, `iss`, `sub` | **Yes, for Learner access** (OI-25) and probably for completion (grade service claim) |
| B7 H5P | Used (F) | Question-set items and their `idnumber` | None, if §12 item 2 is accepted |
| B5 | Not used | | |

Contract changes go through `/contract-change` in their own pull request.

## 5. Data model

Tables in schema `video`, added for progress and placement.

| Table | Columns | Keys |
|---|---|---|
| `video.watch` | `lesson` (uuid), `iss`, `sub`, `segments` (jsonb, pairs of seconds), `position_s`, `mode`, `updated_at` | Primary key `(lesson, iss, sub)` |
| `video.cue_response` | `lesson`, `iss`, `sub`, `cue_ref`, `result` (jsonb, may be null), `answered_at` | Primary key `(lesson, iss, sub, cue_ref)` |
| `video.placement` | `iss`, `lti_context_id`, `resource_link_id`, `lesson`, `set_by_sub`, `set_at` | Primary key `(iss, lti_context_id, resource_link_id)` |

Each comes with a down migration that drops it (the data in it is lost, and the README will say so).
Media is stored as relative paths only. Until progress is built, the last layout mode is kept in the browser's
local storage.

## 6. Interfaces

### Web/API

All routes use the gateway session and check that the lesson belongs to the course of the launch;
state-changing ones need CSRF protection (SEC-09). Payloads are Pydantic models.

| Route | Purpose | Who |
|---|---|---|
| `GET /lessons/{id}/player` | Title, duration, tracks, captions, chapters, slides, cues, addresses and their expiry | Mentor, Administrator (Learner once allowed) |
| `GET /lessons/{id}/player/transcript` | Segments with start, end and text | Same |
| `GET /media-auth` | Checks a signature; called only by the proxy | Signature |
| `GET`, `PUT /lessons/{id}/progress` | Own progress only | The signed-in person |
| `GET /lessons/{id}/activities/{ref}` | Approved checkpoint questions of one cue | Same as player |
| `POST /lessons/{id}/activities/{ref}` | Record an answer | The signed-in person |
| `GET`, `PUT /placement` | Lesson of this placement; only a mentor sets it | Mentor sets |

A lesson that is not `ready` answers "This lesson is still being processed. Try again later." A
mentor previewing an unapproved lesson sees a "Draft" label.

### CLI

| Command | Does | Safety and undo |
|---|---|---|
| `python -m video.tracks` (exists) | Check and place the two tracks; extended to transcode | `--dry-run`, `--check`; undo: delete the two files and rebuild the lesson file |
| `python -m video.progress remove` | Delete the progress of one lesson or one person | `--dry-run`, `--check`, asks for yes. Deletion cannot be undone except from a database backup |

### Configuration

All go in `.env.example` with placeholders.

| Variable | Default |
|---|---|
| `FEATURE_PLAYER` | `false` |
| `MEDIA_SIGNING` (exists), `MEDIA_BASE_URL` (exists) | `none` |
| `MEDIA_SIGNING_SECRET` | none; required for `hmac` |
| `MEDIA_URL_TTL_S` | `3600` |
| `PLAYER_ACTIVITY_HOSTS` | empty (no `url` cue is framed) |
| `FEATURE_PLAYER_PROGRESS` | `false` |
| `FEATURE_PLAYER_COMPLETION`, `PLAYER_COMPLETION_PERCENT` | `false`, `80` |

### UI (PRD A14, §C6.4)

Desktop: two panes with a divider that can be dragged or moved with the arrow keys; mode buttons;
thumbnail strip; side panel for chapters and transcript; play, seek bar with chapter marks, speed,
captions, full screen. Tested at 375×812, 1366×768 (100, 125, 150 % zoom) and 683×768. All strings in
the module's one strings file.

## 7. Key decisions and alternatives

| Decision | Alternatives considered | Why this one |
|---|---|---|
| Two `<video>` elements and a small sync controller | One media source per track; joining both into one video | Simplest; keeps tracks separate so layouts can change; a joined video makes slides small |
| MP4 progressive download | HLS | The PRD baseline; HLS can come later behind the storage adapter |
| Server returns the lesson data | Page fetches the JSON files | The proxy does not serve JSON, and the server can validate and sign |
| HMAC checked by `video-web` | nginx `secure_link` | `secure_link` uses MD5 and ties the design to one proxy |
| `main` made from the screen file | Ask the mentor for a third file; a combined picture | No extra work for the mentor; no contract change |
| Own quiz component for checkpoints | Bundle an H5P player; embed Moodle's activity | Licence (C-11); Moodle may refuse to be framed |
| Player as pages of the Video app | A new service or app | PRD §C6.5 says the video service serves it |

A decision record is written for signing and for activity display before that code is written.

## 8. Libraries and licences

No H5P library is used (licences in 3.6). No new JavaScript library. React (MIT, already pinned) and the browser's video, `<track>` and fullscreen
features; `hmac` and `hashlib` from the Python standard library. S3 signing uses the storage
adapter's `boto3` client (Apache-2.0, already pinned; the adapter needs a new pre-signing method).
Matching the sound of two recordings may need `numpy` (BSD-3-Clause); it would be pinned in the pull
request that adds it, and only if plain Python is too slow.
Browser tests use Playwright (Apache-2.0, already pinned in `requirements.txt`).

## 9. Security and privacy

| ID | How it applies |
|---|---|
| SEC-01, SEC-02 | Launches validated by `libs/lti`; every route checks role and course. See 3.7 for Learner |
| SEC-05 | Two-track uploads pass the same size, type and ffprobe checks as today |
| SEC-06 | Progress is keyed by `iss` and `sub` only; no names or emails |
| SEC-07 | Nothing is sent to an AI provider |
| SEC-08, SEC-09 | Dependencies scanned in CI; CSRF on every change |

- Secrets and signed addresses are never logged.
- `url` cues are untrusted input: `https` only, host on the allow-list, sandboxed frame.
- Cue labels, chapter titles and transcript text are shown as plain text, never HTML.
- Watch progress and cue answers are **new personal data**. `docs/data-map.md` needs rows, and a
  retention period, in the pull request that adds the tables.
- Removing a lesson (FR-V-15) must also remove its progress rows.

## 10. Error handling

| Case | Message and recovery |
|---|---|
| One track fails | "Camera unavailable" or "Slides unavailable"; single mode is offered |
| Address expired and renewal fails | "Open the lecture again from your Moodle course." |
| Session ended | The same relaunch message; playback position is kept in the browser |
| Lesson file missing or invalid | "This lesson cannot be played. Tell your mentor." The reason is logged without contents |
| Optional file missing (slides, cues, `360p`) | That panel or mode is hidden |
| Activity fails to load | "Activity unavailable, continue"; logged |
| Progress cannot be saved | Playback goes on; retried at the next save |
| Moodle unreachable for completion | Retried by a worker job; the learner is not interrupted |

## 11. Test plan

| Level | What is tested | Test data | Requirements |
|---|---|---|---|
| Unit | Sync rules, mode choice, watched-range merging, signer, cue timing | Made up | FR-X-02 to 05, 09, 11 to 13 |
| Contract | Player answer built only from valid B6 files; unknown fields ignored | Contract examples | FR-X-02, 06 to 08, 15 |
| Integration | Routes: role, course, CSRF, expiry; two-track processing | PostgreSQL test database, short generated videos | FR-X-01, 11, 13, 16 |
| Browser | Modes, keyboard, seeking, captions, phone and laptop sizes | Generated two-track lesson | FR-X-03, 06 to 10, 14 |

| Acceptance (§C6.7) | How it is shown |
|---|---|
| Six modes; drift at most 150 ms over 60 min | A 60-minute generated two-track lecture with a flash and beep near the start and the end. Two measures: offset left in the processed files (at most 40 ms) and difference between the players (at most 100 ms); phone and laptop |
| `main`-only lesson plays with chapters, captions, thumbnails | A Release 3 lesson |
| Thumbnail or chapter seeks both tracks | Browser test |
| Low-data mode transfers at least 60 % less over 10 min | Bytes counted in the browser, dual against low-data |
| Required cue pauses and resumes; optional one can be skipped | Browser test |
| No media request with an expired address; renewal does not interrupt | Short TTL; proxy log and browser test |
| Completion shown in Moodle | Lab Moodle 5.3 with a test student |

The F-2 box belongs to Release 7. Metrics (§C6.9: mode use, seeks, low-data use, cue completion,
playback errors, optional rating) need usage events that store no names; they are designed with
progress (FR-X-13).

## 12. Risks and open questions

| # | Risk or question | Needs the lab? | Plan or owner |
|---|---|---|---|
| 1 | OI-25: how is Learner represented, and when? | No | **Principle decided** ([guide](https://github.com/narenccode/learnops/issues/112#issuecomment-8219839559)): a Learner role accepted only by the player's learner routes. The B3 change needs its own pull request and approval |
| 2 | May the player draw checkpoint questions itself and link out for other `h5p` items? (Licences: 3.6) | No | **Decided: yes** ([guide](https://github.com/narenccode/learnops/issues/112#issuecomment-8219839559)) |
| 3 | Completion through LTI grade services: B3 carries no grade-service claim, and it may create a gradebook item that must not touch protected completion criteria | Yes | Guide; lab check before completion is built |
| 4 | `hmac` needs a proxy change on the lab | Yes | Guide |
| 5 | Can the recording setup be aligned to 40 ms from its sound, over 60 minutes? | Yes | Gate 3; otherwise an offset field, which is a contract change |
| 6 | Is `360p` screen plus sound at least 60 % smaller than dual? An audio-only file would add to B6.2 | No | Measure early in the low-data work |
| 7 | Re-transcoding two tracks adds processing time and storage | Yes | Time it on the lab |
| 8 | Test browsers without H.264 support cannot play the videos | No | Check which browser the harness uses |
| 9 | Phones may refuse to play two videos at once | No | Try on real devices early; fall back to single mode |
| 10 | A browser may slow timers in a hidden tab, letting tracks drift | No | Re-align when the tab is shown again |
| 11 | May Learners see slides and transcript of an approved lesson of their course? | No | **Decided: yes** ([guide](https://github.com/narenccode/learnops/issues/112#issuecomment-8219923690)) |
| 12 | §C6.5 says the launch issues a short-lived player session. This design reuses the gateway session (2 h idle) | No | **Decided: reuse it** ([guide](https://github.com/narenccode/learnops/issues/112#issuecomment-8219839559)); the PRD text is to be updated |

**PRD Appendix C** (the "to verify" list, App-C) is not the same as §C6, the Part C chapter that
specifies this player. No App-C item was written for the player. Item 5 (H5P content-type versions on
Moodle 5.3) concerns the `.h5p` files of FR-V-14, not the player, which runs no H5P code (3.6).

## 13. Work breakdown

Each pull request is at most 800 lines and starts only when this design is approved.

A pull request that depends on a gate **does not start** until the gate's result is recorded on issue
#112 (and, where a document changes, in `docs/decisions/`). Approving this design does not pass a gate.

| Gate | What is needed | Who | Blocks |
|---|---|---|---|
| 1 Learner access | OI-25 decision, then the B3 contract change in its own pull request | Guide; owner | 16 |
| 2 Completion | Contract decision and its pull request; lab check of the gradebook | Guide; owner | 14 |
| 3 Alignment | Lab recording of 60 minutes aligned to 40 ms at start and end | Owner | 10, 11 |
| 4 Activities | **Passed** 30 December: the guide accepts the display choice in 3.6 | Guide | 12 |

| Order | Pull request | Requirements | Depends on |
|---|---|---|---|
| 1 | Player route and response model | FR-X-02 | Design approved |
| 2 | Player page, single mode and layout modes | FR-X-02, 03 | 1 |
| 3 | Sync controller and speed | FR-X-04, 05 | 2 |
| 4 | Slide strip and chapters | FR-X-06, 07 | 2 |
| 5 | Captions and transcript | FR-X-08, 15 | 2 |
| 6 | Signers in `libs/media_paths` | FR-X-11 | Design approved |
| 7 | `/media-auth`, renewal, README | FR-X-11 | 6, 3 |
| 8 | Low-data mode | FR-X-09 | 3 |
| 9 | Phone layout and accessibility pass | FR-X-10, 14 | 5 |
| 10 | Worker processing of two tracks | FR-X-16 | Gate 3 |
| 11 | Recording setup guide and lab run | FR-X-16 | 10 |
| 12 | Cue pane and checkpoint quiz | FR-X-12 | 3, gate 4 |
| 13 | Progress tables, routes, removal command | FR-X-13 | Design approved |
| 14 | Completion report behind its flag | FR-X-13 | 13, gate 2 |
| 15 | Placement choice | FR-X-01 | Design approved |
| 16 | Learner access | FR-X-01 | 15, gate 1 |
| 17 | Harness player tests (owner of the harness to be agreed) | §D1 | 1 to 14 |

**Conditions of the approval:** pull request 13 brings the `docs/data-map.md` rows and the retention
period for watch progress and cue answers (chosen by the owner and peer, and posted on issue #112).
Changes to `libs/page_server` and `libs/gateway_session` keep today's behaviour for other modules, and
their tests still pass. The recording guide (pull request 11) states the minutes a two-file recording
adds for a mentor and gives the simplest set-up first.

## 14. Review and approval

- [ ] Owner: I understand and can explain every section.
- [x] Peer reviewer: the **design** was checked against the PRD chapter and the contracts in [#705](https://github.com/narenccode/learnops/pull/705), comments resolved and approved by @Harshithamanjunatha (30 December 2026). Each code pull request is reviewed separately; this box does not cover them.
- [x] Guide: approved (30 December 2026).
