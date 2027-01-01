# Release 5: Video security items (PRD §A13) and dependency scan (§D2 item 6)

**Status: prepared by the Video owner (Student 4) for review. Not a guide approval.** Written 30 December 2026 against `main`
`6a674cfc`. It covers only what FR-V-14 (checkpoint questions) adds to Video; everything in
`docs/release-3/security-review-video.md` still holds and is not repeated. FR-V-14 adds no upload, no new service and no new
outside call: it adds routes, a worker job, one table and a zip download.

"Met (read)" means there is code, usually with a test, on `main`. "Run" means it was also seen on the lab (30 December).

## 1. PRD §A13, item by item (what FR-V-14 adds)

| ID | Position | Evidence | Open |
|---|---|---|---|
| SEC-02 Authorisation per request | Met (read): every checkpoint route needs a gateway session; a learner is refused, no session is 401, a lesson id that is not a UUID is "not found"; another course's lesson is "not found" for read, edit, approve, draft and download. Run: a mentor launched from another course got 404 | `modules/video/tests/checkpoint_review/test_checkpoint_routes.py` (`test_a_learner_is_refused_and_nothing_runs`, `test_no_session_is_a_401`); `test_checkpoint_service_postgres.py` (`test_a_mentor_of_another_course_gets_not_found_and_changes_nothing`, `test_another_courses_mentor_cannot_download`, `test_draft_for_a_lesson_of_another_course_is_not_found`) | — |
| SEC-05 Uploads | Not applicable: FR-V-14 adds no upload | — | — |
| SEC-06 No extra personal data | Met (read): the table holds question text and the approver's pseudonymous `sub`; no name or email is stored | `docs/data-map.md` (checkpoint row) | Questions are drafted from lecture text: made-up or test lessons only in the lab |
| SEC-07 Data sent to a model | The chapter's transcript text goes to the lab model through `libs/model_interface`; no audio. The lab uses the local provider, so nothing left the lab. A hosted provider is not approved for real recordings | `docs/data-map.md`; design 15.7; the lab run | A hosted provider stays unapproved for real lectures |
| SEC-08 Dependencies scanned | Met on `6a674cfc`; FR-V-14 added no Python or JavaScript dependency | Section 3 | — |
| SEC-09 CSRF and Origin | Met (read): edit, approve and draft check the header and the Origin; the download is a read-only GET | `test_a_change_without_the_csrf_header_is_refused_and_nothing_runs`, `test_the_download_is_a_get_and_needs_no_csrf_header` | — |
| EXT-07 Learner launches refused | Met (read): a learner gets 403 on every checkpoint route, including the download | `test_a_learner_cannot_download_and_nothing_runs` | — |
| A7 rule 5 AI output is a draft | Met (read) and run: a question reaches Moodle only through the mentor's approval; the zip holds approved chapters only; the cue exists only for an approved chapter; editing an approved chapter returns it to draft. Run (30 December): a draft was absent from `cues.json` and the zip, an edited chapter lost its cue and left the zip, approving twice changed nothing | `modules/video/tests/checkpoint_cues`, `checkpoint_download`; the lab run in `docs/releases/r5.md` | The page has no "Edit again" button yet (the service does it) |
| Model text is data | Met (read): the transcript is data, not instructions; model text is stored and written as text, never as HTML; a link in any field is refused, and every form of link is dropped when drafting; code a lecture teaches is not taken for a link. Run: 0 of the drafted questions held a web address | `test_checkpoint_questions.py` (`test_a_link_in_any_field_is_refused`, `test_markup_is_kept_as_text_because_every_place_that_shows_it_escapes_it`); `test_checkpoint_step.py` (`test_sql_and_html_in_a_question_stay_as_text`, `test_every_form_of_link_is_left_out`); `libs/h5p/tests/test_question_set.py` (`test_model_text_is_written_as_text_never_html`) | — |
| Media paths | Met (read): the idnumber and relative paths only, no URL and no full path in the zip or in `cues.json` | `test_no_url_and_no_full_path_is_written` | — |

## 2. Gaps and assumptions

1. **The new table needs its own database grant** for the restricted `video` account. A missing grant stopped the page on the
   lab until it was added. It is in the Video README (section 3). The grant was applied on the lab and seen
   (`video=arwd/…` on `video.checkpoint`); it is not tried on any other copy.
2. **`shared/0005_lti_session` was applied to the lab database** with the Video migrations, because `db_migrate up` applies
   every area. It is the gateway's table (empty). The gateway owner has been told and asked for it to stay in place.
3. **The lab gateway session returned the mentor's name and email** to the signed-in mentor in `GET /lti/session`. This is
   expected: the lab gateway is on the in-memory session store (allowed for the lab only), while the PostgreSQL store drops both
   before saving. Confirmed on 30 December: `GATEWAY_DATABASE_URL` is empty in the running gateway (only whether it is set
   was checked, not its value). The data goes only to the person it belongs to. Not Video's code.
4. **The feature is off by default** (`FEATURE_CHECKPOINTS=false`). With it off the routes do not exist (tested) and the worker
   takes no checkpoint jobs. It is switched on, on the lab, only.
5. **Model quality is not a security control.** A wrong word from a caption error can reach a question; the mentor's review is
   what stops it (design 15.7). In the lab run one of about 75 questions was edited and none was dropped; this is not a test of
   the model.
6. **Not checked at all:** rate limits and a penetration test, as for Release 3.

## 3. Dependency and secret scan

From the CI run of `main` `6a674cfc` (30 December 2026, workflow `ci`,
[run](https://github.com/narenccode/learnops/actions/runs/52722006091)); all jobs `checks`, `database` and `video-demo` passed:

| Check | Result |
|---|---|
| `pip-audit` on the pinned Python requirements | Passed (step "Audit all pinned Python requirements for known vulnerabilities") |
| JavaScript: lock file install, `npm audit --audit-level=critical`; licence of every package (PRD C-11) | Passed |
| `gitleaks` over the whole history | Passed (step "Secret scan (gitleaks, whole history)") |
| Open Dependabot alerts (GitHub API, 30 December) | 0 |

**Not scanned:** the base container images, PostgreSQL, `tusd`, the speech and model images, and the pinned ffmpeg build, as for
Release 3.
