# Release 1 security review (PRD A13, D2 item 6): first pass, updated 24 December 2026

**Not an approval.** A first pass by the release owner (Student 2) over their own module and
`libs/lti`, by reading code and tests (11 December; updated 15 December after the web API, upload
intake and worker merged). A second person has read the items named below. Parts that are not merged are read from their pull
requests; parts that are not built are not reviewed.

| Item | What was found | State on 24 December |
|---|---|---|
| SEC-01 LTI launch validation | `libs/lti/launch.py` has tests for signature, algorithm, issuer, audience, `azp`, nonce, state, replay, expiry and deployment. The independent review of ADR 0001 condition 2 is recorded as met | Met in code; live launches checked on the lab (17 to 22 December) |
| SEC-02 authorisation | The gateway checks tool and course on `/lti/session`; learners are refused. Stored runs are read only with issuer and course (#355). The checker web API (#405) checks the session and the course on every route | Met in code and tests; a mentor is accepted and a learner refused through a live launch |
| SEC-03 service-account token | The checker code on `main` does not use `libs/moodle_ws` or a service token (searched on 15 December). The harness (#425) works through the browser with the fixed test accounts | Nothing to review on `main`; review the harness when it is merged |
| SEC-04 sandbox | Module 3 | Not in Release 1 |
| SEC-05 uploads | The `.mbz` reader (#351) reads XML into memory only, with entry and size limits, refuses links and unsafe paths, and refuses a document type. The upload route (#388, #405) checks size, refuses chunked bodies and unreadable forms, and removes leftovers. The web page (#613) is served with the shared security headers | Met in code and tests; tried on the lab with small backups, not at scale |
| SEC-06 personal data | Gateway, run storage and test accounts are in `docs/data-map.md`. Role-test screenshots go to a folder outside the repository that only its owner can open (#360). Backups carry the lab's private address and are kept out of Git | Met for what exists |
| SEC-07 data sent to AI | The checker sends nothing to an AI service | Not applicable |
| SEC-08 dependencies | 24 December: `pip-audit` on the three pinned requirement files and `npm audit` on `modules/checker/frontend`: no known vulnerabilities | Clean |
| SEC-09 CSRF and cookies | Cookies are `Secure`, `HttpOnly`, with `SameSite` as ADR 0001 §8 says. The CSRF token is derived from the session cookie and checked on every state-changing route (#361, #405) | Met in code and tests |

## Second reader (PRD D2 item 6)

Akshita (Student 1, `Akshita21-09`), 24 December 2026, in the review of #620 (head `ff94f65`), with help from Claude
Code. Read against `main`: SEC-03 (no service token in the checker), SEC-05 (the `.mbz` reader refuses a document type;
the upload route refuses chunked bodies), SEC-09 (cookie attributes as ADR 0001 §8.1) and the two open items below
(logins held in memory, no login rate limit). The dependency scans were not rerun by the second reader.

## Also noted

- The gateway writes `shared.course_link` (#592): the flag is off by default; on the lab it uses a database role
  that can only SELECT and INSERT on that table and a read-only Moodle token, on the guide's conditions (#112).
- Pending logins and used nonces are held in the gateway's memory (until #363 merges), so a restart
  forgets which nonces were used. A login in progress is lost with them, so an old launch cannot be
  replayed against it.
- The login route has no rate limit; a script could fill the pending-login list and push out a real one.
