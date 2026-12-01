# Release 0: security items (PRD §A13) and dependency scan (PRD §D2 item 6)

**Status: prepared by the Release 0 release owner (Student 2, integration lead) for review. This is not a
guide approval and does not freeze Release 0.** Only the guide freezes and tags a release
(`docs/RELEASING.md` steps 5 and 6). Written 28 November 2026 against `main` `7ea0550`, and the checks in section 2 re-run on 29 November 2026 on `main` `4b982b0`; the three requirements files are unchanged between the two.

PRD §D2 item 6 asks that "security items for the release are reviewed (A13), dependency scan clean". Release 0
has **no running service** (no web application, database or compose file), so most §A13 items describe
behaviour that does not exist yet. This record says, item by item, what applies to Release 0, what evidence
there is, and what is **not** checked. "Not applicable" means the behaviour is not in Release 0; it does not
mean the item is satisfied for the release that adds it.

## 1. PRD §A13, item by item

| ID | Release 0 position | Evidence | Not checked |
|---|---|---|---|
| SEC-01 LTI launch validated fully | **Not in Release 0.** `libs/lti` belongs to the first release that uses it (PRD §D1). The contract and the library decision exist | B3 contract `contracts/lti-launch.v1.md` and examples; ADR `docs/decisions/0001-lti-library.md` (option A, PyJWT; guide, 20 Nov); `PyJWT` and `cryptography` pinned and in the CI audit (#227) | No launch code runs; the four-role Moodle 5.3 launch check is required before the first release that uses `libs/lti`. **Release 1 items (guide, [issue #112, comment 7284447125](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125), 30 Nov 2026):** the independent review of `launch.py` (ADR 0001 condition 2, recorded in #282) found five points, all open: A, a non-ASCII state or nonce gives an error instead of a refusal (`launch.py` and the gateway, which returns HTTP 500); B, section 12 and the code differ on when state and nonce are used up (section 0 wins); C, the gateway does not yet refuse to start with the in-memory store outside a lab setting; D, the pending-login list has no size limit (advice); E, no test fails without the required `iat` or the used-nonce check. The lab has **no HTTPS yet** |
| SEC-02 Authorisation per request from the LTI session | **Not applicable**: no request handling in Release 0 | Role mapping is specified in B3 | Everything runtime |
| SEC-03 Service-account token: only the B4 capabilities, stored only in the environment | **Partly.** No token is stored anywhere in the repository; `.env.example` holds placeholders (`CHANGE_ME`). `libs/moodle_ws` (token wrapper, redaction, allow-list) is on `main` with tests but belongs to a later release | CI secret scan (gitleaks, whole history) and `detect-private-key` hook pass on `main`; `docs/release-0/a11-lab-readiness.md` records that a dedicated service account with a token exists on the 5.3 lab site | That the lab account's capabilities equal the B4 list was not checked by this record (the B4 Moodle 5.3 lab results and the guide's decisions were merged in #251 on 28 Nov; B4 froze at that merge (decision 0018), and its contract file says Frozen since #278 merged on 30 Nov 2026). The lab service account: `docs/release-0/a11-lab-readiness.md` records two roles on 24 Nov; decision 0019 records, as the guide lists it (guide, [issue #112, comment 7284447125](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125), 30 Nov 2026), that the built-in role was removed on 25 Nov, a six-capability role was used, and both tokens were deleted. **The account's state since then is not checked**); the token was not read or recorded |
| SEC-04 Untrusted learner code only in a sandbox | **Not applicable**: grading is Release 4 | Sandbox design in `docs/design/grading.md` | No sandbox exists |
| SEC-05 Uploads: size limit, type by content, stored outside a web root | **Not in Release 0.** The only upload-like code is the limited Lesson Processor demo (`modules/video/demo`, PR #129, decision 0013), not part of the freeze | Its own tests, including `test_media_security.py`, run in the CI `video-demo` job with skips forbidden | This record did not assess the demo's upload handling |
| SEC-06 No personal data beyond LTI; test data only | **Applies.** The test data sets other than B8.5 are recorded as fictional or synthetic (B8.1 to B8.4 and B8.6). **B8.5 is different: it holds actual lecture recordings** with reference transcripts, recorded with written consent or openly licensed (PRD B8.5); the consent or licence basis is recorded separately, per lecture, in decisions 0004 and 0011. `*.mbz`, media and `.env` are ignored by Git | `.gitignore`; `testdata/README.md`; B8.5 consent lines and data handling in decisions 0004 and 0011 (the recordings stay in the lab; the guide accepted the owner's statements on 23 Nov); whole-history secret scan | Consent and speaker briefing are the owners' statements and are not independently verified; no scan for personal data in text files was run. **The B8.1 and B8.3 `.mbz` releases carry the lab's address** (accepted for B8.1 in decision 0009 and, the same way, for B8.3, because it is a lab host and test data: guide, [issue #112, comment 7284447125](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125), 30 Nov 2026); the `ck-11` file carries the shared admin's display name ("Admin User", Moodle's default) and user id 2 (accepted, issue #256, item 3) |
| SEC-07 Data sent to a hosted AI API limited and documented | **Not applicable**: no model call is made in Release 0; `MODEL_PROVIDER` defaults to `local` in `.env.example` | `docs/data-map.md`; `libs/model_interface` (a later release) refuses the fake provider outside `LEARNOPS_ENV=test` | The hosted path is not exercised |
| SEC-08 Dependencies scanned in CI; no known critical vulnerability at release | **Applies.** See section 2 | CI step `pip-audit` on every pull request; clean run in section 2; 0 open Dependabot alerts returned by the GitHub API on 28 Nov | `pip-audit` covers Python packages only; the CI also downloads `gitleaks` (pinned, SHA-256 checked) and installs `ffmpeg` from Ubuntu's archive, which are not scanned |
| SEC-09 CSRF protection, secure cookies | **Not applicable**: no web application | None | Everything runtime |

Two further Release 0 facts relevant to security: the CI runs on every pull request (`pre-commit`, secret
scan, `pip-audit`, `mypy libs`, contract validation and tests), and `.github/CODEOWNERS` names the reviewers.
**Branch protection**, as the guide stated it (guide, [issue #112, comment 7284447125](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125), 30 Nov 2026; I did not open the settings page): ruleset `protect-main` requires a pull request, one approval, a code-owner review, last-push approval and the `checks` status (pre-commit, mypy, contract validation, tests, gitleaks and pip-audit); it blocks branch deletion and force-push; admins can bypass only by merging a pull request; secret scanning with push protection and Dependabot security updates are on.

## 2. Dependency scan and licences

Run on 28 November 2026 in a **new** Python 3.12.16 virtual environment (created for this check, outside the
repository), on `main` `7ea0550`, with network access to PyPI:

| Check | Command | Result |
|---|---|---|
| Install | `pip install -r requirements.txt -r requirements-dev.txt -r requirements-video-demo.txt` | succeeded (58 distributions, direct and transitive) |
| Consistency | `pip check` | "No broken requirements found." |
| Known vulnerabilities | `pip-audit -r requirements.txt -r requirements-dev.txt -r requirements-video-demo.txt` (the CI command) | "No known vulnerabilities found" |
| Types | `mypy libs` | no issues in 120 source files |
| Contract examples | `python libs/contracts/validate_examples.py` | 26 examples, 10 schemas: 26 passed, 0 failed |
| Tests | `pytest -q` | 5743 passed, 3 skipped, 2 warnings (not investigated); `.github/scripts/tests`: 88 passed |
| Format, lint, secrets | `pre-commit run --all-files` (as the CI runs it, `gitleaks` skipped locally) | all hooks passed |

CI on `main` was green for `7ea0550` (28 November 2026) and for `4b982b0` (29 November 2026), workflow `ci`.

**Re-run on 1 December 2026 on the release pull request's tree (`041a533`, which includes `main` after decision 0023; only this record changed after it).** A new Python 3.12.16 virtual environment, outside the repository, with network access to PyPI: the same install (`requirements.txt`, `requirements-dev.txt`, `requirements-video-demo.txt`) succeeded; `pip check`: "No broken requirements found."; `pip-audit` with the CI command: "No known vulnerabilities found"; `mypy libs`: no issues in 124 source files (`mypy` and `pre-commit` installed unpinned, as the CI does); `python libs/contracts/validate_examples.py`: 26 examples, 10 schemas, 26 passed, 0 failed; `pytest -q`: 5883 passed, 3 skipped, 2 warnings (not investigated); `.github/scripts/tests`: 88 passed. This run is on a Linux (WSL) machine; the licence table below was read on 28 November and was not re-read.

### Licences (root `CLAUDE.md` §2 rule 10 and PRD C-11)

Read from each installed package's own metadata. Allowed: MIT, BSD, Apache-2.0, ISC, PSF-2.0 and similar;
LGPL or MPL-2.0 only unmodified; no GPL or AGPL. **No GPL, AGPL or LGPL package is installed.** This covers **Python packages only**. The video demo uses ffmpeg with `libx264` (GPL), a narrow exception recorded in decision 0013. The CI installs `pre-commit`, `mypy` and `pytest` **unpinned** (`.github/workflows/ci.yml`), and the pre-commit hooks are: `pre-commit-hooks` (check-yaml, check-json, check-toml, end-of-file-fixer, trailing-whitespace, check-added-large-files, detect-private-key, no-commit-to-branch), `ruff` (ruff, ruff-format) and `gitleaks`.

| Licence | Packages |
|---|---|
| MIT / MIT-0 | annotated-doc, annotated-types, anyio, attrs, cffi (MIT-0), charset-normalizer, fastapi, filelock, h11, iniconfig, jsonschema, jsonschema-specifications, markdown-it-py, mdurl, packageurl-python, pip-requirements-parser, platformdirs, pluggy, pydantic, pydantic_core, PyJWT, pyparsing, pytest, PyYAML, referencing, rich, rpds-py, tomli, tomli_w, typing-inspection, urllib3 |
| BSD-2-Clause / BSD-3-Clause | boolean.py, click, httpcore, httpx, idna, pycparser, Pygments, starlette, uvicorn |
| Apache-2.0 (or dual with BSD) | CacheControl, cryptography (Apache-2.0 OR BSD-3-Clause), cyclonedx-python-lib, license-expression, msgpack, opentelemetry-api, packaging (Apache-2.0 OR BSD-2-Clause), pip_api, pip_audit, py-serializable, requests, sortedcontainers, types-jsonschema, types-PyYAML, tzdata |
| PSF | defusedxml (PSFL), typing_extensions (PSF-2.0) |
| **MPL-2.0** | **certifi** |

`certifi` (MPL-2.0) is allowed only unmodified. It is a transitive dependency of `httpx` and `requests` (the
video demo's test client and `pip-audit`), is not vendored or edited in this repository, and is not in
`requirements.txt`. The licence names are as the packages declare them; no legal review was done.

### Limits of this record

- Metadata can be wrong or missing; two packages declare only "Apache Software License" without a version
  (`pip_api`, `pip_audit`), and the table above reads them as Apache-2.0.
- A clean scan is for the date and the pinned versions above; a new advisory can appear later. The CI runs the
  scan on every pull request, and the guide's adoption test is a separate check (PRD §D2 item 8).
- This record does not cover Moodle, BigBlueButton or the lab VMs.
