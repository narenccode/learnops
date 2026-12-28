# Release 2: Studio security items (PRD §A13) and dependency scan (§D2 item 6)

**Status: prepared by the Studio owner (Student 1) for review. Not a guide approval.** Written 22 December 2026 against
`main` `b25d836b`. It covers Studio (`modules/studio`) and what Studio uses from `libs/`; the gateway is the gateway
owner's. Work that is not on `main` is not counted.

"Met" means there is code and a test on `main`. "Checked by hand" means a person tried it on the lab (21 and 22
December); that is not a harness result and the guide has not accepted it.

## 1. PRD §A13, item by item (Studio)

| ID | Position on `main` | Evidence | Open |
|---|---|---|---|
| SEC-01 LTI launch validated | Not Studio's code: the gateway (`libs/lti`) validates the launch. Studio trusts only the gateway's session answer and refuses anything else | `test_studio_session.py` (an ended session, a session for another tool, a gateway that is down or odd: refused or 503, never allowed) | The gateway owner's review of SEC-01 |
| SEC-02 Authorisation per request | Met. Role and course come from the gateway session on every route; a learner, another course's mentor and a missing session are refused; the course link is read from `shared.course_link` by issuer and context id | `test_studio_session.py`, `test_course_access.py`, `test_studio_activity_web.py`, `test_studio_packages_web.py`, `test_studio_builds_web.py`. Checked by hand: a student launch is refused (`launch_role`); from course 2 none of course 70's packages show, and a course 70 package id answers "not found" (22 December) | Not exercised by the harness |
| SEC-03 Moodle service token | Studio calls no Moodle web service and holds no Moodle token | No use of `libs/moodle_ws` in `modules/studio/studio` | — |
| SEC-04 Untrusted learner code | Not applicable (grading) | — | — |
| SEC-05 Uploads | Met for the zip and the backup. Size, unpacked size and file-count limits (`STUDIO_MAX_*`); unsafe names, links and special files, encrypted entries, other compression, a name that is not what it claims and deeply nested names are refused; a file that is not a zip is refused by content. A backup is read for its description files only and held in memory as `.xml` only; learner data in it is never opened. Packages are kept in Studio's own storage folder, never in a web root; the pages mount serves only the built front-end folder. Text of a preview is cleaned and shown in a frame with no script; the pages carry the shared security headers | `test_package_zip.py`, `test_package_members.py`, `test_reverse_import.py` (unsafe member, link, duplicate, entry limits), `test_page_html.py`, `test_studio_web.py` (pages and headers), `test_studio_imports_web.py` | **Virus-free assumption** (section 2, item 1). Headers and limits are tested in code, not measured on the deployed site |
| SEC-06 No extra personal data | Met for what exists: Studio stores the pseudonymous LTI `iss` and `sub` of whoever saved a version, asked for a build or an import, and the course context id. No name or email. Test data only on the lab | `docs/data-map.md` (Studio rows); the log field allow-list (`test_studio_logs.py`) | A backup made with user data holds personal data until the import ends (data map); the upload is removed afterwards |
| SEC-07 Data sent to a model | Not applicable in Release 2: Studio makes no model or speech call (no use of `libs/model_interface`). The AI practice drafts (FR-S-12) are a stretch item, not built | No use of `libs/model_interface` in `modules/studio/studio` | Review again if FR-S-12 is built |
| SEC-08 Dependencies scanned | Met on this commit | Section 3 | Repeat on the release tree |
| SEC-09 CSRF, secure cookies | Met for every state-changing route (save an activity, create a package, request a build, import a backup): the gateway's CSRF token plus a same-origin check, and the text and token are never logged. Cookies are set by the gateway, not Studio | `test_studio_activity_save_web.py`, `test_studio_packages_create.py`, `test_studio_builds_web.py`, `test_studio_imports_web.py`, `frontend/src/api.test.ts` | Cookie flags are the gateway's |

## 2. Gaps and assumptions to decide before the release

1. **No virus scanning.** Studio does not scan an uploaded zip or backup for malware. SEC-05 asks for this assumption to be
   written down: only mentors and administrators of the launch course can upload; the files are only read (unzipped
   under the limits above, parsed as text and XML), never run; a backup's learner data is never opened. For the guide to
   accept or change.
2. **Nothing here has had an independent security review or a penetration test.** The tests show the checks exist; they
   do not show there is no way round them.
3. **Deployed run.** Studio runs on the lab tools server behind the gateway and an nginx snippet with a 50 MB body limit,
   the same number as `STUDIO_MAX_UPLOAD_MB=50`. **nginx's limit must never be lower than the setting**, or an upload fails
   with a proxy error instead of Studio's own message; raise both together.
   The limits, the headers and the refusals were exercised in tests and, for the launch, the learner refusal and the
   other-course refusal, by hand. The headers and the upload limits were not measured on the deployed site.
4. **Operations on the tools server (OPS-06).** Studio has its own database logins with the README's grants only; their
   passwords are in the `.env` of one account on that server, never in the repository. One temporary nginx line
   (`return 308`) sits in Studio's snippet until the image with #590 is deployed.
5. **Audit entries** (OPS-06) are written with each new version, build request and import request (ids only).

## 3. Dependency scan (SEC-08)

Run on 22 December 2026 on `main` `b25d836b`:

| Scan | Result |
|---|---|
| `pip-audit -r requirements.txt -r requirements-dev.txt` (run by hand; CI runs it on every pull request) | No known vulnerabilities found |
| `npm audit --package-lock-only --omit=dev` in `modules/studio/frontend` (CI runs `npm audit --audit-level=critical`) | Found 0 vulnerabilities |
| Licence check of JavaScript packages (`.github/scripts/check_js_licences.py`) | Run by CI on every pull request; not run by hand here |

Repeat all three on the release tree before a tag.
