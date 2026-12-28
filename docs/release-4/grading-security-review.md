# Release 4, Grading: security items (PRD §A13) and dependency scan (PRD §D2 item 6)

**Status: prepared by the Grading owner (Student 3) for review. Not independently reviewed, not a guide approval, and it does not
freeze Release 4.** Only the guide freezes and tags a release (`docs/RELEASING.md`). Written 23 December 2026 against `main` `3ff3f0a9`; the dependency scan and the evidence below were repeated on 28 December 2026 on `main` `1e18b47b` (24 commits later).
The positions below come from the tests and files named; "met (tests)" means a named test passes on `main`, not that anyone else has read the
code. The sandbox host's own review (Q64) is a separate record and is **not done**. Scope: Grading only (`modules/grading`, and the shared
libraries it uses). Studio, Checker and Video record their own.

## 1. PRD §A13, item by item

| ID | Position for Grading in Release 4 | Evidence | Not checked |
|---|---|---|---|
| SEC-01 LTI launch validated fully | **Met in `libs/lti`**, not reimplemented in Grading; the gateway refuses a launch from another browser and an unknown target, and a learner role launch is refused (EXT-07, seen on the lab on 22 Dec: `403`) | `libs/lti/gateway/tests/test_gateway.py` (`test_launch_from_another_browser_is_refused`, `test_unknown_tool_is_refused_before_verification`), the lab row in `docs/releases/r4.md` | A full independent review of `libs/lti`; real Moodle claims beyond the lab course |
| SEC-02 Authorisation on every request | **Met (tests).** A course route needs a checked mentor or administrator principal; a course that was not launched or has no link is not found (404) or refused with what to do; the same course number on another site is not this course; a learner never reaches a course; no database is a 503 | `modules/grading/tests/test_web_course_access.py` (for example `test_any_other_course_is_not_found_before_the_table_is_read`, `test_a_learner_never_reaches_a_course`, `test_the_same_course_number_on_another_site_is_not_this_course`), `test_grading_web.py` (`test_no_cookie_is_a_401_in_the_error_shape`) | Every route walked by someone other than the author (T15, T16 are planned as a whole-route walk) |
| SEC-03 Service-account token only with the B4 capabilities, only in the environment | **Partly.** No token is in the repository; configuration is by environment variables with placeholders in `.env.example`; the token wrapper never prints its value and no formatting style shows it. The capability list on the lab is recorded for the read side only | `libs/moodle_ws/tests/test_redaction.py` (`test_a_token_never_prints_its_value`, `test_only_reveal_returns_the_value`), `libs/moodle_ws/tests/test_hardening.py` | The write capabilities on the lab (the Grading write worker has not run against the lab Moodle); a secret scan of the lab VM's files |
| SEC-04 Untrusted learner code only in a sandbox | **NOT MET.** The sandbox image, its worker and every check that runs learner code are not built, and **no learner code runs anywhere** (guide, 20 Dec 2026: repository checks stay disabled until the independent review is complete). Only fixed helper programs and database functions exist (#602, #605, #608). The check configuration schema added since (`grading/check_config.py`, #448) only parses and validates a configuration; it runs nothing | `docs/releases/r4.md`, design §9.2 | Everything about running code: A4 and tests T27 to T32 and T43 to T50 are not run. Sign-off 1 and 2 of Q64 are not given |
| SEC-05 Uploads | **Not applicable to Grading as an upload path**: the module receives no uploads. The only file fetched from Moodle is a report, capped, checked as text and kept only as a capped, scrubbed excerpt (decision on Q34); never executed or served | design §9.1 (SEC-05 row), `docs/releases/r4.md` (FR-G-01) | A fetch with real report files on the lab (no fetch with data has run on the review pages) |
| SEC-06 No personal data beyond LTI; test data only | **Met by design, test data only in the lab.** Learner identity inside Grading is `learner_ref`; the mentor's LTI `sub` is pseudonymous; the module rows are in the data map. The timing study's recording sheet takes only labels (`mentor-01`) and B8.4 ids (`s001`) and refuses names and text (`modules/grading/tests/test_timing.py`, `test_names_and_text_cannot_be_written_as_identifiers`) | `docs/data-map.md` (Grading rows), `docs/design/grading.md` §9.1 | SEC-06 names LTI only, while B4 data goes beyond it: raised for the guide in design §12.2 and still open |
| SEC-07 Data sent to a hosted AI API limited and documented | **Partly.** The data map names what a grading call sends (the prompt, the marking table, the submission excerpts), test data only; B8.5 data never goes to a hosted API (decision 0011); the spend guard refuses a call that could pass the cap (#586, #609); the hosted key is read from the environment only. The owner's provider is Gemini (decision 0033) | `docs/data-map.md` (model interface row), `libs/model_interface/tests/`, `docs/decisions/0033-hosted-model-provider.md` | No real hosted grading call has been made; the framing was measured on two requests only (README); the `google-genai` licence check is recorded in the decision |
| SEC-08 Dependencies scanned in CI; no known critical vulnerability at release | **Met; see section 2** | CI step `pip-audit`, section 2 | A scan on the day of the tag |
| SEC-09 CSRF protection and secure, same-site cookies | **Met (tests).** A state-changing request needs the CSRF token and the Origin header; the token differs per session; the session cookie is SameSite=Lax (a code comment explains the choice); a refused login leaves the state cookie alone | `modules/grading/tests/test_grading_web.py` (`test_the_csrf_token_differs_per_session`), `test_web_write_route.py` (the write route refuses a request without the CSRF header or with a foreign Origin: `403`), `test_grading_smoke.py` (`test_the_session_goes_as_the_cookie_and_the_change_carries_csrf_and_origin`), `test_web_approve_route_postgres.py` | A browser walk on the three screen profiles with a real session (T18, T19 are not run); the `Secure` attribute behind the lab's TLS proxy was not inspected |

## 2. Dependency scan (PRD §D2 item 6)

Repeated on 28 December 2026 on `main` `1e18b47b`, on a laptop (Windows, Python 3.14, Node 20), not on the CI runner. The first run, on 23 December 2026 on `3ff3f0a9`, found the same: nothing. What is new since then is a fourth front end, `modules/checker/frontend` (Akshita and Shraddha's module), which the repository scan now covers:

| Check | Result |
|---|---|
| `pip-audit` 2.10.1 on `requirements.txt` (24 pins), `requirements-dev.txt` (10) and `requirements-video-demo.txt` (4), with their dependencies | **No known vulnerabilities found** |
| `npm audit --package-lock-only --audit-level=critical` in `modules/grading/frontend`, `modules/studio/frontend`, `modules/video/frontend` and `modules/checker/frontend` | **0 vulnerabilities** in each |
| `python .github/scripts/check_js_licences.py` (PRD C-11) | **Passes** (exit 0). 221 packages in each of the four lock files; no GPL, AGPL, missing or unclear licence. `lightningcss` and its platform builds are MPL-2.0 (allowed only unmodified; they are not modified) |
| Python pins carry a licence comment | 38 of 38 requirement lines have one; the four hosted-provider SDKs (`groq`, `google-genai`, `mistralai`, `openai`) are Apache-2.0 |
| Open Dependabot alerts (GitHub API) | 0 |

**Limits:** a vulnerability database answers for the day it is asked; the scan must be repeated on the release candidate. `pip-audit` reports known
vulnerabilities only, not malicious packages. A lock file's resolved versions were audited, not what is installed in the Docker image; the image's base layers were not scanned.

## 3. What this record does not claim

- It is **not** the independent review of the sandbox host (Q64) and says nothing about it beyond SEC-04 being not met.
- It is not a penetration test. The route authorisation, the cross-course access walk (T15, T16) and the XSS and CSP checks (T19) have not been done by a second person.
- Two exit criteria stay open: criterion 6 is met for the dependency scan and **not done for the security review by someone other than the author**.
