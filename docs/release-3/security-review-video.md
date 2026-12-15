# Release 3: Video security items (PRD §A13) and dependency scan (§D2 item 6)

**Status: prepared by the Video owner (Student 4) for review. Not a guide approval.** Written 14 December 2026,
updated 15 December against `main` `60a02d9`. It covers only what is on `main`; work in open pull requests is named but **not**
counted as done. Release 3 is not complete, so this review must be repeated on the release tree before a tag.

"Met" means there is code and a test on `main`. It never means checked on the lab or with a real Moodle.

## 1. PRD §A13, item by item (Video)

| ID | Position on `main` | Evidence | Open |
|---|---|---|---|
| SEC-01 LTI launch validated | Not Video's code (`libs/lti`) | Not reviewed here | Module owner's review |
| SEC-02 Authorisation per request | Met for the routes that exist (lesson status and retry): role and course come from the gateway session; every later route needs the same | `test_a_learner_is_refused_even_if_the_gateway_let_one_through` (`libs/gateway_session`), `test_the_list_is_for_the_sessions_course_and_is_not_cached`, `test_a_refused_session_reads_nothing`, `test_without_a_cookie_nothing_is_read` | Upload, edit, approve and snippet have no route |
| SEC-03 Moodle service token | Video calls no Moodle web service | No use of `libs/moodle_ws` in `modules/video/video` | — |
| SEC-04 Untrusted learner code | Not applicable (grading) | — | — |
| SEC-05 Uploads | **Partly.** Name, size and content checks exist; **no upload server calls them**. "Stored outside any web root until processed": nothing is stored or served yet (no upload server, no media route) | `uploads/test_upload_checks.py`, `test_a_path_that_leaves_the_store_starts_nothing` | Later routes must never serve `.pending/` or `.trash/`; see section 2, items 1 to 3 |
| SEC-06 No extra personal data | Met for what exists: only the pseudonymous LTI `sub`, issuer and course id are stored | `docs/data-map.md`; the log field allow-list in `video/logs.py` | Lectures hold voices and faces: test recordings only |
| SEC-07 Data sent to a model | Met for what exists: audio goes to the speech interface and transcript text to the model interface, both through `libs/model_interface`; the provider is configuration, `local` by default | `docs/data-map.md` (Video rows) | A `hosted` provider would send audio and text outside; the project has not approved that for real recordings |
| SEC-08 Dependencies scanned | Met on this commit | Section 3 | Repeat on the release tree |
| SEC-09 CSRF, secure cookies | Met for the one state-changing route (retry): the gateway's CSRF check. Cookies are set by the gateway, not Video | `test_a_retry_that_did_not_come_from_our_page_is_refused` | Every later state-changing route needs the same |

## 2. Gaps and assumptions to decide before the release

1. **No virus scanning.** SEC-05 asks for this assumption to be written down: Video does not scan uploads for
   malware. It assumes only mentors and administrators can upload, and that files are only read by ffmpeg and
   played as media. For the guide to accept or change.
2. **ffmpeg reads the uploaded file without input restrictions.** The commands pass the file to `-i` (and to
   `ffprobe`) with no `-protocol_whitelist` or format list. **Tried by a reviewer** (Shraddha, on this pull
   request) with ffmpeg 6.1.1, Ubuntu build, using the module's arguments on crafted files named `.mp4`: HLS
   playlists, `ffconcat` scripts and an SDP file were all refused, and a local listener received no request, so
   the risk did not reproduce. `ffconcat` and SDP are still recognised by content. **To repeat on the build the
   project chooses** (not the LGPL build of decision 0026 yet). Proposed follow-up, also tried there: add
   `-protocol_whitelist file -format_whitelist mov,matroska,webm` before `-i`. The upload content check covers
   uploads only, and nothing calls it yet; files from BigBlueButton intake (#384) do not pass through it, so the
   restriction is what would cover them.
3. **The future media route** must call `media_storage.base.servable` so nothing under `.pending/` or `.trash/`
   is served, and must check the session's course. No media route exists yet.
4. **Audit entries** (OPS-06) cover job changes, lesson creation, the step commands' outputs, title edits,
   re-processing and retention. Approving a version is not on `main` (#386).
5. **Not checked at all:** a running container, the reverse proxy and HTTPS, database roles and permissions,
   rate limits, and a penetration test.

What was checked and is in place: programs are started as argument lists with a time limit, never through a
shell (`video/transcode/runner.py`, `video/jobs/pipeline.py`); each job step receives only its own settings
(`test_a_step_gets_only_the_settings_it_needs_and_a_time_limit`); failure reasons hide addresses
(`test_the_reason_keeps_the_words_and_hides_addresses`); YAML is read with a safe loader; the image runs as a
non-root user; `compose.yaml` publishes the web port on localhost only.

## 3. Dependency and secret scan

From the CI run of `main` `60a02d9` (14 December 2026, workflow `ci`):

| Check | Result |
|---|---|
| `pip-audit -r requirements.txt -r requirements-dev.txt -r requirements-video-demo.txt` | No known vulnerabilities found |
| `gitleaks detect` over the whole history | 518 commits scanned, no leaks found |
| Open Dependabot alerts (GitHub API with the owner's access, 15 December) | 0 |

`pip-audit` covers Python packages only. **Not scanned:** the `python:3.12-slim` base image, PostgreSQL, and
ffmpeg (not in the image yet). Video adds `boto3` (Apache-2.0); `psycopg` (LGPL-3.0) is used unmodified.
