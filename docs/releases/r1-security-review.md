# Release 1 security review (PRD A13, D2 item 6) — first pass

**Not an approval.** A first pass by the release owner (Student 2) over their own module and
`libs/lti`, on 11 December 2026, by reading code and tests. It needs a second person. Parts that are not
merged are read from their pull requests; parts that are not built are not reviewed.

| Item | What was found | State on 11 December |
|---|---|---|
| SEC-01 LTI launch validation | `libs/lti/launch.py` (merged) has tests for signature, algorithm, issuer, audience, `azp`, nonce, state, replay, expiry and deployment. The independent review of ADR 0001 condition 2 is recorded as met | Met in code; **a launch from a live Moodle is not verified** |
| SEC-02 authorisation | The gateway checks tool and course on `/lti/session`; learners are refused. Stored runs are read only with issuer and course (#355) | **Open:** the checker web API is not built, so no checker request is authorised yet |
| SEC-03 service-account token | The checker code on `main` does not use `libs/moodle_ws` or a token | **Open:** review the harness when it is proposed |
| SEC-04 sandbox | Module 3 | Not in Release 1 |
| SEC-05 uploads | The `.mbz` reader (#351) reads XML into memory only, with entry and size limits, refuses links and unsafe paths, and refuses a document type. **This review found that a UTF-16 file passed the document-type check; fixed in 7d82fff on #351** | **Open:** the upload route (size at receipt, content type check, storage place) is not built |
| SEC-06 personal data | Gateway and test accounts are in `docs/data-map.md`. The database session store (#363) keeps no name or email. Role-test screenshots go to a folder only its owner can open (#360) | Met for what exists |
| SEC-07 data sent to AI | The checker sends nothing to an AI service | Not applicable |
| SEC-08 dependencies | `pip-audit` on the three pinned requirement files: no known vulnerabilities | Met on 11 December; repeat at release |
| SEC-09 CSRF and cookies | Cookies are `Secure`, `HttpOnly`, with `SameSite` as ADR 0001 §8 says. The CSRF token and check are in #361 | **Open:** no web API calls the check yet |

## Also noted

- Pending logins and used nonces are held in the gateway's memory, so a restart forgets which nonces were
  used. A login in progress is lost with them, so an old launch cannot be replayed against it.
- The login route has no rate limit; a script could fill the pending-login list and push out a real one.
