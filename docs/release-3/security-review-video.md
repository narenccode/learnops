# Release 3: Video security items (PRD §A13) and dependency scan (§D2 item 6)

**Status: prepared by the Video owner (Student 4) for review. Not a guide approval.** Rewritten 24 December 2026 against
`main` `c1aa83e5`; it replaces the text of 14 and 15 December. Checked again on 28 December against `main` `e1ec8e16`: the
Video changes since are the chapters step reading the length of `720p.mp4` (with the same ffprobe input limits as the other
steps), the default chapters budget, and page text and styles; no route, upload check, session or log field changed. The
scan in section 3 is from that commit.

"Met (read)" means there is code, usually with a test, on `main`. "Run" means it was also seen on the lab.

## 1. PRD §A13, item by item (Video)

| ID | Position | Evidence | Open |
|---|---|---|---|
| SEC-01 LTI launch validated | Not Video's code (`libs/lti`) | Not reviewed here | The gateway owner's review |
| SEC-02 Authorisation per request | Met (read): role and course come from the gateway session; another course's lesson is "not found"; uploads are checked before each request reaches `tusd` | `tests/status`, `tests/review`, `tests/lessons`, `tests/uploads/test_upload_auth_route.py` | — |
| SEC-03 Moodle service token | Video calls no Moodle web service | No use of `libs/moodle_ws` in `modules/video/video` | — |
| SEC-04 Untrusted learner code | Not applicable (Grading) | — | — |
| SEC-05 Uploads: size | Met (read): at most 4 GB, in the upload check and in `tusd -max-size`; a deferred size is refused. Run (lab, 28 December): 700 MB through a 100 MB limit, with one reload | `tests/uploads`; release notes | — |
| SEC-05 Uploads: type | Met (read): first bytes checked, then ffprobe over the whole file; every ffmpeg call allows only the `file` protocol and MP4, MOV, Matroska and WebM | `tests/uploads/test_upload_checks.py`, `tests/transcode/test_input_limits.py` | The Matroska byte check is a first filter only |
| SEC-05 Not served before processing | Run (lab, 22 December): only `courses/` files of type mp4, jpg, png and vtt are served; `raw/` and `tus/` answer 404 | Proxy configuration on the lab | The proxy is not part of the repository |
| SEC-05 Virus scanning | **Not done.** Written down (#591): only mentors and administrators are trusted to upload | Video README, `docs/data-map.md` | For the guide to accept at the gate |
| SEC-06 No extra personal data | Met (read): the pseudonymous LTI `sub`, issuer and course id | `docs/data-map.md`; the log field allow-list | Lectures hold voices and faces: test recordings only |
| SEC-07 Data sent to a model | The lab uses the `local` providers, so no audio or transcript left the lab | `docs/data-map.md`; decisions 0011, 0031, 0032 | A hosted provider is not approved for real recordings |
| SEC-08 Dependencies scanned | Met on `e1ec8e16` | Section 3 | — |
| SEC-09 CSRF and Origin | Met (read): every state-changing route checks the header and the Origin, each with a refusal test | `tests/lessons`, `tests/review`, `tests/status`, `tests/uploads` | — |
| SEC-09 Session cookie | Set by the gateway: `__Host-`, `Secure; HttpOnly; SameSite=Lax` | `libs/lti` (read) | — |

## 2. Gaps and assumptions

1. **No virus scanning** (above).
2. **Media signing is `none`:** anyone who knows or guesses a media path can open the file (design section 9).
3. **The speech and model services have no sign-in.** Their protection is an internal network that only the worker shares, with no published port.
4. **`video-upload-hooks` must never be published.** It publishes no port in `compose.yaml`; its finish and stop calls carry no session.
5. **Database permissions:** the account and grants in the README are read from the code and not tried. On the lab, a
   database Compose file held the password of the database owner account (`learnops`, not the account Video connects with,
   which has a different password). It was readable by other users on that server until 22 December, and a lab database
   password had also appeared in two screenshots (issue 112). **Done:** the file is `chmod 600`, and the owner account's
   password was changed on 24 December. Checked: the old password, taken from the database container's settings, worked
   before the change and is refused after it. None of the module containers connects as that account, so no service was
   updated or restarted. The file still holds the old, dead password. Video's own
   account (`video`) password was also changed on 24 December, whether or not the screenshots showed it: the old one is
   refused, the new one is accepted, the four Video containers that use it were restarted, and the lesson list loads from
   the database. No other module uses that account. **Not known:** whether anyone used either old password before the
   changes.
6. **Not checked at all:** rate limits and a penetration test.

Also in place: programs are started as argument lists with a time limit, never through a shell; each job step receives only
its own settings; failure reasons hide addresses; YAML is read with a safe loader; the image runs as a non-root user; web
ports are published on localhost only.

## 3. Dependency and secret scan

From the CI run of `main` `e1ec8e16` (28 December 2026, workflow `ci`,
[run](https://github.com/narenccode/learnops/actions/runs/52280425802)):

| Check | Result |
|---|---|
| `pip-audit` on the pinned Python requirements | No known vulnerabilities found |
| Video pages: lock file install, `npm audit --audit-level=critical` | 0 vulnerabilities |
| `gitleaks` over the whole history | 792 commits scanned, no leaks found |
| Open Dependabot alerts (GitHub API, 28 December) | 0 |

**Not scanned:** the base container images, PostgreSQL, `tusd`, the speech and model images, and the pinned ffmpeg build
(LGPL, decision 0026; not decided for real learners).
