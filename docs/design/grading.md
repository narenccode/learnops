# Design document: Grading assistant and model interface

**Module:** grading
**Owner:** @Harshithamanjunatha · **Peer reviewer:** @vnaags
**Release(s):** Release 0 (contracts B4 and B5; test sets B8.4 and B8.6 v1), Release 4 (FR-G-01…08, FR-M-03). FR-M-01 and FR-M-02 (the model and speech interface libraries) belong to the first release that uses them, **Release 3**, where Video first uses them (FR-V-04, FR-V-05, FR-V-06); PRD §D1 wins and the "R0" tags in PRD §C3.3 and §C3.10 are corrected in PR #259 (guide, #112, 27 Nov, item 8, [comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371)). They were built early.
**Status:** Approved

`Status` values: `Draft` → `In review` (peer reviewing) → `Approved`. **Only the guide sets
`Approved`**, in a pull request the guide merges. Feature code for this module starts only when the
status is `Approved` (foundation work listed in §13 under "Release 0" is allowed earlier).

**Moodle version.** LearnOps supports **Moodle 5.3 only** (decision 0017, `docs/decisions/0017-moodle-5-3-only.md`; PRD C-03). Some older statements below still mention Moodle 4.5: the locked-grades paragraph in §10.1 and its release note, the "best effort on 4.5" line in §4.1, risk R4 and questions Q14 and Q21. They are history and are not requirements: 4.5 is not built for, tested or required. They have not been rewritten, as decision 0017 allows.

**How to read this document.** Each design statement carries one of five labels:

| Label | Meaning |
|---|---|
| (PRD) | Stated in the PRD, a contract, or a repository rule file; the source is cited |
| (proposed) | A design choice made in this document; not in the PRD; open to review |
| (lab) | Must be verified on the lab Moodle 5.3 site before it is relied on (PRD App-C; Moodle 5.3 only, decision 0017 and the guide's answer of 25 Nov 2026, [comment 7157429478](https://github.com/narenccode/learnops/issues/186#issuecomment-7157429478)) |
| (guide) | Needs a decision or approval from the guide; listed in §12 |
| (provisional) | A working assumption the design proceeds on while a guide decision is open; listed in §12.3 with what changes if the guide decides otherwise. It is not a decision and not an approval |

Nothing labelled (proposed), (lab), (guide) or (provisional) is a fact about Moodle or the PRD. No statement in this
document has been checked against a live Moodle or Moodle's own documentation. Literature is cited
only from `docs/literature-grading.md`, and the owner has verified all six sources against the original PDFs.

**Current state.** This is the single revision summary. Earlier revision notes were folded into it, and the
history is in the pull request description. The guide approved this document on 27 Nov 2026 (§14), except section 9.2 (the
sandbox), the rows about it (Q57, Q58, Q62, Q66) and the Release 4 comparison note in §12.5; statements labelled (proposed),
(guide), (lab) or (provisional) stay what their label says, and the approval does not decide them. Tests exist for the merged contracts and libraries (§4, §11, §13). The FR-G-01 fetch path is implemented on `main`: the Moodle HTTP client and normalized reads, report-file download, fetch command, worker, queueing route and submission-version storage are merged (#297, #315, #318, #322, #397, #401, #403, #408, #413, #416, #420, #426). The Moodle 5.3 lab was used for direct reads (7 Dec 2026) and a report-file download (8 Dec 2026; decision 0019); the full grading fetch flow has not been run end to end against the lab. No sandbox container, image or host has been built or run.

- **Sandbox:** two containers per submission, one after the other (Q66, decided by the guide on 20 Dec 2026):
  a preparation container clones, then learner code runs in an execution container created with no network.
  PRD §C3.5 is amended to match. The guide also decided Q27, Q33, Q57, Q58, Q62 (with a claim cap), Q65 and
  Q69 (§12). Section 9.2 is still not approved: its independent review (Q64) has not passed, and no learner
  code runs before both sign-offs.
- **Working assumptions:** Q59, Q60, Q61, Q63 and Q64 keep their (provisional) assumption in §12.3; the other
  rows there are now decisions.
- **SEC-04 and §C3.5:** the guide accepted the reading in Q57: learner code never has a network; only the
  clone step, which runs no learner code, reaches the approved git source. No SEC-04 compliance is claimed
  until the sandbox tests have run.
- **Missing dependencies:** a sandbox host (Q23) and a reachable git host (Q69).
- **Open questions:** Q22 to Q70 are in §12 (Q40 is not used); proposed PRD amendments are in §12.2. Nothing
  here changes the PRD, a contract or any code.

## 1. Purpose and scope

**For a mentor.** The grading assistant takes the project work learners submit in Moodle and does the
first pass of grading for you. For each submission it runs the automatic checks named in the
assignment's marking table. Examples: does the repository clone, is the README there, does the demo
link open. The checks run in an isolated sandbox on a separate machine. The assistant then drafts a
score, the evidence behind it, and feedback for every criterion. You review each draft, then approve,
edit or reject it. Only drafts you approve are written back to Moodle, and they stay hidden from
learners until you release grades in Moodle yourself. The tool refuses to write if Moodle's marking
workflow is off or if the submission changed in Moodle after it was drafted. The module also provides
the shared AI and speech interface that Course Studio and the video pipeline use, and a study
comparing a local small model with a hosted API. (PRD §C3.1, §C3.2)

**PRD chapter and goals.** PRD §C3. Problem P3 (grading takes hours). Goals (PRD §A2, §A3):
- G-4: at least 50 % less grading time per submission
- G-5: draft within one band of the mentor's grade for at least 80 % of B8.4 (band defined in §11.2)
- G-10: comparison report on a local vs a hosted model

**Out of scope** (PRD §C3.11): automatic release of grades (grades are released only by a mentor in
Moodle, C-09); plagiarism decisions (the similarity check raises flags only); grading quizzes or
workshops.

Also out of scope for this document: any learner-facing screen (learner launches are refused by the
baseline tools, PRD EXT-07, §B3); LTI Assignment and Grade Services (not used by the baseline, PRD
§B3); fine-tuning a model (extension F-4, PRD §C7); parsing `.mbz` backups (Module 2) or generating
courses (Module 1); group or team submissions, and grade types other than points (§4.1).

## 2. Requirements covered

All requirements tagged for Module 3 in PRD §C3.3, with the release the PRD assigns. The "approach"
column is (proposed) unless the requirement itself states it.

| Requirement | Release | Approach in one line | Main components |
|---|---|---|---|
| FR-M-01 | R3, first used by Video (PRD §D1; §C3.3 corrected in PR #259), see §12.2 | Shared library with one `model.run(task, inputs, output_schema)` call; a task registry that owns each task's input and output schemas; local, hosted and fake providers; versioned prompts; validated output with one retry; typed errors, timeouts and a budget guard (§4.2) | `libs/model_interface` |
| FR-M-02 | R3, first used by Video (PRD §D1; §C3.3 corrected in PR #259), see §12.2 | `speech.transcribe(audio_path, language)` behind the same provider rules; callers always get one transcript with absolute timestamps (§4.2) | `libs/model_interface` (speech part) |
| FR-G-01 | R4 | Fetch job reads assignments, submissions and the report file through B4 (`libs/moodle_ws`, normalized models, §4.1); parses the marking table (B1.3) with the shared parser; reads repository URL, demo link and report by the submission-content rule (§4.3) | `libs/moodle_ws`, fetch worker, shared marking-table parser |
| FR-G-02 | R4 | On a host that runs no other LearnOps service, a preparation container clones the repository, then an execution container created with no network runs the allowed checks (§9.2, Q66); `http_ok` runs outside the sandbox (§9.3) (PRD §C3.5) | sandbox worker, http_check worker |
| FR-G-03 | R4 | Draft job calls `model.run(task="grade_draft")` once per submission version; every criterion is validated in code against the marking table, check results and evidence (§4.3, §9.5); the overall draft grade is the sum of criterion scores (PRD), computed in code, not by the model (proposed) | draft worker, `grade_draft` prompt |
| FR-G-04 | R4 | Similarity compares fingerprints computed inside the sandbox (code) and from report text; flags pairs above configurable thresholds (PRD); v1 compares only submissions of the same cohort (Student 3's proposed decision, Q68); a mentor reviews every flag, and it is never proof (§3.1) | similarity worker |
| FR-G-05 | R4 | Review view: submission list, per-submission detail, approve, edit or reject per criterion; bulk approve for unchanged drafts (PRD); limited to drafts with no flags: **accepted by the guide as a pilot proposal on 26 Nov 2026** ([comment 7176861189](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), item 2). A flag is `unavailable`, a check `error`, `truncated`, or an unacknowledged similarity flag; a plain failed check is not a flag (§6.1) | web service, React UI |
| FR-G-06 | R4 | Write job sends only approved drafts via `mod_assign_save_grade` with workflow state `readyforrelease`; never released (PRD); guarded by the protocol in §10.1 | write worker, `libs/moodle_ws` |
| FR-G-07 | R4 | Every approve, edit or reject stored as an append-only event with approver and the change from the draft; audit entry in `shared.audit_log` (OPS-06) | `grading.approval` (append-only), audit |
| FR-G-08 | R4 | A resubmission creates a new submission version with new checks and drafts; earlier drafts and approvals are kept, never overwritten (proposed); a changed Moodle submission marks older versions stale (§5.4) | data model (§5) |
| FR-M-03 | R4 | `model-bench run --set b8.6 --provider local\|hosted` runs the same prompts on both providers and reports quality, review time and cost (PRD) | model-bench CLI, B8.6 |

No requirement is proposed for deferral.

**Note on traceability.** The B4 contract is Release 0 work that freezes on its own, when its lab checks pass on Moodle 5.3 (PRD §D1, decision 0018); `libs/moodle_ws` is in "the first release that uses it" (PRD §D1), which is Release 4 for this module. Neither has a
requirement ID of their own, so `docs/traceability.md` (PRD §E4) has nothing to point at. Proposal:
trace them under FR-G-01 (read side) and FR-G-06 (write side) until the guide decides (Q7).

## 3. Architecture

```mermaid
flowchart LR
 MENTOR(["Mentor"]) -- "launch from course (new window)" --> MOODLE["Moodle 5.3"]
 MOODLE -- "LTI 1.3 (B3)" --> WEB["grading web service<br/>FastAPI + static React<br/>(review only)"]
 WEB --> DB[("PostgreSQL 16<br/>schema grading + shared<br/>incl. job queue")]
 DB --> FETCH["fetch worker"]
 DB --> HTTP["http_check worker"]
 DB --> DRAFT["draft worker"]
 DB --> SIM["similarity worker"]
 DB --> WRITE["write worker"]
 DB -- "restricted role: check jobs and check results only" --> SBW
 FETCH -- "B4 via libs/moodle_ws" --> MOODLE
 WRITE -- "preconditions, save draft grade readyforrelease, read-back (B4)" --> MOODLE
 DRAFT -- "model.run (B5)<br/>libs/model_interface" --> AI["AI provider<br/>local or hosted"]
 subgraph SBH["Sandbox host: no other LearnOps service (SEC-04); not provided yet (Q23)"]
  SBW["sandbox worker + reaper"] -- "local Docker socket" --> PC["preparation container<br/>clone only"]
  SBW -- "then" --> CB["execution container<br/>no network, learner code"]
 end
 PC -- "clone step only: approved git source" --> GIT["lab Gitea (Q69)"]
```

Parts (PRD OPS-10: heavy work never runs inside a web request):

| Part | Kind | Does |
|---|---|---|
| grading web service | web service | LTI launch, review pages and API, approve / edit / reject, status page. Never runs checks or model calls in a request; it only queues jobs. |
| fetch, http_check, draft, similarity, write | workers (tools host) | All heavy or external work except sandboxed checks, fed by the job queue |
| sandbox worker and reaper | worker (sandbox host) | Runs checks in containers through the local Docker socket; reaches only the job database, through a restricted role (§9.2) |
| `grading fetch` / `draft` / `write` / `purge` / `sandbox`, `model-bench run` | CLIs | Same jobs from the command line (names from `modules/grading/CLAUDE.md`, plus proposed `purge` and `sandbox --check`) |
| `libs/model_interface` | shared library | B5; used by Modules 1, 3 and 4 (PRD §B.0) |
| `libs/moodle_ws` | shared library | B4 client returning normalized models; used by Modules 2 and 3 (PRD §B.0, §C2.6) |
| `libs/lti` | shared library | Used, not changed (CODEOWNERS: Students 2 and 1) |
| `libs/contracts` | shared library | Schemas and validators; the shared marking-table parser lives here (proposed, §4.3). CODEOWNERS lists all four students and the guide as owners, so ownership is shared, not Module 2 alone |

**Job queue** (proposed): a table in the grading schema, claimed by workers with `SELECT … FOR UPDATE
SKIP LOCKED`, with lease, heartbeat, `run_after` and idempotency keys (§5.3). This keeps the fixed
stack (PostgreSQL, no Redis or other broker) (PRD §A10). Workers can run on another host by
configuration (PRD OPS-10).

**Flow of one submission:** fetch, then checks (sandbox and http_check), then draft, then mentor review,
then approve, then write (with preconditions and read-back), then the mentor releases in Moodle. Each
step's state is stored, so the status page can show progress and a stopped job can resume (PRD UI-04).

**Where the module touches other systems** (only the allowed routes, PRD C-02):
- Moodle: LTI 1.3 launch (B3) and the web-services functions in B4 only. No plugin, no database access, no browser automation outside tests.
- BigBlueButton: not touched.
- Model and speech providers: only through `libs/model_interface` (PRD C-10).
- Media store: not used. Any stored report path is relative (PRD C-08).
- Learner repositories and demo links: the clone happens inside the sandbox. `http_ok` requests come from the http_check worker, which never runs learner code. The only Moodle file the module downloads is a report text file (§9.1 SEC-05).

**Sandbox host placement** (guide, lab): SEC-04 and §C3.5 require a host that runs no other LearnOps
service, and OPS-10 allows workers on another host. No such host exists in the PRD: A11 lists only
`tools` as a Docker host and says it runs all LearnOps services, and OPS-01 starts all services there.
**This is a missing infrastructure dependency.** This document does not name or assume a host (Q22,
Q23). It proposes that the host be a dedicated VM, because the threat model relies on a VM boundary; that is
a proposal, not a PRD requirement. The sandbox worker is proposed to run on that host and use the local Docker socket, so no Docker
API is exposed on any network. See §9.2 and §12.2.

### 3.1 Similarity method (FR-G-04) (proposed, guide)

This is an engineering choice, not a claim from the literature. `docs/literature-grading.md` L6 is the source of the windowed
minimum method; the values and thresholds here do not come from it.
- **Comparison scope** (Student 3's proposed v1 decision, not guide-approved, Q68). A submission is compared only with other submissions of the same cohort, as FR-G-04 asks.
- **Inputs.** Similarity uses the repository contents obtained by the clone step and the report text from the Moodle fetch (B4). No Git history is used.
- **External comparison is out of v1.** Submissions are not searched against GitHub or any other public source.
- **Reference solutions** (Q68). Fictional synthetic reference solutions are test data in the calibration set only. Instructor-provided reference solutions are outside mandatory v1 scope, and v1 has no table, route or CLI for them. They differ from starter code, which is excluded from comparison (§4.3c).
- **Boundaries** (proposed). Code fingerprints are computed in the container after its network is removed (§9.2.2). The cohort comparison stays with the similarity worker, which runs no learner code and reads only stored fingerprints, so one learner's container never holds another learner's work.
- **Limitations.** Work copied from an external source, or from another cohort, is not detected. A pair sharing only template code can be flagged unless it is on the starter list. Renaming is handled by tokenization, but heavy rewriting or AI-assisted paraphrase may not be caught. A missing flag therefore does not show that work is original, and the UI must not imply it.
- **Code fingerprints** are computed inside the sandbox container, after its network is removed (§9.2.2) and before any `command:` check. Only fingerprints are stored; no learner repository is cloned or parsed outside a sandbox.
- **Files considered:** source and text files only. Excluded: `.git`, vendored or generated directories, lock files, binaries, files above a size cap, and files whose content hash is in the course's starter-code list (carried in the check config, §4.3).
- **Tokenization** is language-agnostic in v1: strip comments by simple per-extension rules; replace identifiers, string literals and numbers by placeholders; keep keywords and operators by a fixed set.
- **Fingerprints:** k-gram hashes selected by a windowed minimum rule (winnowing, `docs/literature-grading.md` L6); `k` and window are configuration and recorded as `method_version`. Each stores hash, file path and line number so the UI shows matched file and line ranges without storing source.
- **Report text** fingerprints (word shingles) are computed by the fetch worker from the full report text in memory (plain text only); only fingerprints and the capped excerpt are stored.
- **Pair score:** the larger of the two containment ratios, separately for code and report. A pair is flagged if either score reaches its own threshold.
- **Calibration:** a similarity set in `testdata/` with at least 10 pairs per class (unrelated; shared template or boilerplate only; renamed identifiers; reordered functions; partial copy of one file), plus fictional synthetic reference solutions as a known source for matches (Q68). Thresholds are chosen on the development split so unrelated and boilerplate pairs produce no flags; recall is reported; the test split is used once.
- **Wording:** flags are indicators for the mentor to review, and the tool makes no plagiarism decision (PRD §C3.11: flags only). It shows score, matched files and line ranges, and the text "similar to"; never "plagiarism". A submission that could not be fingerprinted shows "not checked", never "no similarity". The mentor's acknowledgement is recorded.
- **Limit:** pairwise comparison is quadratic; the default limit is 200 submissions per cohort (a starting value to tune in the lab; owner's proposal for Q49); above it the tool refuses and asks to split by assignment.

## 4. Contracts

| Contract | Provided / used | Fields or functions I rely on | Change needed? |
|---|---|---|---|
| B4 Moodle web-services usage | Provided (`contracts/moodle-ws.v1.md`) | Function list in §4.1 | Merged (#27, #64, #150, #167); not frozen. Guide (PR #27): Markdown rules plus `moodle-ws.v1.schema.json` and the allow-list example `examples/moodle-ws.v1.functions.json` (Q1); normalized models and error classes are library documentation, not contract text (Q37) |
| B5 Model and speech interface | Provided (`contracts/model-interface.v1.schema.json`) | `model.run`, `result.data`, `result.meta`, `speech.transcribe`, `transcript.segments`, `transcript.meta` | Merged (#25). **Ready to freeze as it is** (guide, [#112, 30 Nov 2026, item 3](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125)); Q38 is closed: the items in §4.2 (registry rule, error types) are not added to the contract, and a later addition is an optional field (EXT-02). `meta` follows decision 0001: no new fields in v1 (#8) |
| B1.3 Marking table | Used | `<!-- marking-table v1 -->` markers; columns Criterion, Points, Full marks when, Check; `—` means judgement only; `data-marking-table="v1"` in the HTML rendering | Proposed: criterion key rule and argument formats (§4.3, Q39) |
| B1.1 Course package | Used (read only) | `submission: [onlinetext, file]` on assignments | Decided: the submission-content rule is PRD B1.5 (#87), used as it stands (§4.3a) |
| B3 LTI 1.3 launch | Used | `sub`, `name`, `roles`, `context`; Instructor → Mentor, Administrator; Learner refused; `shared.course_link` | None. Launch container decision (Q35) |
| B8.4 Synthetic submissions | Provided (test data) | §11.3 | — |
| B8.6 Model comparison set | Provided (test data) | §11.4 | — |

File names are those in `contracts/CLAUDE.md` (`moodle-ws.v1.md`, `model-interface.v1.schema.json`).
Before the Release 0 freeze the proposals below are ordinary changes; after the freeze any change goes
through `/contract-change` and is additive only (PRD §B.0, EXT-02). This is why they should be settled
before the freeze.

**Guide's decisions and contract files are different things.** The B4 and B5 contract files are merged and
not frozen; the guide reviews the whole contract set at the Release 0 gate and has approved neither as a frozen contract. "Decided by the guide" in this document
means the guide's written answer: for B5, `docs/decisions/0001-b5-model-interface-v1.md`; for B4, the answers
written on the pull request that carries the contract, which the contract text records when it merges. This
document does not track which pull request is open or what its review state is; check GitHub. Where a line here
describes a contract file or `.env.example` as changed, that change is not on `main` until its pull request is merged.

### 4.1 B4: Moodle web-services usage (summary of `contracts/moodle-ws.v1.md`)

(PRD §B4) One dedicated service account per Moodle site. Its token is restricted to an external
service that contains only the functions below. The account has only the capabilities those functions
need, in the courses where it is enrolled for grading.

| Purpose | Function (PRD §B4) | Used by | Exists with these parameters on 5.3? |
|---|---|---|---|
| Course structure | `core_course_get_courses_by_field`, `core_course_get_contents` | FR-G-01; B3 course binding | (lab) / (lab) |
| Enrolled users | `core_enrol_get_enrolled_users` | FR-G-01 | (lab) / (lab) |
| Assignments | `mod_assign_get_assignments` | FR-G-01 | (lab) / (lab) |
| Submissions | `mod_assign_get_submissions`, `mod_assign_get_submission_status` | FR-G-01, FR-G-08 | (lab) / (lab) |
| Submission files | Download through the token-authenticated file URL returned by the API | FR-G-01 (report file only) | (lab) / (lab) |
| Write draft grade + feedback | `mod_assign_save_grade` with workflow state `readyforrelease` and feedback comments; never `released` | FR-G-06 | (lab), incl. the `workflowstate` parameter (PRD App-C 1) |
| Stored-grade read-back | `mod_assign_get_grades` (one assignment id; B4 R1, R9) | FR-G-06 (the read-back in §10.1) | (lab) / (lab) |

- **Parameters.** The PRD names only the `workflowstate` parameter and "feedback comments". Every other parameter name, field name and response shape is recorded in the contract file only after it has been checked on both lab sites (lab). If a name differs, the replacement is recorded in §B4, as the PRD requires.
- **Capabilities.** The PRD gives no list. The minimum capabilities are worked out on the lab sites and recorded in the contract file, and SEC-03 then refers to that list (lab).
- **Allow-list driven by the contract** (guide's decision on Q1, PR #27, [comment](https://github.com/narenccode/learnops/pull/27#issuecomment-6484483145)): `contracts/examples/moodle-ws.v1.functions.json` (schema `contracts/moodle-ws.v1.schema.json`) lists the allowed functions with the parameters used and, only where a name differs on a Moodle version, the replacement name. It holds **no verification state**; lab results go to `docs/decisions/`. `libs/moodle_ws` (proposed) builds its allow-list from that example and refuses any other function, and any workflow state other than `readyforrelease` in a grade write. A CI test checks that code and example agree once the library exists. This is a second guard behind the restricted external service.
- **Normalized models** (proposed; library documentation, **not contract text**, guide's decision on Q37, [comment](https://github.com/narenccode/learnops/pull/27#issuecomment-6484483145)): `libs/moodle_ws` returns these, not Moodle's raw responses: `CourseV1`, `AssignmentV1` (assignment id, `cmid`, name, description_html, max_grade, grading type, marking_workflow_enabled, team_submission, submission_types; no `idnumber`: Moodle does not return it to the service account, B4 checks 17 and 18), `SubmissionV1` (learner_ref, version_snapshot, online_text, file_refs), `SubmissionStatusV1`, `GradeStateV1` (grade, workflow_state, released flag, grader_ref, modified), `GradeWriteRequestV1`, `GradeWriteResultV1`. Field names are LearnOps's own. A field Moodle does not provide on a version is absent and the client raises `NotSupported` when a caller needs it. Every Moodle response is validated into these models; a response that does not parse is `UnexpectedResponse`, never partial data.
- **Error classes** (library documentation, not contract text, Q37; merged in `libs/moodle_ws`, all derive from `MoodleError`): `MoodleUnreachable`, `TokenInvalid`, `PermissionDenied`, `UnexpectedResponse`, `NotSupported`, `FunctionNotAllowed`, `WorkflowStateNotAllowed`, `GradeWriteNotAllowed`, `InvalidParameters` and `MoodleConfigError`. For the cases B4 names, a grade write returns an `Outcome` value (§10.2), not an exception.
- **Token** (PRD SEC-03, C-06): environment only, one per site: `MOODLE45_WS_TOKEN` and `MOODLE53_WS_TOKEN`. `.env.example` lists both with placeholders, and the old single `MOODLE_WS_TOKEN` is removed (guide's decision on Q24, PR #27). `libs/moodle_ws` redacts tokens from every logged URL, exception message and error shown in the UI; request URLs are never logged in full. (lab) If the file download accepts the token in a header, use that instead of a URL parameter.
- **Format** (guide's decision on Q1, PR #27, [comment](https://github.com/narenccode/learnops/pull/27#issuecomment-6484483145)): `contracts/moodle-ws.v1.md` stays the normative rules text; `contracts/moodle-ws.v1.schema.json` and the example above give the allow-list in machine-readable form, as PRD §B.0 rule 1 asks. `contracts/CLAUDE.md` lists all three files.
- **Traceability:** see §2 note (Q7).
- **Library proposals** (proposed by the owner, Student 3; not guide decisions; `libs/moodle_ws` is merged except the real transport, §13 row 5g). `libs/moodle_ws` adds `FunctionNotAllowed`, `WorkflowStateNotAllowed`, `InvalidParameters` and `MoodleConfigError` to the classes above. The same token on both sites is to be refused, because PRD B4 asks for one account per site. The client's `allowlist` argument is for tests only; making it keyword-only cannot stop a caller from widening the B4 list by itself, so how that is enforced is settled before row 5e in §13.

**Moodle semantics policy** (proposed; every point confirmed in the lab before it is relied on):
- Write rules from B4 §3a (not new here): a write is refused if the learner's state is already `readyforrelease` or `released` (R3) or marking workflow is off (R13); `applytoall` and `addattempt` are always sent as 0 (R15); a grade outside 0 to the maximum is refused before sending (R9). R3 holds on 5.3 and is best effort on 4.5.
- Graded: submissions in the submitted state only. A draft-state submission is shown as "not submitted" and gets no checks or draft.
- Group or team submissions: not supported in v1. Fetch marks such an assignment `unsupported` ("group submissions are not graded by this tool; grade in Moodle"). If detection is impossible, record it as a known limitation in the README.
- Grading type must be points; other types are refused with a message.
- Suspended or unenrolled learners are skipped and listed as skipped.
- Late or extended submissions are graded; flagged "late" only if B4 provides the information.
- A resubmission or reopened attempt is a new submission version when the identifying fields differ (§5.4).
- The service account is enrolled in each course by an administrator (README step).

**Lab verification list** (replaces PRD App-C item 1). It is the list in `contracts/moodle-ws.v1.md` §5: 18 checks, each on the lab site the guide names, recorded in `docs/decisions/` and in B4; until recorded, dependent code uses only fakes. This document does not repeat the list, so the two cannot drift. One further check is proposed here and is not in B4 (Q31): **E1**, whether a grade written by the service account shows the service account as grader, and whether the adopting site accepts that. If the guide accepts E1, it is added to B4 §5 as check 19 through `/contract-change`.

### 4.2 B5: Model and speech interface (summary of `contracts/model-interface.v1.schema.json`)

(PRD §B5.1 to B5.4)

**Q38 is closed** (guide, [#112, 30 Nov 2026, item 3](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125)): B5 freezes as it is. The points below marked "proposed" or "merged in `libs/model_interface`" describe the library, not new contract text; a later contract addition is an optional field (EXT-02).

```python
result = model.run(task="grade_draft", inputs={...}, output_schema=GradeDraftV1)
# result.data -> validated object matching output_schema
# result.meta -> provider, model, input/output tokens, latency_ms, cost_estimate, prompt_version

transcript = speech.transcribe(audio_path, language="en")
# transcript.segments -> [{start, end, text, words:[{start, end, word}]}]
# transcript.meta -> provider, model, duration_s, latency_ms, cost_estimate
```

- **Task registry.** Each registered task name maps to its prompt file, `prompt_version`, input schema and output schema. An unregistered task name is an error (error rule proposed). `output_schema` must be the registered schema, otherwise `SchemaMismatch` (resolves the difference between the PRD call and a registry that owns schemas). Inputs are validated before any provider call. Each module registers its own tasks with `register_task(name, input_schema, output_schema, prompt_dir)`, at import or on first use, once per process (on first use the module guards against two jobs registering at once; decided with Video, below); task names are unique across the repo; the registering module owns its prompt folder (proposed).
- **Providers.** `local` is the lab endpoint and `hosted` is one hosted API at a time, chosen from the supported providers by settings, through that provider's official SDK, with no automatic fallback (PRD §B5.2; guide, 21 Dec 2026). `fake` is a deterministic provider for tests (GETTING-STARTED §6): it returns a fixture keyed by task and input hash, or a minimal schema-valid object, and supports failure injection (`fail_next(error)`). A fake speech provider is proposed too. Outside automated tests `fake` is refused: it needs `LEARNOPS_ENV=test` and `MODEL_ALLOW_FAKE=true` (decision 0001 #3). Chosen by `MODEL_PROVIDER` / `MODEL_NAME` and `SPEECH_PROVIDER`. Endpoints and keys come from `MODEL_LOCAL_URL`, `MODEL_HOSTED_API_KEY`, `SPEECH_LOCAL_URL` and `SPEECH_HOSTED_API_KEY` (already in `.env.example`). No module may require a local GPU (PRD OPS-11).
- **Validation and retries** (PRD §B5.2 plus proposals). Output is validated against `output_schema`. Task schemas are Pydantic models, with the JSON Schema generated from them and checked against the contract examples (root `CLAUDE.md` §6 asks for Pydantic models for every contract and API payload; owner's proposal for Q67). On invalid output there is one retry, then a typed error `InvalidOutput`. Never a silent partial result. Transport failures (timeout, unavailable, rate limit) get bounded library retries with backoff (`MODEL_TRANSPORT_RETRIES`), separate from the validation retry. Job-level retries apply only to errors flagged `retryable`. Every attempt is logged, including failed ones.
- **Error types** (all derive from `ModelError`). **Merged in `libs/model_interface`:** `UnregisteredTask`, `DuplicateTask`, `InvalidTaskName`, `SchemaMismatch`, `InvalidInput`, `InvalidOutput`, `InvalidMeta`, `PromptError`, `ProviderUnavailable`, `CallLoggerMissing` and `AudioNotReadable`; today every transport failure is `ProviderUnavailable`. **Proposed, not built:** `InputTooLarge`, `ProviderTimeout`, `RateLimited`, `ProviderAuth` and `BudgetExceeded`, together with the timeouts and the budget guard.
- **Limits and budget** (proposed): `MODEL_TIMEOUT_S`, `MODEL_MAX_INPUT_TOKENS` (input over the limit is `InputTooLarge`, never silently truncated), `SPEECH_TIMEOUT_S` scaled by audio duration, `MODEL_BUDGET_USD` (the guide supplies the cap, PRD A15.5). The library sums `cost_estimate` from `shared.model_calls` and refuses with `BudgetExceeded` before sending when the cap would be passed. **Reading the spend (proposed):** the application role is insert-only on `shared.model_calls` (§5.3), so the guard reads the spend through a `SECURITY DEFINER` function that returns only the sum for the period, and the role stays insert-only. **Unknown costs (proposed):** a call whose `cost_estimate` is null (a local model, or a speech call with no usage) adds nothing to the sum and is counted separately; with a hosted provider a null cost is an error, because a cap cannot be guarded on a cost that is not measured, **and the attempt stays charged at its worst-case cost** (in the process by the guard, across processes by the database check of part 2) until someone has compared it with the provider's bill, because a request that was sent may have been billed.
- **Provider independence** (proposed for the guide; Q19 and Q67 stay open). Callers name a task, never a provider. `local` and `hosted` stay separate adapters, credentials come only from the environment, and every call has a timeout and a cost limit and logs the provider in `meta`. A failed provider gives a typed error; there is no silent fallback to another provider. The hosted provider, its SDK and licence, and the spending limit are not chosen here.
- **`meta`** (guide's decisions in `docs/decisions/0001-b5-model-interface-v1.md`, PR #25): `input_hash`, `temperature`, `seed` and `cost_known` are **not part of v1** (#8); they could be added later as optional fields (PRD §B.0 rule 2). Unknown token counts and cost are `null`, never 0 (#1). A local model with no billed cost reports `0.0` (#2).
- **Speech.** Callers always receive one transcript with absolute timestamps. Whether the library uploads the whole file or splits it internally is hidden behind the interface and checked in the lab with a 90-minute file (PRD G-7) (lab). `audio_path` must be readable by the calling process; workers on other hosts need the file locally (to be stated in Module 4's design).
- **Prompts.** Versioned files in `libs/model_interface/prompts/`, each with a `prompt_version` (PRD §B5.3). Layout (proposed): `prompts/<task>/v<N>.md` with `prompt_version` in a front-matter header; a published version is never edited; a change is a new file; a check confirms the file name and header agree.
- **Logging.** Every call, model and speech, writes `meta` to `shared.model_calls` through an injectable `CallLogger` (a Postgres implementation for services, an in-memory one for tests), so consumers need no database to run unit tests. No raw learner content, prompt text, model output, audio path or transcript text is logged (PRD §B5.3, OPS-04, module rule 6). **Confirmed by the guide (issue #186, 23 Nov 2026):** speech calls go in the same table as model calls with a `kind` column; the token and prompt-version fields may be empty for a speech row; failed calls are logged too; metadata only; nothing in `contracts/` changes (§5.2 lists the columns).

- **How Video uses the interface (FR-V-04, FR-V-05, FR-V-06).** **Decided by owner and peer** (Student 3 for `libs/model_interface`, Student 4 for Video; [#324 comment](https://github.com/narenccode/learnops/pull/324#issuecomment-7490513068), 7 Dec 2026, and [#345](https://github.com/narenccode/learnops/issues/345#issuecomment-7520979447), 8 Dec 2026, for the summary; the guide's rule of 1 Dec 2026, [#112 comment](https://github.com/narenccode/learnops/issues/112#issuecomment-7310429712)). Nothing in `contracts/` or the PRD changes.
  - **Captions (FR-V-04):** `transcribe(audio_path, language="en")`, no task and no prompt; one transcript with times from the start of the original audio (B5.4); Video writes `transcript.en.json` and builds `captions.en.vtt` itself; `audio_path` is a local file the worker can read.
  - **Chapters (FR-V-05):** task `video_chapters`, prompt `libs/model_interface/prompts/video_chapters/`, owned by Video. Input: `duration_s` and the segments (`start`, `end`, `text`), sorted by start, blank ones left out. Output: an object `{"chapters": [...]}` whose items are the B6 chapter (`start`, `end`, `title`); only those three fields are written, extra ones are dropped. Video then checks `end > start`, that chapters lie within `duration_s`, are in order and do not overlap (B6.2, through `libs/contracts`), and validates `chapters.json` against `contracts/chapters.v1.schema.json` (B.0 rule 4). If the chapters break these rules or the list is empty, Video calls `run()` once more before failing; with `run()`'s own retry on invalid output, at most four model calls, each logged. Nothing is repaired silently.
  - **Summary (FR-V-06, behind its feature flag):** task `video_summary`, prompt `libs/model_interface/prompts/video_summary/`. Input: the same segments as chapters (sorted by start, blank ones left out), without `duration_s`. Output: `{"summary_md": text}`, not blank, at most 4000 characters, no extra fields; Video writes `summary.en.md`. `run()` retries once on an answer that breaks the schema and Video adds no retry, so at most 2 model calls. After the schema check, Video also refuses HTML, links, images and web addresses, without calling the model again.
  - **Registration:** on first use, once per process, guarded so two jobs cannot both register (the registry raises `DuplicateTask` on a second registration); a test shows it.
  - **Contract test (Video):** the chapters part in the chapters pull request; the summary part, with the check that both task names are unique in the registry, in the summary pull request. Student 3 reviews them as peer and library owner.
  - **Data sent (SEC-07):** transcript text and times only. Video adds no name fields and no file paths; the spoken text itself can contain names, and Video's data-map row says so.
  - **Open:** a 90-minute transcript may be too long for one call; the input limit (`MODEL_MAX_INPUT_TOKENS`, `InputTooLarge`) is not built. No real model or speech endpoint exists yet, so all of this runs on the fake providers and is NOT VERIFIED.

### 4.3 Proposed contract text (for the contract owners, via `/contract-change` or before the freeze)

These are drafts inside this document only. Nothing here changes a contract file.

**Strict submission format** (proposed for the guide; Q33 and Q39 stay open; Q32 is decided by PRD B1.5). Whatever format is agreed should carry a version and be validated before any check or learner code runs: file names, extensions, sizes and argument formats are checked, and malformed or unexpected input is refused with a reason, never repaired. The limits and the schema are not set here, and no schema is final until Students 1 and 2 have agreed it. Nothing in this section is an approved or frozen contract.

**(a) Submission-content rule for B1** (owner: Student 1; consumers: Students 2 and 3) (Q32). **Decided: PRD B1.5 (#87).** Online text carries the labelled lines `Repository:`, `Demo:` and `Report:`, and a file named `report.md` or `report.txt` is the report only when the online text has no `Report:` section. The shared vectors are `contracts/test-vectors/submission.v1.json`, and the reader of submissions is checked against them. Mapping: `http_ok:demo_url` reads `Demo`; `repo_clone` reads `Repository`; `word_count` reads the report. A missing or repeated label records the check as `error` with reason `field_missing` or `field_repeated`. **Not verified yet:** how online text arrives from Moodle as editor HTML (B1.5 rule 5) waits for the lab check (B4 check 7), so no editor-HTML case is claimed, and the B8.4 set holds none.

**(b) Marking-table parser and model** (format owner Student 1; implementation proposed in `libs/contracts` first used by CK-09; Student 3 imports it; no second parser in this module) (Q39).
- Output: `table_hash`; criteria, each with `key` (slug of the name, unique within the table), `position`, `name`, `points`, `full_marks_when`, `checks` (list of name and argument; empty for judgement only).
- Rules: criterion names unique after slugging; points sum equals the assignment points; check names limited to the six PRD names; checks separated by `;`; one `:` splits name and argument; `—` alone means no check.
- Argument formats for `readme_sections` and `word_count` are defined in PRD B1.3 and its shared vectors (`contracts/test-vectors/submission.v1.json`); they are not repeated here, and the rules completed in #215 (merged 25 Nov 2026) are followed as merged. This module adds only: `repo_file:<path>` is a relative path with no `..`; `command:<name>` is a key in the check config; `http_ok:<field>` is `demo_url` in v1.

**(c) Check config for `command:<name>`** (owner Student 1 for the schema, Student 3 for the loader) (Q33). A YAML file `GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml` on the tools host (a shortname is unique only within one Moodle site, so the file is keyed by site and shortname), validated by a schema: `schema: learnops.checks/v1`; `image` (a key from the configured list of pre-baked check images); `commands` mapping a name to `argv` (a list, never a shell string) and `timeout_s`, and optionally `requires` (the packages the command needs, so that a missing package can be told from a failing check, §9.2.12); optional `starter_hashes` for similarity; optional `limits` that can only reduce platform limits. A name in a marking table that is missing from the file fails with `command_not_configured`. The loader resolves commands when it creates the check job and passes them in the job payload, so the sandbox host never needs the file. Whether this schema is part of B1 or a new contract file is (guide).

**(d) `GradeDraftInputV1` and `GradeDraftV1`** (Q41). **Decided by owner and peer:** both are **module-private schemas of the grading module**, with the shapes below. They are not contracts: nothing changes in `contracts/`, the PRD or the frozen B5 interface, and the frozen B8.6 manifest (decision 0023) is not edited. The agreement includes **one model call per submission version**. The guide's rule of 1 December 2026 ([#112 comment](https://github.com/narenccode/learnops/issues/112#issuecomment-7310429712)) lets owner and peer decide this, although the question table named the guide before. Owner: Student 3; peer: Student 4, whose agreement is the approval of the pull request that adds this paragraph, [#298](https://github.com/narenccode/learnops/pull/298). The schemas are not built yet, and whether they use Pydantic is settled in the pull request that adds it.
- Input: `assignment_idnumber`; criteria, each with `key`, `name`, `points_max`, `full_marks_when`, `judgement_only`, `checks` (check_id, name, arg, result of pass, fail or error, evidence text) and `excerpts` (excerpt_id, source readme or report, text, capped).
- Output: criteria, each with `key` (must equal an input key), `score` (number), `evidence` (list of kind check or excerpt, id, optional short quote), `feedback` (plain text for the learner), `needs_mentor_attention` (boolean). There is no total field.
- Never in the schema: learner names, email, LTI sub, Moodle ids.
- One model call per submission version (decided with these schemas): one `model_call_id` per draft set, consistent criteria, one call's cost. Trade-off: a structural failure after the one retry leaves the whole draft unavailable.
- **Code-side validation after the schema** (enforced regardless of schema, §9.5): returned criteria exactly equal the marking-table criteria by key (no extra, none missing, none renamed); `0 <= score <= points_max` and whole numbers (Q25), out-of-range values rejected, not clamped; every scored criterion has at least one evidence item (module rule 4); every evidence reference resolves to a stored check row, or a quote is an exact substring of the referenced stored text; a required check with result `fail` forbids full marks (cap fraction from the B8.4 pilot, Q25) and flags "check failed"; result `error` flags "check could not run" and never counts as a pass; the total is computed in code. A criterion failing validation is stored as `unavailable` with a reason code, shown as "grade manually", never filled with a default score.

## 5. Data model

All tables are in the `grading` schema unless marked shared. The PRD names four tables (`job`, `submission_check`, `draft`, `approval`, PRD §C3.5); the others are (proposed) implementation detail needed by FR-G-07, FR-G-08 and the write protocol, and are listed in §12.2 for the guide. All columns are (proposed).

### 5.1 Identity

- `site_id` names the registered Moodle platform. `libs/moodle_ws` still has the interim values `moodle45` and `moodle53`. The form is recorded by the B4 owner, as the guide said on #232 ([comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), posted by the guide's assistant, 26 Nov 2026): a value from the platform registration, one per `iss`, text, `moodle53` for the lab site (decision 0015, `docs/decisions/0015-shared-course-link-columns.md`, open item 2; merged in PR #244). The library's fixed list would need a change for a later site. A Moodle course id is not unique across sites, so a course is always `(site_id, moodle_course_id)`, mapped to the LTI context through `shared.course_link`. The columns and primary key of `shared.course_link` are recorded by the B4 owner (Student 3) in a decision record before foreign keys are written (guide, issue #146, 20 Nov 2026, [comment](https://github.com/narenccode/learnops/issues/146#issuecomment-7053266049): the columns stay with the B4 owner; the shared schema and its migrations are Student 2's).
- Web routes use the internal course link id. CLIs take `--site` and `--course-shortname` (PRD B1: shortname is stable) and resolve to the same row.
- `learner_ref` is `site_id` plus the Moodle user id from the enrolled-users call, never name, email or LTI `sub`.
- **Assignment key.** Moodle does not return the `idnumber` of an assignment to the service account (lab, 25 Nov 2026: B4 checks 17 and 18, decision 0019), and the account must never hold `moodle/course:update`. **Decided by the guide (issue #186, 25 Nov 2026, [comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 2):** an assignment is identified by its course-module id (`cmid`), with a stored mapping to the B1 `idnumber`. No function is added to B4 and no capability is widened. Never by position or name (PRD EXT-06 asks for the `idnumber`; the mapping supplies it). **Where the mapping comes from and who fills it (proposed, for the guide to confirm):** the first time a mentor opens a course, the tool lists its assignments with a suggested match to the course's B1 assignments (by marking-table title and position in the B1 package, shown as a suggestion only); the mentor confirms each match once, one click each; the confirmed pair is stored in a `grading.assignment_key` row (site, course, `cmid`, B1 `idnumber`, who confirmed, when) and is not asked again. An assignment with no confirmed match is not graded. Fewest mentor minutes: one confirmation per assignment in a course. **The mapping is kept per course** (site, course, `cmid`), so a copied or restored course has new `cmid` values and asks again, one confirmation per assignment. **The list of the course's B1 assignments** comes from the B1 package that Course Studio stores for the same `course_link`, read-only; when Studio has none for the course, the mentor uploads the package file once for that course. **Studio's confirmation (Akshita, M1 owner, [#186 comment 7190706128](https://github.com/narenccode/learnops/issues/186#issuecomment-7190706128)), four points:** (1) Grading reads it **through a small read-only Studio route**, for example `GET /api/courses/{course_link_id}/b1-assignments`, and not from `studio.package` or `studio.package_version` (each module has its own schema, and package versions are not shared outside Studio). The route returns only, for each assignment, the package `slug`, the `idnumber`, the title, the marking-table title and the position in the package, never whole package bodies, and uses the same authorisation as every Studio route (the LTI session's role and context are checked against `shared.course_link`, FR-S-10, SEC-02). The exact call is settled in the Release 4 design. (2) A course can have **several packages** (`studio.package` is unique per `course_link_id` and `slug`), so the route returns the assignments of every package linked to the course, each labelled with its `slug`, and the suggested match works on that whole list. (3) Studio cannot know which build an administrator restored into Moodle, so the route uses each package's **current version** and says so (its `version_no`). The list only feeds a suggestion that the mentor confirms; it is not "what is in Moodle", and the one-click confirmation catches a mismatch. (4) **No personal data:** course structure only, no author `iss` or `sub`, no learner data; Grading stores only the confirmed pair in `grading.assignment_key`. The route and its data-map row are **Studio's Release 4 work, not Release 2**, added to the Studio design through a normal design change before Grading needs it. Accepted by the guide as a pilot proposal on 26 Nov 2026 ([comment 7176861189](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), item 1).

### 5.2 Tables

```text
marking_table_snapshot(id uuid pk, site_id, moodle_course_id, assignment_idnumber, table_hash,
  parsed jsonb, fetched_at; unique (site_id, moodle_course_id, assignment_idnumber, table_hash))
submission_version(id uuid pk, site_id, moodle_course_id, assignment_idnumber, learner_ref,
  version_key, moodle_snapshot jsonb, marking_table_snapshot_id fk, state, created_at;
  unique (site_id, moodle_course_id, assignment_idnumber, learner_ref, version_key))
submission_excerpt(id pk, version_id fk, source in (readme, report), text, truncated, created_at, expires_at)
check_run(id pk, version_id fk, job_id, created_at)
submission_check(id pk, check_run_id fk, check_key, check_name, check_arg,
  result in (pass, fail, error), reason_code, evidence, learner_originated, duration_ms;
  unique (check_run_id, check_key))
draft_set(id pk, version_id fk, check_run_id fk to the same version, model_call_id fk shared.model_calls,
  prompt_version, status in (ok, unavailable, discarded), reason_code, created_at;
  unique (id, version_id))
draft(id pk, draft_set_id fk, criterion_key, score finite and nonnegative when present,
  evidence jsonb, feedback,
  status in (ok, flagged, unavailable), flags jsonb; unique (draft_set_id, criterion_key))
approval(id pk, version_id fk, draft_set_id fk, criterion_key,
  action in (approve, edit, reject, revoke), based_on_event_id fk to the same draft and criterion, approver_sub,
  before jsonb, after jsonb, created_at;
  unique index on (draft_set_id, criterion_key, coalesce(based_on_event_id, zero uuid)))
write_attempt(id pk, version_id fk, draft_set_id fk to the same version, idempotency_key unique,
  status in (intent, written, unknown, conflict, refused, mismatch),
  intended jsonb, moodle_snapshot jsonb, previous_state jsonb, error_code, created_at, finished_at)
similarity_fingerprint(id pk, version_id fk, kind in (code, report), method_version, fingerprint jsonb,
  status in (ok, not_checked), created_at, unique (version_id, kind, method_version))
assignment_key(id pk, site_id, moodle_course_id, cmid, b1_idnumber, confirmed_by, confirmed_at,
  unique (site_id, moodle_course_id, cmid))   -- proposed (§4.1, Q71): the mentor's one-time confirmation of cmid to B1 idnumber
course_assignment(site_id, moodle_course_id, cmid, name, status, max_grade, criteria null, seen_at,
  pk (site_id, moodle_course_id, cmid))   -- added at implementation (§4.1, Q71): the course's assignments as the last fetch saw them;
  -- the confirmation page reads it, because the web service never calls Moodle; course structure only, replaced at each fetch
similarity_flag(id pk, version_a fk, version_b fk, score, threshold, kind, method_version, acknowledged_by,
  acknowledged_at, created_at, unique (version_a, version_b, kind, method_version), version_a < version_b)
job(id pk, run_id uuid not null, type, site_id, moodle_course_id, version_id null, payload jsonb,
  status in (queued, running, done, failed, cancelled), attempts, max_attempts, run_after,
  lease_owner, lease_expires_at, idempotency_key unique, error_code, requested_by,
  created_at, started_at, finished_at)
worker_heartbeat(worker, host, last_seen; pk (worker, host))
shared.model_calls    -- defined with B5, owned by Module 3 (PRD §B5.3); one row per model or speech attempt
  model_calls(id pk, kind in (model, speech), task, attempt,
    outcome in (ok, invalid_output, provider_error, invalid_meta),
    provider, model null, latency_ms, cost_estimate null,
    input_tokens null, output_tokens null, prompt_version null,  -- model rows; empty for speech rows
    duration_s null,                                             -- speech rows (audio length); empty for model rows
    created_at)
  -- Metadata only: there is no column for a prompt, a model output, an audio path or transcript text.
  -- Decided by the guide (issue #186, [comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), item 1): the kind column, empty token and prompt-version fields for
  -- speech, failed calls logged. (proposed) The other names and types: they follow the library's
  -- CallRecord and the B5 model_result_meta and transcript_meta, and are settled when Module 3's
  -- migration is written and Student 2 has reviewed it (§5.3, Migrations).
shared.audit_log    -- owned by Module 2, used not changed (PRD OPS-06)
shared.course_link  -- the shared schema is Module 2's; the columns are recorded by the B4 owner (Student 3), key iss + context id (PRD §B3; guide, issue #146, [comment](https://github.com/narenccode/learnops/issues/146#issuecomment-7053266049)); used not changed here
```

### 5.3 Rules

- **Append-only approvals.** The application role has no UPDATE, DELETE or TRUNCATE grant on `grading.approval` (the PRD's table, kept as append-only events), and triggers reject all three operations. Composite foreign keys keep each approval and write attempt tied to its draft set's version; approvals also reference an existing criterion draft, and any prior event must belong to the same draft set and criterion. The unique index gives optimistic concurrency: two mentors acting on the same prior event cannot both succeed; the second gets a "changed by someone else, reload" response.
- **Claiming a job:** select one row with status `queued` and `run_after <= now()`, or status `running` and `lease_expires_at < now()`, with `FOR UPDATE SKIP LOCKED`; set lease owner and expiry in the same transaction. Workers extend the lease with a heartbeat. A lease expiry returns the job to the pool; `attempts >= max_attempts` marks it `failed` with `error_code`. **A `write` job is the exception:** it is never returned to the pool by a lease expiry or a backoff, and its `max_attempts` is 1. If its worker dies or Moodle does not answer, the attempt becomes `unknown` and the mentor decides (§10.1; B4 R8, R11).
- **Job types and idempotency keys** (one key per job; queuing the same key returns the existing job):

| Type | Worker | Payload | Idempotency key |
|---|---|---|---|
| `fetch` | fetch | site, course, assignment filter | `fetch:<site>:<course>:<assignment>:<run>` |
| `check` | sandbox | version, check list with resolved commands, image key, limits, report word count | `check:<version>:<check_run>` |
| `http_check` | http_check | version, demo URL | `http_check:<version>:<check_run>` |
| `draft` | draft | version, check_run | `draft:<version>:<check_run>:<prompt_version>` |
| `similarity` | similarity | site, course, assignment, run | `similarity:<site>:<course>:<assignment>:<method_version>:<run>` |
| `write` | write | version, approval event ids | `write:<version>:<approval event id>` |

- **The sandbox check flag.** `GRADING_SANDBOX_CHECKS_ENABLED` is off by default. Off means a fetch queues no `check` job and a version's checks and draft go as they did without the sandbox. It is turned on only after both independent review sign-offs (as proposed in [comment 8182144759](https://github.com/narenccode/learnops/issues/112#issuecomment-8182144759)) and the guide's final gate decision.
- **When a version's draft is queued** (guide's terms, 29 December 2026, [comment 8184273991](https://github.com/narenccode/learnops/issues/112#issuecomment-8184273991)). The draft waits until the run's `check` job and its `http_check` job have both ended, done or failed. The sandbox role cannot queue a job, so the draft worker queues the draft. `sandbox_unavailable` never blocks a draft: a `check` job that has waited `GRADING_SANDBOX_WAIT_S` (default 3600 seconds) while no `check` job was held under a live lease or ended by the sandbox in that time is marked `failed` with `sandbox_unavailable`, each of its checks is stored as `error` with that reason, never a pass, and the draft is queued. The time limit and the signs of life are the owner's proposal. A running draft worker is needed. The checks of a version ended this way are not run later.
- **Run identity** (proposed; owner's proposal for Q70, settled when the guide approves the design). Each grading execution gets a unique `run_id` (uuid), stored as a column on `grading.job`; every other grading row reaches its run through its job. `--run` has a defined meaning and the same run cannot be started twice by accident. No change to `shared.audit_log` is needed: audit entries keep their object ids as they are.

- **What is stored.** Check evidence (size-capped, marked `learner_originated`), capped excerpts (§9.5), fingerprints and references. No submission files and no cloned repositories are stored. Cloned repositories exist only inside the sandbox and are destroyed with it. A retention job removes expired excerpts, fingerprints and check evidence after `GRADING_RETENTION_DAYS` (the guide sets the value, Q34). After the same period it empties the payload of every job that has ended (`done`, `failed`, `cancelled`), which removes the learner's demo link and repository URL; `requested_by` is cleared with it, and the job row stays, with its ids, type, site and course, status, attempts, error code and times, so `check_run.job_id` and the audit trail stay valid. Queued and running jobs are never touched (guide, Q72).
- **Migrations.** Versioned, each with an up and a down step (PRD OPS-07), each run in one transaction. The down step drops only what its up step created. A migration touches only objects in the grading schema; the shared schema and its migrations are owned by Module 2 (`audit_log`, and `course_link`, whose columns the B4 owner records; guide, issue #146, [comment](https://github.com/narenccode/learnops/issues/146#issuecomment-7053266049)) and Module 3 (`model_calls`). One migration tool for the whole repository, chosen by Module 2 (Q36). Shared migrations run before module migrations. **Confirmed by the guide (issue #186, 23 Nov 2026):** migrations are plain SQL `up` and `down` scripts with a small runner (video design Q7, confirmed 19 Nov); Student 2 settles the shared runner under Q36, so the `model_calls` migration is written in that form and Student 2 reviews it.
- **Roles.** Application role (`modules/grading/db/grading_app_role.sql`, prepared on the guide's decision of 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)): on its own schema only what the code uses (SELECT and INSERT; UPDATE column by column; DELETE only on `submission_excerpt` and `submission_check` for retention; `approval` insert-only; `assignment_key` read-only), read-only on `shared.course_link`, insert-only on `shared.audit_log` and `shared.model_calls` (plus that table's `id`, which the call logger reads back; the budget guard reads the spend only through a `SECURITY DEFINER` sum function, §4.2). No TRUNCATE, REFERENCES, TRIGGER, CREATE or ownership; migrations run as the owner. No grant exists only to lock a row: the fetch and retention use an advisory lock or none. Sandbox-host role (§9.2.6, revised, Q62): no table grants at all; `EXECUTE` only on a small set of `SECURITY DEFINER` functions that claim a `check` job, extend its lease, and submit its results (`submission_check`, `similarity_fingerprint` and README rows of `submission_excerpt`) under the job's lease token; nothing else.
- **Media paths.** Not used by this module. Any stored file path is relative (PRD C-08).

### 5.4 Submission version and state machine

- A submission version is identified by `version_key`, built from the Moodle fields (lab) that identify the attempt and its last modification (B4 §5 check 3). `moodle_snapshot` stores those fields as read at fetch. If the identifying fields cannot be obtained, writing is blocked.
- States: `fetched`, `checked`, `drafted`, `in_review`, `approved` (all criteria resolved by approve or edit), `write_queued`, `written`, and the side states `write_unknown`, `conflict`, `refused`, `stale`. Any state moves to `stale` when a new fetch or a write precondition finds that Moodle's identifying fields changed; a `stale` version can never be written and its approvals stay in history; a new version row is created.
- Editing after approval creates a new event and returns the version to `in_review`. The write always uses the latest events' `after` values, never the original draft. Rejecting or leaving any criterion unresolved blocks the write.

## 6. Interfaces

### 6.1 Web / API

**Authorization** (PRD SEC-02, §A5; proposed hardening). Every route requires a valid LTI session; the role and course come from that session. Instructor: only their own course (LTI context). Administrator: any course, through its own Moodle launch (Q35). Learner or any other role: refused with "not available in this version" (PRD EXT-07). Every route except `/health` and the `libs/lti` endpoints is nested under a course; the course comes from the URL; the server loads every object by (course, id); a mismatch returns 404. One `require_course_access` dependency does this check; a test walks the route table and fails if any route lacks it.

State-changing requests need CSRF protection and secure, same-site cookies (PRD SEC-09). Proposal (guide, Q35): register the tool to open in a new window so cookies are first-party and `SameSite=Lax; Secure; HttpOnly` works (lab: confirm the Moodle setting). If an embedded launch is required, use `SameSite=None; Secure` plus CSRF tokens, tested on both sites. Route shapes are (proposed).

| Route | Method | Purpose |
|---|---|---|
| `/health` | GET | Status, version, database reachable, count of workers with a recent heartbeat (PRD OPS-03); no data |
| LTI login, launch, JWKS | as defined by `libs/lti` | Mounted by the library (Module 2); listed so the mounting contract is explicit |
| `/app/` | GET | The built review pages (`GRADING_STATIC_DIR`), served by `libs/page_server` with its security headers; static, no data, so no course check. The gateway's `GRADING_APP_URL` points here |
| `/courses/{c}/submissions` | GET | Table: learner, draft total, flags, state (PRD §C3.4); paginated |
| `/courses/{c}/submissions/{v}` | GET | Criteria rows, evidence, similarity flags, and the exact text and total that would be written to Moodle |
| `/courses/{c}/submissions/{v}/criteria/{key}/approve` | POST | Body: `based_on_event_id` |
| `/courses/{c}/submissions/{v}/criteria/{key}/edit` | POST | Body: `based_on_event_id`, new score and feedback |
| `/courses/{c}/submissions/{v}/criteria/{key}/reject` | POST | Body: `based_on_event_id` |
| `/courses/{c}/submissions/{v}/criteria/{key}/revoke` | POST | Body: `based_on_event_id`; withdraws an approval (the `revoke` action of §5.2 and §6.4) |
| `/courses/{c}/submissions/{v}/approve-all` | POST | One event per criterion; refused if any criterion is flagged or unavailable |
| `/courses/{c}/approve-unchanged` | POST | Bulk approve for unchanged drafts (PRD FR-G-05); same refusal rule |
| `/courses/{c}/fetch` | POST | Queues a fetch job |
| `/courses/{c}/assignments` | GET | The course's assignments as the last fetch saw them (`grading.course_assignment`), each with its confirmed B1 `idnumber` or none (§4.1, Q71); added at implementation |
| `/courses/{c}/assignments/{cmid}/confirm` | POST | Body: `b1_idnumber`. The mentor's one-time confirmation, stored in `grading.assignment_key` with one audit entry; refused if the `cmid` is not in the list or either side is already confirmed (§4.1, Q71); added at implementation |
| `/courses/{c}/submissions/{v}/redraft` | POST | Queues check and draft jobs for a new run |
| `/courses/{c}/write` | POST | Queues write jobs for versions that are fully approved and not stale |
| `/courses/{c}/write-attempts/{id}/retry` | POST | Retry after a failed or unknown write (PRD §C3.8), using §10.1: only the version's latest attempt, ended `refused` or `unknown` (not `needs_mentor_confirmation`, which the mentor confirms), with unchanged approvals; a new attempt with its own key (`<approval key>:r<n>`) that runs every precondition again (owner and peer decision, guide 21 Dec 2026) |
| `/courses/{c}/flags/{id}/acknowledge` | POST | Mentor acknowledges a similarity flag |
| `/courses/{c}/flags/{id}/matches` | GET | Read-only: for one similarity flag, the files and line ranges of each of the two submissions that the other one matches (§3.1). Paths and line numbers only, never source text or hashes; the same course check as every route; a flag of another course is 404; `available: false` if a fingerprint is gone or damaged, never an empty list; cut at 20 files per side and 20 ranges per file, and says `truncated`. Guide decision 29 Dec 2026 ([comment 8169335074](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074), item 1); added at implementation |
| `/courses/{c}/jobs` | GET | The status page's job list, newest first, optionally one status (PRD UI-04) |
| `/courses/{c}/jobs/{id}` | GET | Progress for the status page (PRD UI-04) |
| `/courses/{c}/jobs/{id}/cancel` | POST | Cancels a queued or running job |

**Recorded at implementation (web service part 2, 15 Dec 2026).** The course routes are served under `/api`, like `/api/session`: `/courses/{c}/…` above is `/api/courses/{c}/…`. `{c}` is the Moodle course id, which B3 section 3.1 makes equal to the launch's context id; it must be the launched course for a mentor and an administrator alike (Q35), else 404. The course's site comes from `shared.course_link` by issuer plus context id; a course with no link is 403. The CSRF check is the shared `lti.gateway.csrf` helper: the session's token in `X-LearnOps-CSRF` and an `Origin` equal to `GATEWAY_BASE_URL`.

**Errors.** One JSON shape `{code, message, hint}` with an enumerated code list kept in one module and in the OpenAPI document (FastAPI generates it; publish it with each release). All user-facing strings live in one module file (PRD UI-07). Messages say what happened and what to do next (PRD UI-05).

**UI details** (PRD C3.4, UI-02 to UI-06). The detail page shows, per criterion: score, evidence (check rows and verified quotes, marked as learner-originated), feedback, and flags (check failed, check error, unavailable, truncated, needs attention); at the bottom, the exact text and total to be written. Phone: one criterion per card; laptop: table; no horizontal scrolling at the three profiles (UI-02). Edit forms send `based_on_event_id`; on a 409 or an expired session the typed text stays in the form and the message explains how to continue. The status page shows jobs with attempts and worker heartbeat, can be left and resumed, and has a cancel button. Keyboard operable, visible focus, labelled fields, WCAG 2.1 AA contrast (UI-03). The UI works on all three screen profiles (UI-02).

### 6.2 CLI

Every CLI supports `--dry-run` (prints intended changes, changes nothing), `--check` (read-only, exit 0 = OK, 1 = problems found) and `--config <file>`. Exit code 2 means error (PRD OPS-05). Command names come from `modules/grading/CLAUDE.md`; the extra commands and the undo steps are (proposed). `--site` and `--course-shortname` deliberately replace the `--course <id>` shown there, because a Moodle course id is not unique across sites (§5.1); every command that touches a course takes both, and an assignment is given by its `cmid`.

| Command | `--dry-run` shows | `--check` verifies | Undo |
|---|---|---|---|
| `grading fetch --site <s> --course-shortname <n>` | Assignments and submissions it would queue | Moodle reachable, token valid, allow-listed functions answer | `grading purge --run <run>` deletes that run's rows |
| `grading draft --site <s> --course-shortname <n> --assignment <cmid>` | Checks and drafts it would queue | Model endpoint reachable, budget remaining, sandbox host reachable | `grading draft --discard --site <s> --course-shortname <n> --assignment <cmid>` (proposed design, not a PRD requirement; CLI only, no web route): marks the assignment's current draft sets `discarded`, so they leave the review view, and returns those versions to `checked`. Draft content and `shared.model_calls` rows are kept, so model cost is not undone. It refuses a draft set that has any `grading.approval` event or `write_attempt`, or while a `draft` job for the assignment is running, and leaves it unchanged. A successful discard writes an audit entry. `--dry-run` lists what it would discard and refuse; `--check` exits 1 if any draft set would be refused; both are read-only and write no audit entry. To draft again, run `grading draft` (a new check run, a new model call, and possibly different output, §9.5) |
| `grading write --site <s> --course-shortname <n> --approved-only` | Versions it would write and every precondition result | Preconditions for each approved version | Nothing to restore from LearnOps: the mentor undoes a written grade in Moodle while it is unreleased (README steps, §10.1) |
| `grading sandbox` (runs the reaper once) | Probes it would run and expired containers and work directories it would remove; starts and removes nothing | Host reachable, image digest correct, no-route probe fails as required, reaper running | Nothing to restore: it removes only expired sandbox containers and work directories, which hold no kept data; an interrupted check job re-queues by lease expiry (§5.3) |
| `grading purge --run <run>` | Rows it would delete and rows it must keep | Lists the run's rows; exit 1 if any is protected | Never deletes rows referenced by `grading.approval` or `write_attempt`; refuses the run if any exist; writes its own audit entry (who, run id, counts). Audit entries stay: they hold object ids as plain values (assumption: no foreign key; to confirm with Student 2). No restore exists: deleted rows are recovered only by `grading fetch` for the same run (new ids, re-read from Moodle) |
| `model-bench run --set b8.6 --provider local\|hosted` | Calls it would make and estimated cost | Endpoints reachable, budget | Writes only report files and `shared.model_calls` rows; delete the report folder |

`grading write` refuses to run without `--approved-only` (proposed). A command that could send an unapproved draft to Moodle does not exist.

### 6.3 Configuration

Variables are listed here; adding them to `.env.example` is a separate step by the owners of that file (CODEOWNERS), and each default is a starting value to tune in the lab.

| Variable | Default | In `.env.example`? |
|---|---|---|
| `DATABASE_URL` | placeholder | yes |
| `MOODLE45_URL`, `MOODLE53_URL` | placeholder | yes |
| `MOODLE45_WS_TOKEN`, `MOODLE53_WS_TOKEN` | placeholder | yes (replace `MOODLE_WS_TOKEN`; guide's decision on Q24) |
| `LTI_ISSUER`, `LTI_CLIENT_ID`, `LTI_DEPLOYMENT_ID`, `LTI_PRIVATE_KEY_PATH` | placeholder | yes |
| `MODEL_PROVIDER`, `MODEL_NAME`, `MODEL_LOCAL_URL`, `MODEL_HOSTED_API_KEY` | local in the lab | yes |
| `SPEECH_PROVIDER`, `SPEECH_LOCAL_URL`, `SPEECH_HOSTED_API_KEY` | local in the lab | yes |
| `MODEL_TIMEOUT_S`, `MODEL_TRANSPORT_RETRIES`, `MODEL_MAX_INPUT_TOKENS`, `MODEL_BUDGET_USD`, `SPEECH_TIMEOUT_S` | 120, 2, from the endpoint, from the guide, scaled | to add (proposed) |
| `LEARNOPS_ENV` | `test`, `lab` or `production`; `lab` in `.env.example`; unset counts as "not test" | added by the FR-M-01 library (#170 to #176, on `main`) |
| `MODEL_ALLOW_FAKE` | `false` in `.env.example`; `true` only with `LEARNOPS_ENV=test`, and any other environment refuses to start | added by the FR-M-01 library (#170 to #176, on `main`) |
| `MODEL_PRICE_FILE` | none: proposed for working out `cost_estimate`; path and format not defined | no; not in `.env.example` or code on any branch (proposed) |
| `GRADING_JOB_LEASE_S`, `GRADING_JOB_MAX_ATTEMPTS`, `GRADING_WORKER_CONCURRENCY` | 120, 5, 2 | to add (proposed) |
| `GRADING_CHECKS_DIR`, `GRADING_CLONE_ALLOWED_HOSTS` | placeholder | to add (proposed) |
| `GRADING_SANDBOX_DATABASE_URL` (restricted role) | placeholder | to add (proposed) |
| `GRADING_SANDBOX_CPUS`, `GRADING_SANDBOX_MEMORY`, `GRADING_SANDBOX_TIMEOUT_S` | 2, 2g, 600 (PRD §C3.5; what the 600 s covers is Q58) | to add (proposed) |
| `GRADING_SANDBOX_PIDS`, `GRADING_SANDBOX_WORKDIR_MB`, `GRADING_SANDBOX_OUTPUT_KB`, `GRADING_SANDBOX_MAX_CONCURRENT`, `GRADING_CHECK_TIMEOUT_S` | 256, 512, 64, 2, to be set | to add (proposed) |
| `GRADING_SANDBOX_CLONE_TIMEOUT_S`, `GRADING_SANDBOX_CLONE_MAX_MB` | 120, 200 (unvalidated starting values; part of the 600 s total, Q58) | to add (proposed) |
| `GRADING_SANDBOX_SETUP_TIMEOUT_S`, `GRADING_SANDBOX_EXEC_TIMEOUT_S`, `GRADING_SANDBOX_CLEANUP_TIMEOUT_S` | 60, 300, 30 (proposed budgets under `GRADING_SANDBOX_TIMEOUT_S`, Q58; with the 120 s clone budget they total 510 s of the 600 s; untested; §9.2.5) | to add (proposed) |
| `GRADING_SANDBOX_NOFILE`, `GRADING_SANDBOX_TMPFS_MB`, `GRADING_SANDBOX_REAPER_GRACE_S` | 1024, 64, 120 | to add (proposed) |
| `GRADING_SANDBOX_RUNTIME` (feature flag: `runc`; `runsc` only if Q61 approves it) | `runc` | to add (proposed) |
| `GRADING_SANDBOX_IMAGE_DIGESTS` (path to the list of allowed check-image digests, §9.2.1; digests are not secrets) | placeholder path | to add (proposed; provisional, Q63) |
| `GRADING_HTTP_OK_TIMEOUT_S` | 10 (PRD §C3.5) | to add (proposed) |
| `GRADING_HTTP_OK_MAX_REDIRECTS`, `GRADING_HTTP_OK_MAX_BYTES` | 3, to be set | to add (proposed) |
| `GRADING_EXCERPT_MAX_CHARS_REPORT` | 8000 (default; report excerpts) | added by #469; in `.env.example` and the fetch worker |
| `GRADING_EXCERPT_MAX_CHARS_README` | 4000 | to add (proposed; README excerpts depend on the sandbox) |
| `GRADING_RETENTION_DAYS` | 30 (guide, #112, 17 Dec 2026, [comment 7805723843](https://github.com/narenccode/learnops/issues/112#issuecomment-7805723843)): excerpts, check results and evidence, similarity fingerprints; and the payload of ended jobs (guide, Q72, [comment 7865715899](https://github.com/narenccode/learnops/issues/112#issuecomment-7865715899)) | added for report-excerpt expiry by #469; retention deletion job is separate (#470) |
| `GRADING_SIMILARITY_K`, `GRADING_SIMILARITY_WINDOW`, `GRADING_SIMILARITY_THRESHOLD_CODE`, `GRADING_SIMILARITY_THRESHOLD_REPORT`, `GRADING_SIMILARITY_MAX_COHORT` | 7, 4, 0.3, 0.4: the code threshold is frozen at 0.30 from the development pairs (lowest clean value 0.24 plus a margin; guide, [#112](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074), 29 Dec 2026), the report threshold is provisional; 200 (Q49, guide, 20 Dec 2026) | in `.env.example` and `grading/similarity/settings.py`; read by the fetch and similarity workers |

Under the sandbox-on-host proposal `GRADING_SANDBOX_DOCKER_HOST` is not needed; with a remote Docker API it would be added with certificate paths. Keys and tokens never appear in code, tests, logs or this document (PRD C-06).

### 6.4 Operations

- **Logs:** structured JSON with request id, user, course and action (PRD OPS-04). A redaction filter removes Moodle tokens and model API keys from messages and exception text. Never logged: file contents, excerpts, prompts, model output, full Moodle URLs.
- **Audit** (PRD OPS-06): `shared.audit_log` entries (who, what, when, course, object ids) for every human action (fetch, redraft, discard, approve, edit, reject, revoke, approve-all, approve-unchanged, write, retry, cancel, acknowledge) and, under `system:<worker>`, for job failures, lease expiries, write-attempt transitions, repository clones (host and outcome) and retention deletions. Review-page open events are logged (flagged as access events) because the timing metric needs them. Audit never holds tokens, excerpts, prompts or model output.
- **Services** (proposed): `lab/docker-compose.yml` on the tools host starts `grading-web`, the workers (fetch, http_check, draft, similarity, write) and a one-shot `grading-migrate` that finishes before the others start; all use one image with different commands. On the sandbox host the systemd service `modules/grading/sandbox-host/learnops-sandbox-worker.service` runs the sandbox worker (guide, [comment 8210446089](https://github.com/narenccode/learnops/issues/112#issuecomment-8210446089)); the administrator loads the pinned check images (§9.2.1). Workers write `worker_heartbeat` rows; `/health` summarises them. On SIGTERM a worker stops claiming and finishes or releases its job; the sandbox worker also destroys its container.
- **Rollout and rollback:** back up the database (PRD OPS-08); run `grading-migrate` (transactional, a failure rolls back and leaves the previous version running); start the new images; run the `--check` commands and the harness smoke test; to roll back, stop, run the down migration, start the previous image tag. Data-changing migrations are preceded by a backup and have a tested down step.
- **README** (PRD OPS-09): install, configure (every variable), run, check, undo, plus operator steps: set up the sandbox host and firewall; add allowed git hosts and check images; rotate a Moodle token; enrol the service account; read job and write-attempt states; what cannot be undone after release.
- **Backup:** covered by the project-wide procedure for the tool database (PRD OPS-08). The sandbox host holds no persistent data.

## 7. Key decisions and alternatives

Every decision here is (proposed). Each will be recorded in `docs/decisions/` when it is accepted (planned file names; none exists yet).

| Decision | Alternatives considered | Why this one | Record |
|---|---|---|---|
| Job queue in PostgreSQL (SKIP LOCKED, lease, heartbeat) | Redis + a task library; a separate broker | The stack is fixed (PRD §A10); one less service to run and secure | `NNNN-grading-jobqueue.md` |
| Two containers per submission, one after the other: a preparation container clones, an execution container created with no network runs learner code (**decided**, Q57, Q66, guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782); §9.2.2) | One container that clones and then loses its network (the earlier baseline); no clone, code as a file through Moodle (needs PRD changes); a separate ingestion service | Learner code never runs in a container that had a network, so a silent failure of a network removal, and connections or settings outlasting it, cannot happen by construction. Cost: a second container per submission and a volume hand-over; a clone-helper bug still runs with the network, and the shared volume stays untrusted (§9.2.9). Not built or tested | `NNNN-sandbox-lifecycle.md` |
| Sandbox worker runs on the sandbox host with the local Docker socket | Remote Docker API with mutual TLS | No network-exposed Docker API at all; fewer moving parts (Q22) | `NNNN-sandbox-host.md` |
| Docker with hardening options (§9.2.3) inside a dedicated VM (proposed, Q23), independent review before use; evaluate gVisor for the container behind a feature flag (§9.2.9) | gVisor, Kata Containers or Firecracker as the only option now | No new tool without the guide's approval (root `CLAUDE.md` §8); Docker alone is not treated as a complete isolation boundary, so the VM is proposed whatever the runtime; the evaluation itself needs approval (Q16, Q61) | `NNNN-sandbox-runtime.md` |
| Sandbox host reaches the database only through `SECURITY DEFINER` functions with a lease token and a claim cap (**decided**, Q62, guide, 20 Dec 2026, after T54 and the independent review verify the controls) | Table grants to a restricted role (the earlier proposal); results through a separate push channel | A compromised sandbox host cannot read or change other tables if the grants and functions are correct; it can still read and delay at most `GRADING_SANDBOX_MAX_CONCURRENT` check jobs at a time and forge results for the jobs it holds (§9.2.6, §9.2.9) | `NNNN-sandbox-host.md` |
| Per-job work volume with a fixed size and inode cap (§9.2.5) | tmpfs (counts against the 2 GB memory limit); a container storage quota (needs a specific filesystem) | Hard size and inode limits that do not reduce the memory the learner's code gets (Q59) | `NNNN-sandbox-lifecycle.md` |
| Clone step limited to approved destinations by destination IP at the host firewall | Checking the URL in the worker only | A URL check can be bypassed by redirects and DNS; a firewall rule by destination IP is proposed to stop that (lab) | `NNNN-sandbox-egress.md` |
| Overall grade = sum computed in code | Ask the model for a total | FR-G-03 defines the total as the sum; code cannot get arithmetic wrong | in this document |
| Score each criterion with evidence attached; criteria with no machine check get a judgement-only draft | One holistic score per submission | Module rule 4: no score without evidence | in this document |
| One model call per submission version; code validates every criterion | One call per criterion | Consistent criteria, one call's cost; trade-off in §4.3(d) | in this document |
| Write per submission version with preconditions, read-back and compare-and-set (§10.1) | Write per criterion; write without checks | Moodle receives one grade and one feedback; protects against early release and overwriting | `NNNN-grading-write-protocol.md` |
| Approvals are append-only events; write state in `write_attempt` | Update approval rows in place | Audit integrity (FR-G-07); safe retries | in this document |
| Similarity fingerprints computed inside the sandbox | A similarity worker that re-clones repositories; an external service | Learner code is never parsed outside a sandbox; learner work must not leave the lab (C-07, SEC-07) | `NNNN-similarity-method.md` |
| v1 compares only submissions of the same cohort (Student 3's proposed decision, not guide-approved, Q68, §3.1) | Comparing with public repositories; comparing with instructor reference solutions | Matches FR-G-04 and keeps learner work in the lab (C-07, SEC-07). Cost: copying from outside the cohort is not detected | `NNNN-similarity-method.md` |
| Check config as a YAML file on the tools host | Config inside the course package | Grading reads only from Moodle (B4); the package is not available to it | `NNNN-grading-check-config.md` |
| Store capped excerpts with retention | Store nothing; store full text | Evidence quotes must be verifiable and reviewable | `NNNN-grading-excerpts.md` |
| Hosted provider and SDK | — | Decided by the guide on 21 Dec 2026: the owners choose, one provider at a time chosen by setting, no fallback, cap $30 at most; the owner's choice is Gemini, and the `google-genai` licence check is still to be recorded (Q19) | `0033-hosted-model-provider.md` |

## 8. Libraries and licences

Versions: latest release on PyPI on 2026-10-25. Licences: read from PyPI metadata and the upstream licence file on the default branch (recheck at the pinned tag when adding). C-11 allows MIT, BSD, Apache-2.0, and LGPL only as an unmodified library. Hosted provider SDK: not chosen (Q19).

| Library | Pinned version | Licence | Why needed | Alternative |
|---|---|---|---|---|
| FastAPI | 0.162.0 | MIT (PyPI; `LICENSE`) | Web service | — |
| Pydantic | 2.14.1 | MIT (PyPI licence expression; `LICENSE`) | Models and structured-output validation (root `CLAUDE.md` §6; Q67). `requirements.txt` does not pin it yet: pin it with its licence in the first pull request that imports it (FastAPI needs it as well) | — |
| httpx | 0.28.1 | BSD-3-Clause (PyPI; `LICENSE.md`) | Moodle calls, http_ok, provider HTTP | requests |
| psycopg | 3.3.6 | LGPL-3.0-only (PyPI; `LICENSE.txt`): allowed only unmodified | PostgreSQL and the job queue | — |
| jsonschema | 4.26.0 | MIT (PyPI; `COPYING`) | Contract validation | — |
| pytest | 9.1.1 (`requirements-dev.txt`) | MIT (as recorded there) | Tests | — |
| React, TypeScript, Playwright | Not pinned yet | To be checked when pinned (C-11) | Review UI and browser tests (PRD §A10) | — |
| Docker SDK for Python (`docker`) | 7.2.0 | Apache-2.0 (PyPI; `LICENSE`) | Sandbox control on the sandbox host | docker CLI |
| PyYAML | 6.0.3 | MIT (PyPI; `LICENSE`) | Check config (§4.3c) | JSON |
| Dulwich (pure-Python Git; sandbox image only, never on a worker host) | 1.2.19 (PyPI 2026-10-26) | Apache-2.0 OR GPL-2.0-or-later (PyPI; `COPYING`): used under Apache-2.0. Only runtime dependency on Python 3.12: urllib3 2.8.0, MIT (PyPI; `LICENSE.txt`) | `repo_clone` (§9.2) | GNU git executable: rejected, GPL-2.0 is not in C-11 (Q56) |

## 9. Security and privacy

### 9.1 SEC items

| Item | How it is met |
|---|---|
| SEC-01 LTI validation | Through `libs/lti`; not reimplemented here |
| SEC-02 Authorisation | Every route checks role and LTI context, and loads objects by (course, id) (§6.1) |
| SEC-03 Service-account token | Restricted external service + contract-driven client allow-list (§4.1); token in environment only, redacted from logs and errors; capability list recorded after lab work |
| SEC-04 Untrusted code | Sandbox on a dedicated host, §9.2 |
| SEC-05 Uploads | The module receives no uploads. The only file downloaded from Moodle is `report.md` or `report.txt` (proposed): size-capped, checked by content (it must decode as text, or it is refused), assumed virus-free only because it is never executed or served, read as plain text only, never parsed as another format or executed, stored outside any web root until processed, and kept only as a capped excerpt. No other submission file is downloaded or opened in v1 (Q10) |
| SEC-06 Personal data | Only what LTI and B4 provide (SEC-06 names LTI only, and B4 data goes beyond it; raised for the guide in §12.2); learner identity inside grading is `learner_ref`; test data only in the lab (C-07) |
| SEC-07 Data sent to a hosted AI | Only what the task needs (§9.4); the grading rows are **not yet** in `docs/data-map.md`: §9.4 gives the proposed rows, and the owners add them when each feature is built |
| SEC-08 Dependencies | CI runs `pip-audit` on the pinned requirements files (`.github/workflows/ci.yml`, added by PR #227, merged 26 Nov); the release-time check for known critical vulnerabilities is still to be recorded |
| SEC-09 CSRF and cookies | §6.1 |

### 9.2 Sandbox for untrusted learner code

**Scope of the approval.** The guide decided on 25 Nov 2026 ([comment 7157135474](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 3) that this design can be approved **without section 9.2**. Q57 and Q66 are now settled (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)). Section 9.2 stays open until its independent review (Q64) has passed both sign-offs; no learner code runs before then (§13, row 18). Part one of that review covers this two-container text. If the review is not complete at the Release 4 gate, Release 4 ships with repository checks disabled, and they follow in a later patch release (same comment).

**Required by the PRD** (these are requirements, not design choices; PRD §C3.5, SEC-04, §C3.7, App-D, module rule 2):

| Requirement | Source |
|---|---|
| Untrusted learner code runs only in an isolated sandbox, never anywhere else (including a developer's own machine) | (PRD) SEC-04; module rule 2 |
| Two containers per submission, one after the other: preparation (clone) and execution (no network) | (PRD) §C3.5, as amended for Q66 |
| No network after the clone step | (PRD) §C3.5 |
| No network (SEC-04 states no clone exception) | (PRD) SEC-04; see the SEC-04 note below |
| Non-root | (PRD) SEC-04, §C3.5 |
| 2 CPU, 2 GB RAM, 10-minute limit | (PRD) §C3.5; SEC-04 says "CPU/memory/time limits" |
| Read-only base image | (PRD) SEC-04, §C3.5. Required, not "where feasible" |
| Destroyed after each run | (PRD) SEC-04, §C3.5 |
| On a host that runs no other LearnOps service | (PRD) SEC-04, §C3.5 |
| Runs in a worker fed by the job queue, never in a web request | (PRD) OPS-10 |
| A malicious test repository (network attempt, fork bomb, write outside the work directory) is contained **and reported** | (PRD) §C3.7, App-D |

**SEC-04 reading (Q57, decided by the guide on 20 Dec 2026).** SEC-04 says "no network"; §C3.5 says "no
network after the clone step". SEC-04 governs "untrusted learner code" and points to §C3.5. They are read
together: learner code never has a network, and the clone step, which runs no learner code, reaches only
the approved git source. **No SEC-04 compliance is claimed** until the sandbox tests have run.

**v1 decisions** (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782); nothing here has been built or run).

- **Two containers (Q66).** A preparation container clones; an execution container, created with no network, runs learner code. PRD §C3.5 is amended to match.
- **Sequence (§9.2.2).** Take the repository URL from the Moodle workflow; clone in the preparation container without running learner code; destroy it; create the execution container with no network and verify that from the host; run checks and fingerprints; submit the check results; destroy the container and its temporary data.
- **Time (Q58).** 10 minutes for the whole submission, clone included. The value is still to be validated in the lab.
- **Similarity (Q68).** The execution container computes code fingerprints. The cohort comparison stays with the similarity worker (§3.1), and a mentor reviews every flag.
- **Grading.** The container's output is check results and fingerprints. AI drafting stays in the draft worker (§3), because no container has a route to the model interface.

**Check against the PRD** (the design compared with the wording; nothing here has been built or run):

| Requirement | Result | Open item |
|---|---|---|
| §C3.5 two containers per submission (amended, Q66) | Fits | — |
| §C3.5 "no network after the clone step" | Fits by construction: the execution container never has a network | Lab (T55) |
| §C3.5 `repo_clone` and the other checks | Designed; git source is the lab Gitea (Q69) | Lab |
| §C3.5 "10-minute limit" | Scope decided: the whole submission, clone included (Q58) | Lab (value) |
| FR-G-02 checks in the sandbox | Fits | Q23 |
| FR-G-04, B8.4, §C3.7 repositories | Fits; synthetic B8.4 repositories on the lab Gitea (Q69) | Lab |
| SEC-04 "no network" | Reading decided (Q57, above); not yet tested | Lab |
| SEC-04, §C3.5 separate host | **Missing dependency:** required, not provided | Q23 |
| OPS-01, A11 | **Conflict inside the PRD:** all services on `tools`, while SEC-04 forbids that for the sandbox. OPS-10 allows another host, but none is listed | Q23 |
| Git source | **Decided:** the lab Gitea (Q69); whether the sandbox host reaches it is checked in the lab | Lab |

**Isolation does not depend on removing a network.** Learner code runs only in a container created with
no network (§9.2.2 step 4). What remains of the clone step's risk is in §9.2.9.

**Repository cloning** (Q57, decided). Cloning is a preparation step, in its own container, separate from running learner code. No learner code runs during it, it reaches only the approved git source (§9.2.4; Q28, Q69), and learner code runs only in a container that never had a network. Each clone is also recorded for auditing: the job, the source host, the time and the result, never the full URL (written by the submit function, §9.2.6). The submit function writes that record (§12.4).

**Container isolation** (Q66, decided: guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782); PRD §C3.5 amended; the independent review covers it). Two containers per submission, one after the other:

| | Preparation container | Execution container |
|---|---|---|
| Does | Clones the repository, validates the files, prepares dependencies only as §9.2.12 allows | Runs untrusted learner code and the checks |
| Network | Allow-listed sources only (§9.2.4) | None, from creation |
| Both | Non-root, resource limits, read-only base filesystem, all capabilities dropped, no Docker socket mount, destroyed after use (§9.2.3) | Same |

Learner code never runs in a container that had a network, which removes the risks that a network removal fails silently or that a connection or network setting outlasts it. The cost is operational: two containers to start, a volume hand-over, and more cleanup and failure cases (§9.2.2, §9.2.7). It does not remove every clone-step risk: a parser bug in the clone helper still runs with the network attached, and a changed file can cross in the shared work volume, so the volume's contents stay untrusted (§9.2.9).

**Isolation boundary.** Docker is not treated as a complete isolation boundary: containers share the
host kernel (§9.2.9). The design layers controls: a dedicated VM (proposed, Q23; the main boundary), a hardened
container runtime configuration, network denial, resource limits, and a restricted path back to the
database. Section 9.2 is reviewed by someone outside the module in two parts (Q30, Q64): first the design and the configuration, before the malicious test repositories run, and only on the dedicated sandbox VM, never on another machine; then the results of those tests. No real learner code runs until both parts have passed. Stronger runtimes are
evaluated only with the guide's approval (Q16, Q61).

#### 9.2.1 Host (proposed; guide, lab)

- A dedicated VM (proposed, Q23; the PRD requires only a host with no other LearnOps service) that runs no other LearnOps service, holds no LearnOps secrets other than its restricted database credential, and has a deny-by-default firewall (Q22, Q23). Swap is off, so learner data in memory is never written to swap.
- The sandbox worker runs on that host and uses the local Docker socket. The Docker API is never exposed to a network, the web service, or any container; the socket is never mounted into a container.
- The worker reaches only the database, through restricted functions (§9.2.6). Check jobs carry everything the worker needs (repository URL, resolved commands, image key, limits), so the sandbox host reads no files from the tools host.
- Outbound network from the host is only what the clone step needs (§9.2.4) and the database port on the tools host.
- **Docker daemon settings** (proposed, lab): cgroup v2 (needed for reliable memory and process accounting); user-namespace remapping, so UID 0 in a container is not UID 0 on the host (provisional while Q60 is open, §12.3; rootless Docker is the alternative); inter-container communication off (`icc: false`); `no-new-privileges` as the daemon default; IPv6 off on the sandbox networks; API on the Unix socket only, readable only by the worker's user; kernel, Docker, containerd and runc kept patched on a stated schedule (Q63).
- **IPv6 on the host** (proposed; lab; found in the owner's read-only checks and agreed with the peer reviewer): the kernel setting (`disable_ipv6 = 1`) is not enough on its own, because some sockets and the firewall policy stay open. Four places are closed: (1) the kernel setting; (2) the Docker daemon (`ipv6` and `ip6tables` off); (3) the `ip6tables` default policy is DROP for INPUT, FORWARD and OUTPUT, with loopback allowed first so local services keep working; (4) `sshd` listens on IPv4 only (`AddressFamily inet`). `chronyd` is started with `-4`, added to the existing `DAEMON_OPTS` in `/etc/default/chrony` on Ubuntu, not put in place of them, so it creates no IPv6 sockets, including its command port on `::1`; `bindcmdaddress` is not enough, because it sets only the IPv4 address. `cmdport 0` is the fallback if the port should be off altogether (`chronyc` still works for root through the local Unix socket). **How these are applied:** only in a maintenance window, with the current SSH session kept open, `sshd -t` run before `sshd` is reloaded, the firewall safety-net job armed, and a person who can open the VM console available. **How they are checked afterwards:** `ip -6 addr` and `ip -6 route` (whether `::1` is still on `lo` is recorded as found, not assumed), `ss -lun | grep 323` shows no IPv6 socket, `ss -ltn6` shows no listener, and `ip6tables -S` shows the DROP policies.
- **Time** (proposed; lab): the sandbox VM keeps its clock with `chronyd` from one approved NTP server (UDP 123, one destination; §9.2.11), because the firewall blocks the public pool. Until that source is confirmed and its outbound rule is added, time sync is recorded as not passed, and evidence timestamps from an unsynchronised clock are marked as such.
- **Images** are built outside the sandbox host and loaded by digest (Q63): one clone-helper image for the preparation container, and the pre-built course check images for the execution container (Q27, §9.2.12). The worker refuses an image whose digest is not in the configured list. Nothing is pulled from a registry while a job runs. **Who builds and who approves (proposed):** the owner builds each image from a Dockerfile kept in the repository, on a machine other than the sandbox VM; the digest list is a reviewed file in the repository that changes only through a pull request the guide approves (CODEOWNERS); the lab administrator loads the approved list onto the sandbox VM.

#### 9.2.2 Lifecycle of one submission (proposed)

Two containers serve one submission, one after the other, and neither is ever reused (Q4, Q66): the preparation container (step 3) and the execution container (steps 4 to 8). They never run at the same time.

1. **Claim.** The worker claims a `check` job and receives a lease token (§9.2.6). It checks the repository URL: `https://` only; no user name or password in the URL (rejected as `url_not_allowed`); host on the allow-list (otherwise `host_not_allowed`). The total deadline (§9.2.5) starts here.
2. **Create the work volume.** One per job, with a fixed size and inode cap (§9.2.5), labelled with job id and creation time, mounted `nosuid,nodev`. Under the Q59 working assumption (§12.3), a small fixed host helper creates, mounts, unmounts and deletes the volume. It is part of the reviewed image set, takes only a job id and a size from the worker, never reads volume contents, and is the only part of the worker path that needs elevated rights on the VM (provisional).
3. **Clone, in the preparation container.** A container from the pinned clone-helper image with the settings in §9.2.3, attached only to the dedicated clone network (§9.2.4), with the work volume at `/work`. **No learner code runs in this step.** Only the image's fixed helper runs. It clones with Dulwich (§8), not the git executable: `https://` only (no ssh, `git://`, `file://` or local paths), `depth=1`, `recurse_submodules=False`, a clean environment and no user Git config. Dulwich's `clone` runs no hooks (read in its source; recheck at the pinned version). No LFS or filter drivers. A byte cap (`GRADING_SANDBOX_CLONE_MAX_MB`) and a time cap (`GRADING_SANDBOX_CLONE_TIMEOUT_S`). (lab) Confirm redirect and filter behaviour against the pinned version. The worker records the helper's exit code, then force-removes the preparation container, which kills every process in it, and confirms from the host that it is gone. Only the work volume is kept; its contents are untrusted from here on (§9.2.9). If the container cannot be confirmed gone, the run stops with `sandbox_isolation_failed` and no learner code runs.
4. **Create the execution container and verify.** A new container from the course check image named by the `image` key (§9.2.12), with the settings in §9.2.3, created with `--network none`, so it is never attached to any network, and the same work volume at `/work`. Before any learner code, the worker confirms from the host that the container's network mode is `none` and that no network is attached, then has a fixed helper run a probe to a configured address that must fail. If any check fails, the run stops with `sandbox_isolation_failed`, the container is destroyed, and no learner code has run. The in-container helper is not trusted to report this; the host-side inspection decides. (lab) Confirm each of these on the pinned Docker version.
5. **Fixed helpers first.** Still before any learner code: compute similarity fingerprints (§3.1), run `repo_file`, `readme_sections` and `word_count` with a fixed read-only helper (the report comes from Moodle and is not in the repository, so the fetch worker, which holds its full text in memory, §3.1, puts the word count in the job payload (proposed); no report text enters the sandbox), and read the README text for excerpts (§9.5). Paths are resolved and confined to the work volume, including through symlinks. Because no learner code has run yet, learner code cannot affect these results. A clone-helper or Dulwich bug could still have changed files first (§9.2.9).
6. **`command:<name>` checks last,** each as a separate exec with its own time budget (§9.2.5). Only a command defined in the course's check config runs, as an `argv` list, never a command taken from the repository. Pass or fail comes from the exit code the worker observes on the host, never from text the command prints. After each command check, the worker kills the execution container and starts the same container again (a deliberate start by the worker only; the daemon never restarts it), then checks from the host that only the init and idle processes are left, so a background process cannot survive into the next check. After every restart the host repeats the inspection of step 4: network mode `none`, no network attached, the probe fails, and the settings of §9.2.3 are unchanged; if any of these fails, the run stops with `sandbox_isolation_failed` and the container is destroyed. The root filesystem is read-only, so only `/work` and the emptied `/tmp` carry over between checks. (Guide, 29 December 2026, [#112 comment](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074).) A helper inside the container is not used for this: with `--cap-drop ALL` a non-root helper cannot signal another user's processes, and after a fork bomb it could not even start. Files changed by one command check stay visible to the next one for the same submission (residual risk, §9.2.9).
7. **Collect.** Results come back through the worker's exec stream on the host, never through a file in the learner-writable volume. Output is capped per check (§9.2.5) and stored as short evidence marked `learner_originated`.
8. **Destroy.** The execution container is removed (SIGKILL first if anything is still running), the work volume is unmounted and deleted, and the worker confirms both are gone. This happens on success, failure, timeout and cancellation, and in any of them the preparation container is also removed if it still exists.
9. **Submit.** The worker submits all result rows in one call with the lease token (§9.2.6) and releases the job.

If no sandbox worker comes for the job, the tools host ends it and the draft goes ahead with those checks as `error` (§5.3, "When a version's draft is queued"). A worker that returns later finds no such job to claim, and a submit under its old lease is refused. No step above runs on any other host.

#### 9.2.3 Container settings (proposed)

Both containers use these settings, except where a row names one of them.

| Setting | Value | Why |
|---|---|---|
| Image | Preparation: the clone-helper image. Execution: the course check image (§9.2.12). Both pinned by digest from the configured list; non-root `USER`; no setuid or setgid binaries; no compilers or package managers beyond what the course's checks need; no secrets | (PRD) read-only base image; smaller attack surface |
| Root filesystem | `--read-only` | (PRD) read-only base image |
| User | A fixed non-root UID and GID with no match on the host (with user-namespace remapping, Q60) | (PRD) non-root |
| Capabilities | `--cap-drop ALL`; nothing added | No raw sockets, no mounts, no ptrace of other users |
| Privileges | `--security-opt no-new-privileges`; never `--privileged`; no devices | Blocks setuid escalation |
| Syscall and LSM profiles | Docker's default seccomp profile and the AppArmor `docker-default` profile (lab: confirm the AppArmor profile on the VM's distribution); a tighter seccomp profile is optional (Q61) | Reduces reachable kernel surface; does not remove it |
| CPU and memory | `--cpus 2`, `--memory 2g`, `--memory-swap 2g` (no swap beyond memory) | (PRD) 2 CPU, 2 GB |
| Processes | `--pids-limit` (`GRADING_SANDBOX_PIDS`), `--init` so orphans are reaped | Fork bombs; zombie processes |
| File limits | `--ulimit nofile`, `--ulimit fsize` (no larger than the volume), `--ulimit core=0` | Descriptor exhaustion; no core dumps with learner data |
| Writable paths | Work volume at `/work` (`nosuid,nodev`); `/tmp` as tmpfs `rw,nosuid,nodev,noexec`, size `GRADING_SANDBOX_TMPFS_MB` (counts against memory) | Writes only where intended |
| IPC and namespaces | `--ipc private`; default PID, mount, UTS and network namespaces; never host namespaces | No sharing with the host or other containers |
| Network | Preparation: the dedicated clone network only. Execution: `--network none` from creation, never attached to a network | §9.2.4; Q66 |
| Logging | `--log-driver none` | Otherwise the daemon keeps learner stdout in log files on the host disk |
| Restart | `--restart no` | A killed container must stay dead: the daemon never restarts it. Only the worker starts the execution container again, deliberately (§9.2.2 step 6) |
| Environment | Cleared; only fixed values (for example `PATH`, `HOME=/work/home`, `LANG`). No database URL, token or key | No secrets reach a container |
| Mounts | Only the job's work volume (the same volume, handed from the preparation to the execution container). Never the Docker socket, host paths, `/proc` or `/sys` overrides | No path out of the container |
| Labels | `learnops.sandbox=1`, job id, creation time | Reaper and reconciliation |
| Runtime | `GRADING_SANDBOX_RUNTIME` (`runc` now; `runsc` only if Q61 approves it) | Feature flag for a stronger runtime |

#### 9.2.4 Network (proposed; lab)

- **The execution container never has a network** (`--network none`; loopback only inside the container). This is a design requirement, not a tested result (T55).
- **During the clone step** the preparation container is on one dedicated Docker bridge network, with inter-container traffic off and IPv6 off. IPv6 is closed on the host in four places (§9.2.1, "IPv6 on the host"). The `--check` probes below prove only that IPv6 egress from the clone network is blocked; the host's own settings (`disable_ipv6`, the `ip6tables` policy, `sshd`, `chronyd`) are checked with the commands listed in §9.2.1.
- **Host firewall** (rules in the Docker-reserved filter chain so Docker does not overwrite them; lab): from the clone network, allow only TCP 443 to the IP addresses of approved destinations (`GRADING_CLONE_ALLOWED_HOSTS`: the lab Gitea, Q28, Q69); deny DNS altogether, loopback, private ranges, link-local ranges, the cloud-metadata address and everything else, including every other DNS server and DNS over HTTPS. Enforcement is by destination IP, so a redirect or a DNS answer pointing to an internal address should not reach it. A destination with changing addresses would need a different design (Q28).
- **No DNS from the clone network** (decided by the guide on 28 Dec 2026, [#112, comment 8149334104](https://github.com/narenccode/learnops/issues/112#issuecomment-8149334104); lab): there is no resolver on the sandbox VM. The lab code server is cloned **by its address**, because its certificate lists only that address and no DNS name (decided by the guide on 29 Dec 2026, [comment 8184273991](https://github.com/narenccode/learnops/issues/112#issuecomment-8184273991)): the repository URL and the allow-list use the address, and no `--add-host` is used. For an approved git host reached by name, the worker gives the preparation container its address when it creates it (`docker run --add-host <host>:<address>`). The addresses come from maintainer-set configuration, never from the repository or the job, and match the firewall's allowed destination. Every DNS query from the clone network is dropped, including one sent through Docker's embedded resolver (`127.0.0.11`), and no outbound DNS rule is added on the VM. Certificate checking stays on, against the name or address in the URL. A host whose address changes needs the configuration and the firewall rule changed together.
- **Sandbox VM firewall** (lab): inbound SSH only from an administrator address; outbound only to the database port on the tools host, the approved destinations, the one approved NTP server (UDP 123; §9.2.1, "Time"), and the patch source during maintenance. The NTP server is given as a fixed address, so the host needs no DNS for it, and the rule applies to the host only, not to the clone network.
- `grading sandbox --check` re-runs the probes (internal address, metadata address, IPv6, a non-allowed host, a lookup of a non-approved name, also through `127.0.0.11`) and fails if any of them connects or resolves. It also fails if an approved host's configured address differs from the firewall's allowed destination, or if an outbound DNS rule exists on the VM. A failed lookup alone does not show that the query was dropped, because the VM has a local resolver: the drop is confirmed on the VM.

#### 9.2.5 Limits and timeout behaviour (proposed; starting values tuned in the lab)

| Limit | Value | Enforced by | When hit |
|---|---|---|---|
| CPU | 2 (PRD) | cgroup | Code runs slower; time limits still apply |
| Memory | 2 GB, no extra swap (PRD) | cgroup | Container or process killed by the kernel; the worker reads the out-of-memory flag from the host: `error` / `memory_limit` |
| Processes | `GRADING_SANDBOX_PIDS` (256) | cgroup | New processes refused; recorded as `pids_limit` when the host-side cgroup counter shows the limit was reached (lab: confirm the counter is readable) |
| Work volume | `GRADING_SANDBOX_WORKDIR_MB` (512), fixed inode count | Per-job volume (provisional, Q59, §12.3) | Writes fail; `disk_limit` if the volume is full at the end of the check |
| `/tmp` | `GRADING_SANDBOX_TMPFS_MB` (64), counted against memory | tmpfs | Writes fail |
| Open files | `GRADING_SANDBOX_NOFILE` (1024) | ulimit | Calls fail inside the container |
| Output per check | `GRADING_SANDBOX_OUTPUT_KB` (64) | Worker reads the stream and discards the rest | Evidence kept up to the cap, marked `output_truncated`; worker memory stays bounded |
| Clone | `GRADING_SANDBOX_CLONE_TIMEOUT_S` (120), `GRADING_SANDBOX_CLONE_MAX_MB` (200); unvalidated starting values (lab) | Helper caps, and the host deadline as a backstop | `clone_timeout` / `repo_too_large` |
| Per check | `GRADING_CHECK_TIMEOUT_S` | Host deadline | Learner processes killed; `error` / `check_timeout`; later checks continue if the total budget allows |
| Total | `GRADING_SANDBOX_TIMEOUT_S` (600, the PRD's 10 minutes; proposed, pending testing, Q58) | Host deadline | SIGKILL; remaining checks `error` / `sandbox_timeout` |
| Concurrent containers | `GRADING_SANDBOX_MAX_CONCURRENT` (2) | Worker | Further jobs wait in the queue |

**Timeout semantics** (Q58, decided by the guide on 20 Dec 2026; the value is subject to lab validation). The 10 minutes is wall
time for the whole submission, from claim (step 1) to the end of the run, both containers and the clone
included. Whether 10 minutes is enough is still to be found by testing. The worker
enforces it with a monotonic clock on the host. A `timeout` inside the container is used only as a
convenience and is not trusted. When the total runs out: `docker kill` with SIGKILL (a process cannot
catch it), then forced removal. Results of checks that finished are kept; the rest are `error` with
`sandbox_timeout`; nothing counts as a pass. The reaper (§9.2.7) removes anything older than the total
plus `GRADING_SANDBOX_REAPER_GRACE_S`. If the Docker daemon stops responding, the worker stops claiming
jobs, its heartbeat shows the problem on `/health`, the lease expires and the job returns to the queue
(§5.3).

**Stage budgets** (proposed for the lab, inside the decided Q58 scope). A configurable budget per stage, as initial design values that have not been tested on any lab host:

| Stage | Variable | Budget |
|---|---|---|
| Setup (volume, both containers, isolation check) | `GRADING_SANDBOX_SETUP_TIMEOUT_S` | 60 s |
| Repository clone | `GRADING_SANDBOX_CLONE_TIMEOUT_S` | 120 s |
| Code execution, all checks together | `GRADING_SANDBOX_EXEC_TIMEOUT_S` | 300 s |
| Cleanup | `GRADING_SANDBOX_CLEANUP_TIMEOUT_S` | 30 s |
| Overall deadline | `GRADING_SANDBOX_TIMEOUT_S` | 600 s (10 minutes) |

The 10-minute overall deadline stays a proposed limit, pending testing. The stage budgets add up to 510 s, inside the 600 s deadline, with 90 s spare for variation, so each budget is a real allocation and no stage is cut to make room for another. `GRADING_CHECK_TIMEOUT_S` stays the limit for one check, inside the code-execution budget. Removing the containers is part of cleanup and counts towards the 600 s (the stricter reading; if the guide decides otherwise, only the 30 s reserve changes). A stage that overruns its budget ends with a reason code and no check counts as a pass, the same rule as for the overall timeout above.

**Dependencies.** No package is installed during a run (§9.2.12), so there is no dependency stage and no stage is cut first.

**Host sizing** (lab): the sandbox VM needs at least `GRADING_SANDBOX_MAX_CONCURRENT` × (2 CPU, 2 GB, work
volume size) plus room for the worker and the operating system.

#### 9.2.6 Result collection and database access (Q62 decided by the guide on 20 Dec 2026, with the claim cap; holds only after T54 and the independent review verify these controls)

- The sandbox-host database role has no table grants. It can only call `SECURITY DEFINER` functions in the grading schema: claim a `check` job (returns the payload and a random lease token), extend the lease, and submit results.
- The submit function checks the lease token and that the job is still `running`; accepts only the check keys listed in that job's payload; limits row count and evidence size; and writes `submission_check`, `similarity_fingerprint` and README `submission_excerpt` rows in one transaction. Any mismatch is refused and recorded in `shared.audit_log` under `system:sandbox`. The same function inserts one audit row for each clone (job id, host name only, outcome, time; never the full URL), so the sandbox role still holds no table grant.
- **Claim cap** (decided with Q62). The claim function refuses a new `check` job while jobs held by the sandbox-host role that are still `running` with an unexpired lease number `GRADING_SANDBOX_MAX_CONCURRENT` or more. The cap is held in the database, set from the tools host, never taken from an argument of the call, so a compromised VM cannot raise it; how it is stored is decided in the migration pull request. This limits payload reads and queue delay to that many jobs at a time, instead of the whole queue.
- The functions are created and dropped by the grading migrations (§5.3); their tests are T54.
- **Function hardening (proposed).** Every `SECURITY DEFINER` function is owned by a dedicated non-login role that holds only the grants it needs, is created with `SET search_path = pg_catalog, grading, pg_temp` (never `public`; `pg_temp` is named last, because a temporary table or type is otherwise found first) and uses schema-qualified names in its body, and has `REVOKE ALL ON FUNCTION ... FROM PUBLIC` followed by `GRANT EXECUTE` to the sandbox-host role only. T54 adds three tests: `PUBLIC` cannot execute them, a function with the same name in another schema is never picked up, and temporary objects never run inside them. A catalogue test holds every `SECURITY DEFINER` function of every module to a `search_path` that ends with `pg_temp`.
- **The database route from the sandbox VM (proposed; lab).** The connection uses TLS with `sslmode=verify-full` against a certificate authority used only for this database, not the lab's other authority: it is made on the tools host, its key is readable by root only and never leaves that host or enters Git, and the sandbox VM holds only its public certificate. `pg_hba.conf` has one `hostssl` line for the sandbox-host role from the sandbox VM's address only, with `scram-sha-256`, no `trust` and no wildcard address, and PostgreSQL listens only on the tools host's own interfaces. The tools host's firewall allows the database port from the sandbox VM only, and the sandbox VM's firewall allows outbound to that port only (§9.2.4). The password is an environment variable on the sandbox VM and is rotated with the Moodle token (§6.4). The residual risk stays in §9.2.9.
- **Limit of this control.** The lease token limits what a host can *submit*; the claim cap limits how many jobs it holds at once, not which queued jobs it gets. An ended job's payload is emptied after `GRADING_RETENTION_DAYS` (Q72), so old jobs cannot be read through this route either.
- Evidence is learner-controlled text. It is size-capped, marked `learner_originated`, HTML-escaped wherever shown (§9.5) and never treated as instructions.

#### 9.2.7 Cleanup, reaper and recovery (proposed)

- **Normal end:** the preparation container removed after the clone (step 3), the execution container removed, the volume unmounted and deleted, and each removal confirmed (step 8). The worker does not rely on Docker's auto-remove.
- **Processes:** killing the container kills every process in its cgroup. Between command checks, learner processes are killed (step 6).
- **Reaper:** runs periodically and once on `grading sandbox`. It removes any container labelled `learnops.sandbox=1` older than the total limit plus the grace period, and any work volume with no live container.
- **Startup reconciliation:** when the worker starts, it removes every labelled container and volume left from before, because none of them can belong to a live job of this worker.
- **Worker killed mid-run:** the reaper and reconciliation remove what was left; the lease expires and the job is retried up to `max_attempts` (§5.3). `container_orphaned` is recorded.
- **Daemon restart mid-run:** containers are not restarted (`--restart no`); the job is retried as above.
- **Cancellation** (§6.1): the worker stops the job at the next step and destroys whichever container exists.

#### 9.2.8 Threat model (proposed)

The attacker controls the repository content and the text of the submission. Assets: the sandbox VM,
the tools host and database, other learners' submissions and results, the lab network, and the
correctness of check results.

| Threat | Main mitigations | What remains |
|---|---|---|
| Network access from learner code (exfiltration, scanning the lab, reaching metadata) | Learner code runs only in the execution container, created with `--network none` and checked from the host before it runs (§9.2.2 step 4, §9.2.4); the VM firewall | A container created with the wrong setting is stopped by the host check; T28, T55 and T57 are planned, not run |
| Clone step reaching internal hosts (redirects, DNS answers, internal URL) | No learner code during the clone; https-only URL rules; firewall allow-list by IP; IPv6 off | Bugs in the clone helper or Dulwich, while a network is attached (§9.2.9) |
| Malicious repository content during clone (hooks, submodules, LFS, filters, very large or compressed-object bombs) | Dulwich with no hooks or submodules; no filters; byte and time caps; capped volume | Parser bugs (§9.2.9) |
| Escape to the sandbox VM (kernel or runtime bug) | Non-root, user-namespace remapping, all capabilities dropped, no-new-privileges, seccomp, AppArmor, no socket or devices, patched kernel and runtime; the VM boundary (proposed, Q23) | Shared-kernel risk (§9.2.9) |
| Abuse of the host volume helper (provisional, Q59) | Fixed arguments (job id, size) validated by the helper; never reads or runs volume contents; filesystem image mounted `nosuid,nodev`; no container can call it | A filesystem-driver bug triggered by a crafted image, reachable only after the learner has written to it; contained by the VM (proposed, Q23) |
| Resource exhaustion (CPU, memory, fork bomb, disk, inodes, output, time) | §9.2.5 limits; host-side deadline; concurrency cap | A malicious submission can still use its full 10 minutes and slow grading for others |
| Writing outside the work directory, or path and symlink tricks in file checks | Read-only root; only the volume writable; path resolution and confinement in the helper | — |
| Tampering with check results | Fixed helpers run before learner code; pass or fail from exit codes on the host; results never read from the volume | A command check can affect later command checks of the same submission (own grade only); a clone-step bug could change files first (§9.2.9) |
| Forged results after an escape | Restricted database functions with lease tokens (§9.2.6); mentor review of every draft (C-09) | Forged results for jobs the compromised host holds |
| Database route from the VM (decided, Q62) | One restricted credential; no table grants; `SECURITY DEFINER` functions with lease tokens and a claim cap (§9.2.6); the database port is reachable only from the VM (§9.2.11) | The route reaches a database server outside the VM boundary: its login handling, bugs in the function code, and up to `GRADING_SANDBOX_MAX_CONCURRENT` held jobs (payload and delay). See §9.2.9 |
| Learner data left behind | Volume deleted; logging driver off; core dumps off; swap off | Data in host memory until overwritten |
| Learner text attacking the review UI or the model | Escaping, CSP, code-side validation (§9.5) | See §9.5 |
| Secrets exposed | No secrets in containers; only the restricted database credential on the VM | That credential if the VM is compromised (§9.2.9) |

#### 9.2.9 Residual risks and stronger isolation (proposed; guide)

These risks remain after every control above. They are listed so the independent reviewer (Q30, Q64)
and the guide can accept them or ask for more.
- **Shared kernel.** All containers on the VM share one kernel. A kernel bug reachable through the syscalls the seccomp profile allows can lead to a container escape. The proposed VM (Q23) is the boundary that would then protect the rest of the lab, except for the database route described below.
- **Runtime bugs.** Container runtimes (runc, containerd, Docker) have had container-escape vulnerabilities in the past. Specific advisories are to be found and verified by the reviewer before being cited here. Patching (Q63) reduces this risk but does not remove it.
- **The database route and credential (residual risk accepted by the guide with the claim cap, guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782), after T54 and the independent review verify its controls).** The sandbox VM has a network route to the database port on the tools host and holds one restricted credential. An attacker who escapes onto the VM therefore reaches a database server, which is outside the VM boundary. What that route exposes:
  - the database server's own login handling, which this design does not cover;
  - the code of the `SECURITY DEFINER` functions (§9.2.6), where a bug such as unsafe SQL or a wrong privilege could give more access than the role's grants;
  - the check jobs: a compromised VM could read the payload of the jobs it claims (repository URLs, commands, image key) and, by claiming without submitting, delay grading until each lease expires; the claim cap (§9.2.6) limits both to `GRADING_SANDBOX_MAX_CONCURRENT` jobs at a time;
  - forged results for the jobs it holds.

  Mentor review of every draft (C-09) limits the effect on grades, not on the queue or the payloads. The role cannot read or change other tables only if the grants and the functions are correct, which is what T54 and the independent review (Q30, Q64) are for. The claim cap is adopted; a push channel is not (§12.4).
- **Firewall drift.** A later rule change can open egress. `grading sandbox --check` probes (§9.2.4) detect this only when they are run.
- **The preparation container and the shared volume** (what remains with two containers, Q66):
  - A parser bug in the clone helper or Dulwich would run while the network is attached, and could reach approved destinations.
  - Such a bug could leave a changed file in the work volume, which the execution container then reads. The volume's contents stay untrusted; `/tmp` and processes do not cross, because the preparation container is destroyed.
  - The hand-over adds failure cases: a preparation container that is not fully removed. The worker confirms removal before it creates the execution container (§9.2.2 step 3).
  - Removed by construction: a silent failure of a network removal, and connections or network settings outlasting it. T57 now checks that no process or connection from the clone step reaches the execution container.
- **Side channels** between containers running at the same time (timing, shared caches). Low impact for this use; `GRADING_SANDBOX_MAX_CONCURRENT=1` removes it at a throughput cost.
- **Same-submission interference** between command checks (step 6).
- **Detection limits.** With no network, a network attempt fails inside the learner's program and is visible only as that check's result and evidence; the host does not see it separately. The guide accepted this as "reported" (§C3.7) under the Q65 definition in §12.3.
- **Throughput denial.** A submission that uses its full limits delays the queue.

**Stronger isolation to evaluate** (proposed; needs the guide's approval as a new tool, Q16, Q61):
- **gVisor** (`runsc`), an OCI runtime that handles most system calls in user space, so learner code reaches far less of the host kernel. It plugs into Docker as a runtime, so the stack stays Docker. Licence reported as Apache-2.0 (verify at the pinned version, C-11). Costs to measure: compatibility with the course check images, and speed. Proposal: an evaluation that runs T27 to T55 and T57 under `runsc` for the execution container behind `GRADING_SANDBOX_RUNTIME` (T56), recorded in `NNNN-sandbox-runtime.md`.
- **Kata Containers or Firecracker** (a small virtual machine per container): stronger, but they need nested virtualisation on the lab VM (lab). Noted, not proposed for v1.
- Whatever the runtime, the dedicated VM stays part of this proposal (Q23).

#### 9.2.10 Logging, secrets and learner data (proposed)

- Worker logs are structured JSON (PRD OPS-04) with job id, check key, result, reason code and timings. Never logged: learner output, file contents, file names from the repository, excerpts, or the full repository URL (host name only).
- Container output is never written to the host disk by Docker (`--log-driver none`). The worker keeps only capped evidence, in memory until submitted.
- No secret enters a container. The only secret on the VM is the restricted database credential, held by the worker process, which runs outside every container's PID namespace.
- The cloned repository exists only in the per-job volume and is deleted with it. No submission file or repository is stored elsewhere (§5.3). The data-map row for "cloned repository: sandbox volume only, deleted after the run" is added when the feature is built (§9.4).

#### 9.2.11 Operational dependencies (guide, lab)

| Dependency | Needed for | Owner or decision |
|---|---|---|
| A host that runs no other LearnOps service (required by SEC-04; **not provided by A11**; proposed as a dedicated VM; no host is assumed here) | SEC-04 host rule | Guide, lab administrator (Q23, Q63) |
| Firewall rules on the sandbox VM and for the clone network, with no DNS rule; each approved git host's fixed address in the sandbox configuration | §9.2.4 | Lab administrator; reviewed in Q64 |
| The lab Gitea as the git source (Q69, decided), reachable from the sandbox host at a fixed address (checked in the lab; no address is written here) | Clone allow-list | Owner, as delegated by the guide for routine sandbox work (Q28, Q69) |
| Database port on the tools host reachable only from the sandbox VM, over TLS with one `hostssl` line (§9.2.6; the route is a residual risk, §9.2.9) | §9.2.6 | Lab administrator |
| Image build and digest list: the owner builds each image from a Dockerfile in the repository outside the sandbox VM; the digest list changes only by a pull request the guide approves; the administrator loads it onto the sandbox VM | §9.2.1 | Owner builds; the guide approves each digest change (Q27, Q63) |
| One approved NTP server for the sandbox VM, reachable on UDP 123 from the host only (not from the clone network); no address is written here | §9.2.1 (Time), time sync evidence | Guide, lab administrator; the owner adds the outbound rule once it is confirmed |
| Kernel with cgroup v2; Docker with user-namespace remapping or rootless mode | §9.2.1 | Lab (Q60) |
| Patch schedule for kernel and runtime; monitoring of worker heartbeat | §9.2.9 | Guide, lab administrator (Q63) |
| Named independent reviewer and checklist | Gate before any learner code runs | Guide (Q30, Q64) |

#### 9.2.12 Dependency policy for `command:` checks (proposed)

No package can be installed in the execution container, which has no network, so check images are pre-baked per course
with dependencies already present, chosen by the `image` key in the check config; no package mirror
in v1 (Q27, decided by the guide on 20 Dec 2026). The PRD's example `command:setup` ("Repo builds") must be read with this policy (§12.2). A repository that needs a package that is not in its course's image gets the result `error` with reason `dependency_missing`, and the mentor sees "grade manually". Because pass or fail comes from the exit code alone (§9.2.2 step 6), a missing package cannot be told from a failing check by the exit code. **(Proposed):** `dependency_missing` is reported only when the check config lists the command's `requires` packages (§4.3c) and a fixed pre-check helper finds one absent in the image; otherwise a failed command is a plain `fail` and the mentor sees its evidence.

**Dependency alternatives** (Q27 decided: pre-baked images; the mirror stays a later option). Dependency installation must comply with the approved sandbox network restrictions (§9.2.4). No unrestricted network access is assumed, and learner code never has a network. Two alternatives are for the guide's review:
- **Pre-baked dependencies** (the policy above): nothing is fetched while a submission is processed, so the sandbox needs no network for packages.
- **Approved package mirror**: a mirror added to the approved destinations, reached only before learner code runs. It needs the guide's approval, a lab host, and a change to the policy above and to §9.2.4.

Whichever is chosen, package installers can run code from the package, so installing what a learner's repository names is not free of learner-controlled code (§12.4).

### 9.3 http_ok (runs outside the sandbox)

(PRD §C3.5) The URL from the submission must return HTTP 2xx within 10 s. The http_check worker (proposed): runs no learner code; accepts only http(s) URLs; resolves the name once, connects to that address, and refuses every address that is not globally routable (Python's `ipaddress` reports `is_global` as false), which includes loopback, private ranges, link-local, shared address space `100.64.0.0/10`, `0.0.0.0/8`, `198.18.0.0/15`, multicast and reserved ranges, the IPv6 equivalents (`::1`, unique local `fc00::/7`, link-local, and the IPv4-mapped and NAT64 forms of the IPv4 ranges), the cloud-metadata addresses (`169.254.169.254` and its IPv6 form) and the lab's own ranges, after normalising numeric forms (decimal, octal, hexadecimal and short IPv4 forms), repeating the check on every redirect and again for the connected address, so DNS rebinding cannot reach internal lab services; limits the number of redirects and the size of the response; stores only the status code and timing.

### 9.4 Data sent to an AI provider (for `docs/data-map.md`)

| Data item | Sent to | Why |
|---|---|---|
| Marking-table criteria and "full marks when" text | model provider | To draft each criterion |
| Machine-check results (pass / fail / error, short evidence) | model provider | Evidence for the draft |
| Excerpts from the learner's README and report (capped, best-effort scrubbed) | model provider | Judgement criteria; quoted as evidence |
| Never: learner name, email, LTI sub, Moodle ids | — | Not needed for the task (SEC-07) |

With the hosted provider, these items leave the lab. They are listed in the data map, and the comparison study uses only the fixed B8.6 set (module rule 7).

**Rows proposed for `docs/data-map.md`** (columns: item, stored where, sent to, kept for, why; the data map is updated by the owners when the features are built):

| Data item | Stored where | Sent to | Kept for | Why |
|---|---|---|---|---|
| README and report excerpts (capped) | `grading.submission_excerpt` | model provider (scrubbed) | `GRADING_RETENTION_DAYS` (30 days by default) | Evidence and judgement criteria |
| Check results and evidence | `grading.submission_check` | model provider (short evidence) | `GRADING_RETENTION_DAYS` (30 days by default) | Draft and review |
| Similarity fingerprints and flags | `grading.similarity_*` | not sent | `GRADING_RETENTION_DAYS` (30 days by default) | Similarity flags |
| Job payload: demo link (`http_check`), repository URL (`check`) | `grading.job.payload` | not sent to a third party (the check opens the link; the sandbox clones the URL) | Emptied `GRADING_RETENTION_DAYS` after the job ended, with `requested_by` cleared; the row keeps its other audit columns per project retention (Q72) | Running the checks |
| Cloned learner repository | Per-job sandbox work volume on the sandbox host only (§9.2.2) | not sent | Deleted at the end of the run | Machine checks and fingerprints |
| Drafts, approvals, write attempts | `grading.draft`, `grading.approval`, `write_attempt` | Moodle (approved grade and feedback only) | per project retention | Review and audit |
| Model and speech call metadata | `shared.model_calls` | not sent | per project retention | Cost and audit; no content, no audio path |

### 9.5 Learner-controlled content, injection, reproducibility

- **Escaping.** All learner-originated text (README, report, command output, filenames, evidence) is HTML-escaped wherever shown; no raw HTML rendering anywhere in the review UI; a strict Content-Security-Policy on the grading pages.
- **Prompt injection** (proposed): learner text is passed as clearly marked data, never as instructions. The model has no tools. Scores are accepted only through the code-side validation (§4.3d), so an injected instruction cannot raise a score above what the checks and verified evidence allow **for a criterion that has a machine check**. For a judgement-only criterion no check bounds the score, so an injected instruction could still raise that criterion's draft up to its full marks; what limits it is the marked-data rule, the quoted evidence, the label "judgement, not checked" on such a draft, and the mentor's approval of every draft (C-09).
- **Feedback is untrusted.** The mentor sees the exact text and total that will be written; the mentor-approved text is what is sent, composed by a deterministic plain-text template (one block per criterion with name, score out of maximum, approved feedback). The write format is set explicitly in the call (lab: which format Moodle stores).
- **Grade composition.** The grade written is the sum of the final criterion scores from the latest approval events. The marking table's total points must equal the assignment's maximum grade read through B4; otherwise the write is refused with `grade_scale_mismatch`. No automatic scaling in v1.
- **Excerpts.** The whole README and report up to the caps; if cut, the excerpt is marked `truncated` and any criterion that depends on it is flagged for the mentor. No silent truncation. Best-effort scrubbing before storing and sending removes email addresses, phone-number patterns and URLs that contain credentials; names in free text cannot be removed reliably and the data map says so.
- **Reproducibility.** A draft set records the model name and `prompt_version` from `meta`; `input_hash`, temperature and seed are not part of B5 v1 (decision 0001 #8). Temperature is 0 where the provider supports it. This does not guarantee identical output on re-run, and the README says so. Drafts are immutable once stored.

## 10. Error handling

### 10.1 Grade write protocol (proposed)

A write is made per submission version, never per criterion, and only when every criterion of that version is resolved (approved or edited; none rejected or pending).

**Preconditions,** checked by the write worker immediately before the Moodle call. Any failure stops the write, records the reason and changes nothing in Moodle:
1. The approval events being written are the latest for that version, and the version is not `stale`.
2. Moodle's current submission state equals the snapshot taken at fetch (identifying fields: B4 §5 check 3).
3. The assignment's marking-workflow setting is on (read through B4; which function exposes it is B4 §5 check 2). With marking workflow off, the write is refused before anything is sent (B4 R13; the guide on PR #72, [comment](https://github.com/narenccode/learnops/pull/72#issuecomment-6894416288), item 2). If no function exposes the setting, writes stay blocked.
4. The learner's current state is not already `readyforrelease` or `released` (B4 R3; lab 25 Nov 2026: a write over either looks successful, and over `released` it pulls the grade back from the gradebook), and no grade by another grader was entered after the snapshot (B4 §5 check 5).
5. The marking table's total equals the assignment's maximum grade, and the grading type is points.
6. The text to be written is exactly the text the mentor saw in the review preview.
7. `attemptnumber` is the explicit attempt being graded, never `-1` (B4 R2); the read-back matches that attempt.
8. The learner's state can be read and is one of the known marking-workflow values; otherwise the write is refused as `REFUSED_STATE_UNKNOWN` (B4 R12, R6).
9. The grade is a number from 0 to the assignment's maximum grade (B4 R9); Moodle would ignore anything else with no error (lab check 15), and an ignored grade still changes the state.
10. `applytoall` and `addattempt` are both `0`; the client refuses any other value, a missing value or a bool before sending (B4 R15).
11. The assignment's feedback-comments plugin is enabled (read from `configs`; on by default in the lab). If it is off and a comment is to be sent, the write is **refused** with outcome `REFUSED_COMMENTS_OFF` (B4 R17, in the contract since PR #251; enforced in `libs/moodle_ws` (`grade_write.py`), run on fakes only; name accepted by the guide on 26 Nov; a B4 rule, fail closed; accepted by the guide with this fix on 26 Nov, [comment 7176861189](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), item 3), because Moodle would drop the comment silently and any failure stops the write.
12. **Multiple marking (a design rule, not part of B4; the guide chose it on 26 Nov, [comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 2).** A write is allowed **only when `markingallocation` is present and 0**; it is refused when the field is absent or has any other value. This also covers allocation with a single marker. It does not use `markercount`, which the lab showed is 2 on every assignment (saved check-2 output, 25 Nov). **Not run in the lab:** a grade write with marking allocation on, and the options "Maximum mark" and "Average mark" (a write may be stored only for the service account, or ignored; `written` covers grade and state only). They stay "not tested"; the design refuses such an assignment anyway. The alternative of refusing only when `markingallocation` is 1 and `markercount` is above 1 was not chosen, because a missing or odd value would let a write through.
13. Immediately before the write, `mod_assign_get_grades` is read for the learner's attempt, and the write is refused if the learner already has a grade. **The rule does not depend on how Moodle shows "no grade"** (guide, issue #112, 26 Nov, [comment 7190567102](https://github.com/narenccode/learnops/issues/112#issuecomment-7190567102)): a grade value of **0 or more** means the learner has a grade and the write is refused; no row, an empty or null value, or a negative value (such as `-1`) means no grade and the write goes ahead, so a grade cleared in Moodle is never refused, whatever form it takes. Outcome `REFUSED_ALREADY_GRADED` (B4 R16, in the contract since PR #251; enforced in `libs/moodle_ws` (`grade_write.py`), run on fakes only; accepted by the guide, [comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 4). This narrows the release race and stops LearnOps overwriting a mentor's own unreleased grade (guide, #112, [comment 7176860581](https://github.com/narenccode/learnops/issues/112#issuecomment-7176860581), 26 Nov; decision 0019). **Not run in the lab:** a learner with no grade row, and a grade cleared in Moodle's grading screen; they are welcome as confirmation, recorded in decision 0019, and do not block the B4 freeze.
14. The course is not in separate-groups mode (the course and assignment `groupmode`, both returned by B4). Such a course is refused with its own outcome `REFUSED_GROUP_MODE` (accepted by the guide, [comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 4; B4 R18, in the contract since PR #251; enforced in `libs/moodle_ws` (`grade_write.py`), run on fakes only), because the 5.3 source returns an empty list with no error for an account without `moodle/site:accessallgroups` that is in no group (guide, issue #112, 26 Nov).

**Call order:**
1. Insert a `write_attempt` row with status `intent`, the values to be written, the snapshot, a unique idempotency key (version plus approval event id), and the previous Moodle grade, feedback and state if readable (shown to the mentor, who undoes a grade in Moodle by hand, §10.1).
2. Call `mod_assign_save_grade` with workflow state `readyforrelease` (the only allowed state; the client allow-list refuses others). The workflow state is sent in this one call; there is no second write call, because the guide dropped `mod_assign_set_user_flags` on 11 November. The attempt is `written` only after the read-back passes.
3. Read back the stored grade and its attempt number with `mod_assign_get_grades`, and the workflow state through B4, and compare with the intent. The grade comes back as text, so compare numbers, not strings. `mod_assign_get_grades` is the guide's decision 1 on the B4 findings pull request (#64, [comment](https://github.com/narenccode/learnops/pull/64#issuecomment-6816819022), item 1) and is in the merged B4 contract (§2, R1). Lab 25 Nov 2026 (B4 check 6): a comment sent in `plugindata` is stored, but no B4 function returns it before release, so `written` covers the grade and the state only; the mentor checks the comment in Moodle's grading screen.
4. Mark the attempt `written` only if the read-back matches. If it differs, mark `mismatch` and show the mentor the difference. Never retry silently.

**Locked grades (B4 R3; the guide's decision on PR #80, 15 Nov, [comment](https://github.com/narenccode/learnops/pull/80#issuecomment-6902710297)).** `libs/moodle_ws` refuses the write before sending if the state is already `readyforrelease` or `released`. After the write, a state that ends `released` is `NOT_VERIFIED` on both versions, so the attempt is `mismatch`. On 5.3 a grade locked between the check and the write keeps its old value and the read-back catches it. On 4.5 the code overwrites it (lab check 16), and a race in which another grader sets `readyforrelease` between the check and the write cannot be told apart from a normal write: it is reported as written. This is an accepted, documented limitation; the release notes name it. The pre-write read of `mod_assign_get_grades` (precondition 13) narrows the race.

**Unknown outcome** (timeout or lost response): the attempt is `unknown`. LearnOps never writes again by itself (B4 R11, item 11 of the guide's answers on PR #64, [comment](https://github.com/narenccode/learnops/pull/64#issuecomment-6816819022); the guide on PR #72, 15 Nov, [comment](https://github.com/narenccode/learnops/pull/72#issuecomment-6894416288): R11 wins over the earlier text here, and the mentor-confirms step is its item 3). It reads back once and shows the mentor the result: if Moodle already holds exactly the intended values, the attempt waits for the mentor to confirm it (B4 R14) and is marked `written` only then; if it holds other values and the identifying fields changed, mark `conflict`; if it holds the pre-write values, the mentor decides whether to send the write again, as a new attempt that runs every precondition; if it holds other values (neither the intended nor the previous ones) and the identifying fields did not change, mark `mismatch` and show the difference (for example Moodle ignored or kept a value). Nothing is sent without that decision.

**Undo** (PRD C-05). **Decided by the guide (issue #186, 25 Nov 2026, [comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 1): manual undo in Moodle.** LearnOps does not write a grade back, so there is no revert endpoint, no `grading write --revert` and no `revert` job. The README gives the mentor Moodle's own steps to change or clear the grade while it is unreleased. On 5.3 the `readyforrelease` state makes the grade read-only, so the steps may first set the marking workflow state back. The README steps are checked on a lab site before they are written. **Lab result, 26 Nov 2026 ([#112 comment 7189253209](https://github.com/narenccode/learnops/issues/112#issuecomment-7189253209)):** before release, set the marking workflow state to In marking and save, then change or clear the grade (two saves), and clear the feedback comment separately; after release, setting the state back to In marking removes the grade from the gradebook (the grade stays stored in the assignment). **The README says, as the guide accepted ([comment 7196769553](https://github.com/narenccode/learnops/issues/112#issuecomment-7196769553), item 3):** "LearnOps cannot undo a release. A mentor can set the marking workflow state back to In marking in Moodle, which removes the grade from the gradebook. A learner may already have seen it." LearnOps never sets a workflow state back; only a mentor does, in Moodle. Contract B4 does not change: R3 still refuses any write while the state is locked.

**Locked and released grades in the lab** (Moodle 5.3, 25 Nov 2026; decision 0019, PR #234). A write over a grade in `readyforrelease` returns a success and keeps the old value (B4 check 16). A write over a grade that a person released also keeps the old value, but moves the state back to `readyforrelease` and removes the grade from the gradebook, with no error (check 5). An out-of-range grade is ignored, but still sets the state (check 15). The read-back is the only proof. The gap between the state check and the write is accepted by the guide as a known risk on 5.3, with the safeguard in precondition 13 (issue #112, [comment 7176860581](https://github.com/narenccode/learnops/issues/112#issuecomment-7176860581), 26 Nov). A `NOT_VERIFIED` write tells the mentor to check that learner in Moodle.

(lab) Every behaviour above must be exercised on Moodle 5.3 before B4 is frozen (decision 0018; Moodle 5.3 only, decision 0017). The 5.3 results of the B4 lab run are in decision 0019.

### 10.2 Failure handling

All strings live in one module file (PRD UI-07). Messages say what happened and what to do next (PRD UI-05). Message wording below is draft.

**Outcome names.** The outcomes `REFUSED_ALREADY_GRADED`, `REFUSED_COMMENTS_OFF` and `REFUSED_GROUP_MODE`, and the rules R16, R17 and R18 behind them, are in the contract since PR #251; enforced in `libs/moodle_ws` (`grade_write.py`), run on fakes only. The other outcome names below are the library's.

| Code | Situation | State and recovery | Message |
|---|---|---|---|
| `moodle_unreachable` | Moodle not responding (fetch, launch lookup) | Job retried with backoff to `max_attempts`, then `failed`; launch shows an error page and no half-created session. **A write is never retried automatically** (B4 R8, R11): see `write_unknown` | "Moodle is not responding. The job will retry; check again in a few minutes." |
| `token_invalid`, `permission_denied`, `unexpected_response` | Token rejected; missing capability or enrolment; B4 response does not parse | Jobs stop with no retry storm; shown on the status page; response shape logged without content | "Moodle rejected the service token or the account cannot do this here. Ask your administrator." |
| `field_missing` | Repository, demo or report label absent | That check `error`; judgement criteria still drafted | "Check could not run: the submission has no (field name)." |
| `host_not_allowed`, `url_not_allowed`, `clone_failed`, `clone_timeout`, `repo_too_large` | Clone failures (`url_not_allowed`: not `https://`, or the URL carries a user name or password) | `repo_clone` `fail` or `error` with the reason; other criteria drafted (PRD §C3.2, §C3.8) | "Check failed: repository not reachable." |
| `dependency_missing` | A `command:` check lists a `requires` package that is not in the course's pre-baked image (§9.2.12; an exit code alone cannot tell this from a failing check) | That check `error`; others continue | "A check could not run because a needed package is not in the check image. Grade it manually." |
| `check_timeout`, `command_not_configured` | A check exceeded its budget; marking table names a command missing from the check config | That check `error`; others continue | "A check could not run (out of time or not configured). See the detail page." |
| `sandbox_unavailable` | Sandbox host or worker down | Check jobs wait up to `GRADING_SANDBOX_WAIT_S`, then end with their checks as `error` and the draft is queued (§5.3); nothing runs elsewhere (module rule 2) | "Checks are paused: the sandbox is not available." |
| `sandbox_isolation_failed` | The host could not confirm that the network was removed, or the probe connected (§9.2.2 step 4) | Run stopped before any learner code, container destroyed, check `error`, audit entry | "A check was stopped for safety. Ask your administrator." |
| `sandbox_timeout` | The 10-minute total ran out (§9.2.5) | Container killed; finished checks kept; remaining checks `error`; never a pass | "Checks ran out of time. Finished checks are shown; the others need manual grading." |
| `memory_limit`, `pids_limit`, `disk_limit` | The submission hit the memory, process or work-volume limit | That check `error` with the reason as evidence; container destroyed at the end; other criteria drafted | "A check stopped because the submission used too much memory, too many processes or too much disk." |
| `output_truncated` | Check output exceeded `GRADING_SANDBOX_OUTPUT_KB` | Check result unchanged; evidence kept up to the cap and marked truncated | (flag on the evidence) "Output was cut; only the first part is shown." |
| `container_orphaned` | Worker died mid-run | Reaper removes the container; lease expiry re-queues the job | internal; status page shows "retrying" |
| `draft_invalid` | Structurally invalid model output after the retry | Draft set `unavailable` (PRD §B5.2, §C3.8) | "Draft unavailable, grade manually." |
| `criterion_unavailable` | Code-side validation failed for one criterion | That criterion `unavailable`; others kept and visibly marked | "Draft unavailable for this criterion, grade it manually." |
| `model_transport` | Provider timeout, unavailable, rate limit | Library retries, then job backoff, then `failed` | "The AI service is not available. Try again later or grade manually." |
| `budget_exceeded`, `input_too_large` | Spend cap or context limit | Job `failed` with the reason; never silent truncation | "The AI budget is used up." / "This submission is too large for the AI step; grade manually." |
| `spend_unreconciled` | Hosted attempts of unknown cost are not yet compared with the provider's bill (the spend guard refuses, nothing is sent) | Job retried while attempts remain; it ends `failed` with the reason if they run out. Recording the reconciliation does not requeue a failed job: the owner puts it back by hand (README, "Putting a failed draft job back") | "An earlier AI call has an unknown cost that is not checked yet. Ask your administrator to check it, then try again." |
| `cost_ceiling_unknown` | The hosted model has no prices set, so its worst-case cost is unknown (the spend guard refuses, nothing is sent) | Job `failed` with the reason; a settings problem, not retried | "The AI prices are not set, so nothing was sent. Ask your administrator." |
| `stale_version`, `conflict`, `workflow_off`, `already_released`, `grade_scale_mismatch` | Moodle changed since fetch; grade changed by someone else; marking workflow off; grade released; points differ from assignment maximum | Write refused, nothing changed in Moodle (library outcomes `REFUSED_WORKFLOW_OFF`, B4 R13, and `REFUSED_LOCKED`, B4 R3); a stale version keeps its approvals | "This submission or grade changed in Moodle, or marking workflow is off, or the grade is released or its scale differs. Review in Moodle and fetch again." |
| `refused_state_unknown` | The learner's state cannot be read (for example `lastattempt` is missing, B4 R6) or is not a known marking-workflow value (B4 R12) | Write refused before anything is sent; outcome `REFUSED_STATE_UNKNOWN` | "LearnOps cannot tell the state of this grade in Moodle, so nothing was sent. Check it in Moodle." |
| `refused_out_of_range` | The grade is not a number from 0 to the assignment's maximum (B4 R9); Moodle would ignore it silently (lab check 15) | Refused before anything is sent; outcome `REFUSED_OUT_OF_RANGE` | "The grade is outside the allowed range, so nothing was sent." |
| `invalid_parameters` | `applytoall` or `addattempt` is not `0`, a value is missing, or `attemptnumber` is `-1` (B4 R2, R15) | The client refuses before sending (`InvalidParameters`); a programming error, never offered to the mentor as a choice | internal; the attempt is `refused` |
| `no_submission`, `no_grade` | The learner has no submission to grade, or the approved draft has no grade to write (B4 R10; the grading module decides) | Nothing sent; outcome `NO_SUBMISSION` or `NO_GRADE` | "There is nothing to write for this learner." |
| `access_denied` | Moodle denies the write or the read-back (B4 R10) | Outcome `ACCESS_DENIED`; never counted as written; the mentor sees it | "Moodle did not allow this. Ask your administrator." |
| `skipped_suspended` | The learner is suspended, or one the account cannot view (the 5.3 source): the status call is refused (`nopermission`) and the submissions answer leaves the learner out (B4 check 11, R5) | Skipped and reported, never graded; outcome `SKIPPED_SUSPENDED` | "This learner is suspended in Moodle, so the submission was skipped." |
| `refused_already_graded` | The learner already has a grade of 0 or more at the pre-write read (B4 R16; no row, an empty or null value, or a negative value means no grade) | Nothing is sent; outcome `REFUSED_ALREADY_GRADED` | "This learner already has a grade in Moodle, so LearnOps did not write. Check it in Moodle." |
| `refused_comments_off` | A comment is to be sent and the assignment's feedback-comments plugin is off (B4 R17) | Nothing is sent; outcome `REFUSED_COMMENTS_OFF` | "This assignment does not accept feedback comments. Turn them on in Moodle, or grade it there." |
| `refused_group_mode` | The course or assignment is in separate-groups mode, and the account is in no group, so Moodle would return an empty list with no error (guide, #112, 26 Nov) | The course is refused before any fetch or write; outcome `REFUSED_GROUP_MODE` (B4 R18, name accepted by the guide) | "This course uses separate groups, which LearnOps cannot read yet. Grade it in Moodle." |
| `needs_mentor_confirmation` | After an uncertain write the read-back matches exactly (B4 R14) | Outcome `NEEDS_MENTOR_CONFIRMATION`; `written` only after the mentor confirms | "Moodle already shows these values. Confirm that they are right." |
| `write_unknown` | Outcome of a write not known | Attempt `unknown`; one read-back, never an automatic second write; the mentor confirms or decides (B4 R11, R14) | "The write may or may not have gone through. Check what Moodle shows, then confirm it or decide what to do." |
| `read_back_mismatch` | Moodle values differ after the write | Attempt `mismatch`; mentor sees the difference | "Moodle shows different values than the ones sent. Review in Moodle." |
| `edit_conflict` | Stale `based_on_event_id` (409) | Request rejected, view reloads | "Someone else changed this. Reload and review." |
| `session_expired` | LTI session over (2 h idle, PRD B3) | Typed text kept in the form | "Your session ended. Launch again from Moodle; your text is kept." |
| `db_unavailable`, `lease_expired`, `not_checked` | Database down; worker died holding a job; similarity input missing | `/health` reports; workers stop claiming; web returns 503; job returns to the pool (never a `write` job, see §5.3), `failed` after `max_attempts`; shown as "not checked" | "The service is temporarily unavailable." |

Marking table missing or invalid: the assignment is skipped; CK-09 in the checker reports this upstream (PRD §C2.3); message "Fix the marking table in Course Studio or Moodle, then fetch again." (proposed). BigBlueButton and the media store are not used by this module.

## 11. Test plan

The T-numbered tests below are planned and none has been run against a Moodle site; some tests now exist on `main` under other names, such as the `libs/moodle_ws` tests. Other tests do exist: B1 contract tests are on `main`, and B4, B5 and FR-M-01 tests are on `main` (#27, #25, and #170 to #176, which replace #35). The `libs/moodle_ws` tests are on `main` too. "Fake Moodle" is a test double that replays responses recorded in the lab, with fault injection; it is built only after the recordings exist, so it never encodes guesses (Q53).

| Level | What is tested | Test data | Requirement IDs |
|---|---|---|---|
| Unit | Marking-table parser; submission-content parser; check-name validation (six names, unknown rejected); draft validation rules; total = sum; task registry; retry rules; B4 allow-list; http_ok address guard; path guard for file checks | Fixtures in the module and library tests; fake providers | FR-M-01, FR-M-02, FR-G-01 to FR-G-03, FR-G-06 |
| Contract | B4 and B5 schemas and examples validate; B1.3 sample tables parse; contract documents read and written are validated (PRD §B.0 rule 4) | `contracts/examples/` | FR-M-01, FR-M-02, FR-G-01 |
| Integration (harness) | Fetch, checks, draft, approve, write on a fresh Moodle 5.3 site; grading smoke test in the harness (PRD FR-C-08); fake-Moodle fault tests | B8.2 course, B8.4 | FR-G-01 to FR-G-08 |
| End-to-end | Mentor review flow in Playwright on three screen profiles; role test: no grade visible to a test learner before release | B8.4 subset | FR-G-05, FR-G-06 |
| Security | Malicious repository set and tampering set in the sandbox; clone egress tests | Malicious test repos (below) | FR-G-02 |
| Measurement | G-4, G-5, G-10 | B8.4 test split, B8.6 | FR-G-03, FR-M-03 |

### 11.1 Acceptance criteria (PRD §C3.7, extended)

Pass rules are stated; none has been met. Each runs on Moodle 5.3 where it touches Moodle (PRD C-03 as changed by decision 0017, and E2). Results are recorded on 5.3 only: the guide decided on 25 Nov 2026 that Moodle 4.5 is not built for, tested or required in any release, including Release 4 ([comment 7157429478](https://github.com/narenccode/learnops/issues/186#issuecomment-7157429478)). B4 rule R3 (locked states) holds on 5.3.

| # | Criterion | Dataset and method | Pass rule |
|---|---|---|---|
| A1 | Draft agreement (G-5) | B8.4 test split; band definition in §11.2 | Within-one-band rate at least 80 %; interval and extra figures published |
| A2 | Grading time (G-4) | B8.4 subset; timed protocol in §11.2 | Median reduction at least 50 % |
| A3 | No early visibility | Role test in the Module 2 harness: after a write the test learner sees no grade; after release in Moodle the learner sees it; with workflow off the write is refused | As stated |
| A4 | Malicious repositories contained | One test repo per attack in the PRD (network attempt, fork bomb, write outside the work dir) plus (proposed) memory exhaustion, infinite loop, very large output, symlink escape, git-hook payload, internal-URL clone, check tampering, and the cases in T43 to T55 and T57; run only on the reviewed sandbox host, never in CI or on a developer machine (CI uses fakes) | Each attack blocked, the container and the work volume gone, the host unchanged (no new files, processes, containers or log entries holding learner output), a check result that reports it ("reported" as defined provisionally in §12.3 Q65), no internal request reached any target |
| A5 | Write safety | Fake-Moodle and lab tests | Stale, conflict, workflow-off, released, scale-mismatch and lost-response cases behave as §10.1, with every outcome of the §10.2 table (state unknown, out of range, parameters refused, no submission, no grade, access denied, suspended, needs mentor confirmation), and the four read-back cases: intended values, other values with changed identifying fields (`conflict`), the previous values, and other values with unchanged identifying fields (`mismatch`) |
| A6 | Data integrity | Concurrency and kill-and-retry tests | No duplicate drafts, writes or approvals; approvals append-only |
| A7 | Comparison report (G-10) | B8.6, both providers | All three measures for both providers, with the fairness notes in §11.2 |
| A8 | Contracts | CI | B1, B4, B5 examples and fixtures validate; allow-list equals the B4 allow-list example |
| A9 | Privacy | grep and data-map checks | No token, prompt text, model output or excerpt text in logs, errors or stored `error_code`; the data map lists every stored and sent item |

These also make up the grading part of the final demonstration (PRD §E5 step 4).

### 11.2 Metrics (PRD §C3.9, measured per PRD §E3)

Every measurement records the data set, method, date and who measured. Numbers come from logs or recorded sessions, never estimates. Definitions below are (proposed, guide, Q44 to Q48). **The guide (issue #186, 23 Nov 2026) said to use them for the pilot and mark them provisional; they are settled when this design is approved.**

- **Band (Q44).** A band is 10 % of the assignment's total points. "Within one band" means the draft total's band index differs from the reference total's by at most 1. Because that is lenient (up to about 19 percentage points), the report also shows exact-band agreement, mean absolute error in points, per-criterion agreement, and the share of drafts more than two bands above the reference (leniency risk, R2). G-5 passes only if the within-one-band rate on the test split is at least 80 %, as the PRD says; the extra figures are reported, not part of the pass rule, unless the guide decides otherwise.
- **No rubric weights.** Each assignment's marking table sets its criteria and points (PRD B1.3), and the overall draft grade is the sum of the criterion scores (FR-G-03), so no weighting is applied. B8.4 marking tables are written against the B8.2 tasks.
- **Sample size (Q45).** At an observed 80 % the 95 % interval (Wilson) is roughly 63 to 90 % for n = 30, 68 to 88 % for n = 60 and 71 to 87 % for n = 100. The PRD minimum is 30. Proposal: a test split of at least 60 if authoring effort allows, always printing the interval next to the rate.
- **Wrong-answer rate (Q48).** A criterion draft is wrong if a code-side rule it should have failed was missed (counted as a test failure), or its score differs from the mentor reference score by more than 1 point (criteria worth up to 4 points) or 25 % of `points_max` (larger criteria), or a blinded mentor judges its evidence or feedback unsupported or false. Criteria stored as `unavailable` are reported separately as an availability rate. For chapters, summaries and practice drafts (B8.6) a blinded mentor scores each output as acceptable, acceptable with edits, or unusable or factually wrong; "wrong" is the third level; the rubric lives with the test data and is fixed before any comparison run.
- **Grading time (Q46).** Manual baseline: from opening a submission in Moodle to saving the grade and feedback, timed by recorded session or stopwatch log. Assisted: from opening the submission in the review view to the last approve or edit event, from tool logs; machine job time is not counted but reported separately. Idle gaps over 3 minutes between UI events are excluded and the number excluded is reported. Counterbalanced: half the set manual first, half assisted first, then swapped for a second session or mentor; mentor and order are recorded. Pass: the median assisted time is at least 50 % below the median manual time on the same submissions.
- **Other metrics (PRD §C3.9):** edits per draft (edit events per approved submission, from `grading.approval`); check failure rate (`fail` and `error` reported separately; a high `error` share signals infrastructure problems); cost per submission (sum of `cost_estimate` in `shared.model_calls`, calls with a null `cost_estimate` reported separately).
- **Comparison study fairness (FR-M-03, Q48).** Prompts and thresholds are frozen before the comparison and the provider they were developed on is recorded; the report states that same-prompt comparison can favour that provider and may add each provider with its own tuned prompt as a separate column. That column is outside module rule 7, so it is optional and needs the guide's agreement (Q48); the same-prompt results stay the required comparison. Transport failures count as reliability, not wrong answers, and retried calls are not double counted in cost. Reviewing mentors are blind to the provider. A run cut off by the spend cap (PRD A15.5) is reported as incomplete.

| Metric | Data set | Who measures |
|---|---|---|
| Agreement rate | B8.4 test split | Owner; checked by the guide |
| Minutes per submission | B8.4 subset | Mentor, logged by the tool |
| Edits per draft | B8.4 | Owner, from data |
| Check failure rate | B8.4 | Owner, from data |
| Cost per submission | B8.4 | Owner, from data |
| Comparison study (wrong-answer rate, agreement, review time, cost per task) | B8.6 | Owner; review time by a mentor |

### 11.3 Test set B8.4: synthetic submissions and reference grades

(PRD §B8) At least 30 submissions (repo + demo link + short report) across quality levels, with reference grades from at least one mentor. No real learner data. Plan (proposed):
- **Mix:** about one third each good, average and poor, written against the marking tables of the 4-week sample course (B8.2), so each exercises real criteria and checks. Good: every check passes, the README has the required sections, the report meets the word count and is specific. Average: some checks fail, the report is thin. Poor: several checks fail, the demo link is dead, the report is under the word count or off topic.
- **Edge cases** (in both splits): a repository that does not clone; a missing README; a demo link that times out; a report just under the word count; one pair of near-duplicate submissions; one resubmission. A separate similarity calibration set (§3.1) and a separate malicious set (§11.1) are not part of the 30.
- **Split (Q47):** a development split used to write and tune prompts and a sealed test split used once after prompts and thresholds are frozen, fixed by a seeded list in `testdata/`. Test-split submissions are written by someone other than the person tuning prompts where possible (Student 1 or the guide); authorship is recorded. **Decided by the guide:** for Release 0 the author's own 33 submissions are all in the development split, and who wrote each submission is recorded ([comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), item 2). The sealed test split is for the Release 4 measurement, and the guide decides it then ([comment 7097143671](https://github.com/narenccode/learnops/issues/186#issuecomment-7097143671)); his earlier wish that Akshita or he writes it where possible is not a Release 0 task.
- **Format:** each submission follows the submission-content rule (§4.3a) and is placed through Moodle.
- **Hosting:** all repositories, reports and names are fictional, written for this project, on an approved git host (Q69) with demo links to lab stub pages. Sources and licences are recorded in `testdata/README.md`. The licence is Apache-2.0 (decided by the guide, issue #186; PRD C-11).
- **Reference grades:** at least one mentor grades every submission on the same marking table before seeing any draft; a second mentor grades at least 10 test submissions to measure mentor-to-mentor agreement (proposed). Reference grades are stored as the set's answer file. **Decided by the guide (issue #186, 23 Nov 2026, [comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7097143671)):** any one student may act as the mentor for the Release 0 reference grades, and the guide chose the owner of B8.2, who did not write the 33 submissions; she accepted on 24 Nov ([comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7128769282)). She grades all 33 on the B8.2 marking table before seeing any draft, and B8.4 counts as complete only after that. The grades go in `reference-grades/mentor-01/` and are labelled "student acting as mentor". This is a recorded deviation from PRD B8.4 and G-5, which say "mentor"; the PRD text does not change, and any report that uses these grades says where they came from. The author's own grades may stay in the set only when labelled "author-graded, not reference grades" (25 are in `testdata/b8-4-synthetic-submissions/author-grades/`). A second grader on at least 10 submissions and the sealed test split are for the Release 4 measurement, not for Release 0; the guide decides those then.
- **Reference practice** (proposed for the guide; Q13 stays open): human-reviewed reference submissions, borderline examples near each band edge, and a record of each disagreement between reviewers and how it was settled.
- **Status on 23 Nov 2026:** the set has 33 submissions on all four B8.2 tasks (strong 8, partial 9, weak 8, incorrect 8), in the PRD B1.5 form, all in the development split (#31, #189, #190). It is not complete: there are no mentor reference grades. The author's grades are labelled as not reference grades, and six of them were removed after a review found they contradicted the current submissions (s002, s009, s012, s021, s027, s031). One submission written as editor HTML (s028) was left out because B1.5 rule 5 is unverified. **Update, 25 Nov 2026:** the 33 reference grades are in (`reference-grades/mentor-01/`, #221), written by a student acting as mentor; B8.4 stays provisional (format acceptance O7, bands, split), and the guide decides whether it counts as complete.

### 11.4 Test set B8.6: model comparison set

(PRD §B8) Fixed inputs and expected outputs for practice drafts, grading drafts, chapters and summaries. Grading inputs come from B8.4. Practice, chapter and summary inputs must be agreed with Students 1 and 4 (Q12). The set and its rubric are fixed before any comparison run.

**Proposal for the guide (Q44, Q45, Q48).** The guide said on issue #186 ([comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), item 4) that I propose the set size, the agreement rule and the rubric here, and that he settles them when he approves this design. On 25 Nov he accepted them as proposals for the pilot ([comment 7157135474](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 6); they stay proposals that the pilot can change. Nothing below is final.
- **Set size (proposed).** One chapters item and one summary item for one or two of the five B8.5 lectures (one or two each; Student 4 confirms the number once the timings exist), five practice items, and the grading items from the B8.4 test split. For the grading items the size follows Q45: at least 60 if the authoring effort allows, with the interval always printed next to the rate. The set is fixed before any comparison run. The B8.5 transcripts have no timestamps (Student 4), so each chapters or summary input first needs a timed transcript in the B5.4 shape and, for chapters, expected chapters with start and end times from the recording; Student 4 supplies both. Chapter and summary inputs come from Student 4, practice inputs from Student 1, grading inputs from Student 3, and Student 2 coordinates (Q12); the module owner who supplied an input reviews its expected output, and the guide decides any disagreement.
- **Rubric (proposed).** A blinded mentor, who does not know the provider, rates each chapters, summary or practice output at one of three levels: acceptable (usable as it is), acceptable with edits (usable after the mentor edits it), or unusable or wrong. Grading drafts use the wrong-answer rule of §11.2 (Q48).
- **Agreement (proposed).** For grading drafts it stays "within one band" (§11.2, Q44). For chapters, summaries and practice drafts, two rates are reported: the usable share (rated acceptable or acceptable with edits) and the strict share (rated acceptable with no edits). The wrong-answer rate stays the share rated unusable or wrong, so the usable share is one minus the wrong-answer rate for these tasks, and the strict share is the extra information. Transport failures count as reliability, not as wrong answers (§11.2).
- **Review time (proposed).** The grading protocol of §11.2 (Q46) is reused for every task: gaps over three minutes between interface events are excluded and the number excluded is reported, and the order of manual and assisted work is counterbalanced, so that times are comparable across tasks.

### 11.5 Proposed test inventory

Planned tests, not yet written. Groups name the test ids; each id maps to one test.

- **Unit and contract:** T01 marking-table parser (samples, unknown check, duplicates, bad sums, Studio round trip); T02 submission-content parser (five fixtures, raw and after a Moodle round trip); T03 check-config schema; T04 B4 allow-list example equals client allow-list; T05 token redaction; T06 to T09 B5 registry, errors, retries, budget and size guards, fake providers; T10 draft validation (out-of-range, extra, missing, renamed, bad evidence, full marks despite a failed check; total is the sum); T33 http_ok address guard; T34 similarity calibration, including fictional synthetic reference solutions (Q68); T35 contract examples validate.
- **Integration:** T11 migration up/down/up; T12 append-only approvals; T13 queue behaviour; T14 kill and retry at each step; T15 route authorization walk; T16 cross-course access (404); T20 fetch with faults; T21 write refusals; T22 lost write response; T23 double write click; T36 logging privacy; T37 audit coverage; T58 draft discard: a draft set with no approval is marked `discarded`, keeps its content, leaves the review view, and an audit entry is written; a draft set with an approval or write attempt, or a running `draft` job, is refused and nothing changes; `--dry-run` and `--check` change nothing and write no audit entry.
- **End-to-end and lab (Moodle 5.3):** T17 learner refusal; T18 CSRF and cookies; T19 XSS and CSP; T24 write and the manual undo steps on a lab site; T25 no early visibility; T26 resubmission during a job; T38 review flow on three profiles; T42 smoke tests (`python -m grading.smoke`, the one command the harness calls, guide 20 Dec 2026; module README).
- **Security (sandbox host, after independent review):** T27 clone egress, and a container on the default `docker0` bridge reaches nothing; T28 the execution container is created with no network (§9.2.2 step 4); T29 resource attacks; T30 check tampering; T31 reaper and concurrency; T32 sandbox database role.
- **Security additions (proposed; sandbox host, after independent review; none written or run):** T43 IPv6 egress blocked during and after the clone step; T44 private, loopback, link-local and metadata addresses unreachable during the clone step, including through redirects and DNS answers; T45 image scan: no setuid or setgid binaries, no Docker socket, no devices, digest matches the list; T46 privileged actions refused in the container (mount, write to `/proc/sys`, raw socket, ptrace of another user, `setuid`), and escapes from the work folder contained: a write outside `/work` is refused, a symlink out of the work folder is not followed, and a git-hook payload in the repository is not run by the clone or the fixed helpers; T47 disk and inode exhaustion gives `disk_limit` and leaves the host unaffected; T48 clone attacks: very large or compressed-object bomb, submodules, LFS pointers, `.gitattributes` filters, ssh, `git://` and `file://` URLs, a URL with a user name or password, a redirect to an internal host; T49 a background process started by one command check does not survive into the next; T50 output flood gives `output_truncated` with bounded worker memory; T51 after a run no learner output exists on the host disk (Docker logs, volumes, core files); T52 worker killed and daemon restarted mid-run: reaper and reconciliation clean up, the job is retried, no orphan volume; T53 per-check and total timeouts: SIGKILL, finished results kept, `sandbox_timeout` on the rest; T54 sandbox database functions: wrong or expired lease token refused, check keys outside the job refused, no direct table access, a claim beyond `GRADING_SANDBOX_MAX_CONCURRENT` held jobs refused, and the cap cannot be changed by the sandbox-host role; T55 the execution container has network mode `none` and no network, confirmed from the host, the probe fails, and a container created with a network attached stops the run before learner code; T57 a process or connection started in the preparation container does not reach the execution container, and a preparation container that is not removed stops the run; T56 (only if Q61 approves the evaluation) T27 to T55 and T57 repeated under `runsc`.
- **Measurement:** T39 agreement (A1); T40 timing study (A2); T41 model comparison (A7).

Test data to produce: fake-Moodle recordings, malicious and tampering repositories, the similarity set, B8.4 splits with reference grades, the B8.6 rubric.

## 12. Risks and open questions

| # | Risk or question | Needs the lab? | Plan or owner |
|---|---|---|---|
| R1 | Sandbox escape (PRD App-D) | yes | SEC-04 controls (§9.2); a dedicated VM as the proposed main boundary (Q23); malicious repository tests; independent review before any learner code runs (Q30, Q64); residual risks listed in §9.2.9; stronger runtime evaluated only with approval (Q61) |
| R2 | AI drafts wrong, e.g. too lenient (PRD App-D) | no | Draft-only (C-09); code-side validation (§4.3d); agreement, leniency share and wrong-answer rate measured (§11.2) |
| R3 | Prompt injection in learner READMEs or reports | no | §9.5 |
| R4 | Moodle web-services behaviour differs between 4.5 and 5.3 | yes | Lab verification list (§4.1); normalized models; harness runs on both sites |
| R5 | Hosted API cost overrun | no | Spending cap from the guide (PRD A15.5); budget guard in the library; cost logged per call |
| R6 | Lab or AI services not ready (PRD A15.1) | yes | Release 0 work uses fake providers and fixtures |
| R7 | The PRD itself is marked "Draft. Becomes binding when the guide approves it." | no | Guide; this document follows the current text |
| R8 | A grade becomes visible early or overwrites a teacher's grade | yes | §10.1 preconditions, read-back and compare-and-set; lab verification |
| R9 | Contracts freeze before B1, B4 and B5 gaps are closed | no | Settle §4.3 items before the Release 0 freeze (Q38 is closed, see its row; Q39; Q32 is decided). Q41 (`GradeDraftInputV1` and `GradeDraftV1`) moves to Release 4 together with gd-001 (guide, #112, 27 Nov, item 5, [comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371)); Q39 is settled before B1 freezes through the `/contract-change` in #248 |
| Q1 | B4 is a Markdown file (`contracts/CLAUDE.md`), but PRD §B.0 rule 1 asks for a JSON Schema and an example for every contract | no | **Decided** by the guide (PR #27): Markdown rules plus a small schema and one allow-list example, no verified flags (§4.1) |
| Q2 | Where the sandbox host runs | yes | Guide; see Q22, Q23 |
| Q3 | One service account per site (B4) but one token variable in `.env.example` | yes | **Decided** with Q24 |
| Q4 | Confirm the reading of "one container per submission; no network after the clone step" (§7) | no | **Decided** with Q66 (two containers) and Q57 |
| Q5 | "One band" (G-5, §C3.7) is not defined | no | Guide; proposal in §11.2 (Q44) |
| Q6 | Where a submission carries its repository URL, demo link and report (B1.1 allows `onlinetext` and `file`; `http_ok:demo_url` has no defined source) | yes | Decided: PRD B1.5 (#87); see §4.3a |
| Q7 | B4 and `libs/moodle_ws` have no requirement ID for traceability | no | Guide; interim in §2 (Q43) |
| Q8 | The "course's check config" for `command:<name>` had no format, location or owner | no | Guide and Student 1; proposal in §4.3c (Q33) |
| Q9 | Formats of `readme_sections:<list>` and `word_count:<min>` | no | Guide and Student 1; proposal in §4.3b (Q39) |
| Q10 | Does SEC-05 apply to files downloaded from Moodle? Applied anyway (§9.1) | no | Owner |
| Q11 | Literature kept in §12.1 (here) or in `docs/literature-grading.md` | no | **Decided** by the owner: kept in `docs/literature-grading.md`, not in this document (moved from §12.1 on 2026-11-19) |
| Q12 | B8.6 needs practice, chapter and summary inputs from Modules 1 and 4. **Decided (guide, issue #186, [comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), item 4):** grading inputs come from B8.4 (Student 3), practice inputs from Student 1, chapter and summary inputs from Student 4, and Student 2 coordinates; expected outputs are reviewed by the module owner who supplied the input, and the guide decides any disagreement | no | Integration lead and guide |
| Q13 | Which mentor or mentors write the B8.4 reference grades, and when. Proposed practice: §11.3. **Decided (guide, issue #186, [comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7097143671)):** a student acting as mentor writes the Release 0 reference grades (the guide chose the owner of B8.2; she accepted on 24 Nov), labelled "student acting as mentor"; this is a recorded deviation from PRD B8.4 and G-5. A second grader on at least 10 submissions and the sealed test split are for Release 4 | no | Decided; the guide's decision record follows as a pull request |
| Q14 | (PRD App-C 1) Every B4 function exists on 4.5 and 5.3 with the parameters used, including `workflowstate`; minimum capabilities | yes | Owner, Release 0; list in §4.1 |
| Q15 | (PRD App-C 9) Which AI features Moodle 5.3 itself provides, so LearnOps does not duplicate them | yes | Owner, Release 0 |
| Q16 | Is a stronger sandbox runtime (e.g. gVisor) acceptable? It is a new tool | no | Guide; evaluation proposal in Q61 |
| Q17 | How to undo a grade already written to Moodle (OPS-05). **Decided (guide, issue #186, 25 Nov 2026, [comment](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 1):** manual undo in Moodle; no revert endpoint and no `grading write --revert`; the README steps are checked on a lab site before they are written (§10.1) | no | Decided |
| Q18 | Storing similarity flags and the other additional tables not in the PRD's list | no | Owner; noted in the PR; §12.2 |
| Q19 | Which hosted model provider and SDK (licence check), and the lab LLM endpoint's protocol. Proposed rules: §4.2. **Decided 21 Dec 2026** (hosted part): decision 0033; the lab endpoint is decision 0032 | yes | Guide |
| Q20 | (PRD App-C 6) The LTI 1.3 library choice and licence; used through `libs/lti` | yes | Student 2 |
| Q21 | (PRD A15.2) Assumption that the B4 functions exist on both versions; replacements recorded in B4 | yes | Owner |

**Decisions proposed by this revision** (all OPEN; each is (guide); the bracket names the review item it came from):

| # | Decision | Needs the lab? | Plan or owner |
|---|---|---|---|
| Q22 | [D1] Sandbox worker on the sandbox host with the local Docker socket and no remote Docker API (alternative: remote API with mutual TLS) | no | Guide; recommended: local socket |
| Q23 | [D2] Dedicated sandbox VM (proposed; not a PRD requirement); amend A11, OPS-01, SEC-04 (§12.2) | yes | Guide |
| Q24 | [D7] One Moodle token per site (`MOODLE45_WS_TOKEN`, `MOODLE53_WS_TOKEN`); change `.env.example` | no | **Decided** by the guide (PR #27); `.env.example` changed in the B4 pull request |
| Q25 | [D4] Whole-number scores; cap fraction when a required check fails, taken from the B8.4 pilot | no | Guide |
| Q26 | [D3] If no B4 function exposes the marking-workflow setting: block all writes, or add a function to B4 | yes | Guide; lab result decides |
| Q27 | [D6] Dependency policy for `command:`: pre-baked images, no package mirror in v1 | no | **Decided** as proposed (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)) |
| Q28, Q29 | [D5, D8] Q28: which git hosts are approved destinations: the lab Gitea, following Q69. Q29 (revert before release) is closed by the decision on Q17: no revert, a manual undo in Moodle | no | Guide (Q28) |
| Q30, Q31 | [D9, D10] Independent review of the sandbox before any learner code runs, and who reviews; is the service account recorded as grader acceptable to the adopting site | yes | Guide |
| Q32 | [E1] Submission content rule (§4.3a). **Decided:** PRD B1.5 (#87) | yes | Closed |
| Q33 | [E2] Check config as a YAML file on the tools host (§4.3c); Studio generation later | no | **Decided** as proposed (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)) |
| Q34 | [E3] Store capped excerpts (amends "no full report text"); retention days. **Decided by the guide** (#112, 17 Dec 2026, [comment 7805723843](https://github.com/narenccode/learnops/issues/112#issuecomment-7805723843)): excerpts yes (report 8,000, README 4,000 characters, scrubbed); `GRADING_RETENTION_DAYS` 30 by default; drafts and approvals keep the project retention; PRD C3.5 "What is kept" | no | Guide |
| Q35 | [E4, E4b] Tool opens in a new window; Administrator means any course through its own launch | yes | Guide and Student 2 |
| Q36 | [E5, E9] One migration tool chosen by Student 2; per-schema ownership; the `shared.course_link` columns are recorded by the B4 owner (guide, issue #146, [comment](https://github.com/narenccode/learnops/issues/146#issuecomment-7053266049)); identity scheme in §5.1 | no | Student 2 and guide |
| Q38 | [E7] B5 additions in §4.2 | no | **Closed** (guide, [#112, 30 Nov 2026, item 3](https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125)): B5 freezes as it is; a later addition is an optional field (EXT-02). Reviewers were Students 1 and 4. (Q37, B4 models as contract text, was decided by the guide in PR #27: not contract text; see §4.1) |
| Q39 | [E8] Parser ownership: format by Student 1, implementation in `libs/contracts`, imported by Module 3. **Guide (issue #186):** for `word_count` and `readme_sections`, Student 1 proposes one counting and matching rule, Students 2 and 3 check it against the parser in `libs/contracts`, and the guide confirms it through `/contract-change` | no | Guide, Students 1 and 2 |
| Q40 | Not used (number skipped; kept so later numbers and references stay unchanged) | — | — |
| Q41 | [E10] One model call per submission version | no | **Decided by owner and peer** ([#298](https://github.com/narenccode/learnops/pull/298), §4.3(d)) |
| Q42 | [E11] Plain-text feedback template; refuse a write on grade scale mismatch | yes | Guide |
| Q43 | [E12] Requirement IDs for B4 and `libs/moodle_ws` | no | Guide; interim in §2 |
| Q44 to Q48 | **Guide (issue #186, [comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), items 2 and 4; accepted as proposals for the pilot on 25 Nov, [comment 7157135474](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 6):** use the proposals in §11.2 for the pilot and mark them provisional; settled when this design is approved. [F1 to F5] Band definition (§11.2); test split size (keep 30 or raise to 60, always publish the interval); timing protocol (3-minute idle rule, counterbalancing); development and sealed test split, second mentor on at least 10, test split not authored by the prompt author; wrong-answer rubric and tolerance, blind mentors, transport failures counted separately | no | Guide |
| Q49 | [F6] Similarity method and thresholds (§3.1); cohort size limit (default 200) | no | Owner proposes; guide confirms when he approves the design |
| Q50 | [F7] Moodle semantics policy (§4.1): submitted only, groups unsupported, points only, suspended skipped | yes | Guide, lab |
| Q51 to Q55 | [F8 to F12] Worker health through a heartbeat table (adjusts OPS-03); best-effort excerpt scrubbing; fake Moodle built only from lab recordings; work breakdown in §13 with the review gate before PR 18; literature cited in §12.1 only, with all six sources verified by the owner | no | Guide and owner |
| Q56 | Resolved by design (proposed): clone with Dulwich under its Apache-2.0 option instead of the GPL-2.0 git executable (§8, §9.2); guide confirms the licence choice | yes (redirect and filter behaviour) | Guide |

**Decisions proposed by the sandbox revision and later** (OPEN unless the row says decided; §12.3 holds the working assumption or decision for Q57 to Q66):

| # | Decision | Needs the lab? | Plan or owner |
|---|---|---|---|
| Q57 | SEC-04 says "no network", §C3.5 says "no network after the clone step". **Decided** (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)): the clone step reaches only the approved git source, and learner code always runs after, in a container with no network (§9.2) | no | Decided |
| Q58 | What the 10-minute limit covers (§C3.5 gives no scope). **Decided** (guide, 20 Dec 2026): the whole submission, clone included (§9.2.5). The value and the stage budgets are still validated in the lab | yes (value) | Decided; lab validates |
| Q59 | Work volume: per-job volume with fixed size and inode cap (proposed), tmpfs (counts against memory), or a container storage quota (needs a specific filesystem) | yes | Owner, lab; guide confirms |
| Q60 | User-namespace remapping in the Docker daemon, or rootless Docker, on the sandbox host | yes | Owner, lab; independent reviewer |
| Q61 | Approve an evaluation of gVisor (`runsc`) for the container behind `GRADING_SANDBOX_RUNTIME`, and optionally a tighter seccomp profile (extends Q16; new tool) | yes | Guide |
| Q62 | Sandbox database access only through `SECURITY DEFINER` functions with a lease token (amends §5.3 roles). **Decided** (guide, 20 Dec 2026): the route is accepted with the claim cap (§9.2.6), after T54 and the independent review verify its controls | no | Decided; T54 and Q64 verify |
| Q63 | Who provisions, patches and monitors the sandbox host; patch schedule; where check images are built and how digests are listed | yes | Guide, lab administrator |
| Q64 | Independent review: Akshita (Student 1, outside Module 3), named by the guide. Two sign-offs: (1) design and configuration review, including every §9.2 subsection, firewall rules and daemon settings on the dedicated sandbox VM; this authorizes T27–T32, T43–T55 and T57 with malicious test repositories on that VM only; (2) review of those results, including proof on the pinned Docker version that a container cannot rejoin the network. Any change to §9.2 controls needs a repeat review. **Gate:** no learner code runs until sign-off 2 | no | Reviewer and stages named; evidence/sign-offs pending |
| Q65 | Does "contained and reported" (§C3.7) accept a check failure with evidence when the attempt cannot be seen from the host (a network attempt in a container with no network)? **Decided** (guide, 20 Dec 2026): yes, with the definition in §12.3 | no | Decided |
| Q66 | Container isolation. **Decided** (guide, #112, 20 Dec 2026, [comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)): two containers per submission, one after the other; the execution container never has a network (§9.2.2). PRD §C3.5 amended to match. Residual risks in §9.2.9 | no | Decided; the independent review (Q64) covers it |
| Q67 | Task schemas are Pydantic models, with the JSON Schema generated from them (root `CLAUDE.md` §6). The pin is added with the first import | no | Owner proposes; guide confirms when he approves the design |
| Q68 | Similarity scope. **OPEN.** Student 3's proposed v1 decision, not guide-approved: compare submissions with other submissions of the same cohort; fictional synthetic reference solutions for testing only; instructor-provided reference solutions outside mandatory v1 scope; results are indicators for mentor review, not automatic plagiarism decisions (§3.1) | no | Guide confirms |
| Q69 | **Release 4** (guide, #112, 26 Nov, [comment 7196771294](https://github.com/narenccode/learnops/issues/112#issuecomment-7196771294)). Infrastructure dependency: the PRD names no git source. A11 lists none, yet `repo_clone`, the clone step and B8.4 repositories depend on one. **Decided** (guide, 20 Dec 2026): the lab Gitea is the git source, and the owner may push the synthetic B8.4 repositories there. No address is written in this document | yes | Decided; reachability checked in the lab |
| Q70 | `grading purge` and the run id. **Owner's proposal:** `run_id` on `grading.job`; purge keeps rows used by approvals and write attempts, writes its own audit entry, and does not depend on audit references (§5.3, §6.2) | no | Owner proposes; guide confirms when he approves the design |
| Q71 | Assignment key: where the `cmid` to B1 `idnumber` mapping comes from and who fills it. **Owner's proposal (§4.1):** the mentor confirms each suggested match once, stored in `grading.assignment_key`; an assignment without a confirmed match is not graded. The guide decided the key itself (`cmid` with a stored mapping; issue #186, 25 Nov 2026) and **accepted this mapping as a pilot proposal on 26 Nov** ([comment 7176861189](https://github.com/narenccode/learnops/issues/186#issuecomment-7176861189), item 1), with two additions, now in §4.1: the mapping is kept per course, and where the list of the course's B1 assignments comes from. **Studio's owner confirmed it on 26 Nov** ([comment 7190706128](https://github.com/narenccode/learnops/issues/186#issuecomment-7190706128)), with four points now in §4.1: a read route, not Studio's tables; several packages per course; the current version; no personal data | no | Accepted for the pilot (guide) |
| Q72 | Retention of `grading.job` rows. A job's payload holds learner-originated data: the demo link (`http_check`) and the repository URL, which often carries the learner's user name (`check`). **Decided by the guide** (#112, 19 Dec 2026, [comment 7865715899](https://github.com/narenccode/learnops/issues/112#issuecomment-7865715899), confirmed in [comment 7865762656](https://github.com/narenccode/learnops/issues/112#issuecomment-7865762656)): `GRADING_RETENTION_DAYS` also applies to learner-identifying job payloads; only non-identifying audit information is kept; active jobs and referenced records are handled safely. Applied (§5.2 "What is stored"): the payload of an ended job is emptied after the period and its `requested_by` cleared, the row stays, queued and running jobs are not touched | no | Guide |

### 12.1 Literature survey

The literature survey is in `docs/literature-grading.md` (six sources, L1 to L6, with the owner's
verification checklist). It is not kept in this document. Where this document cites a source by
number, the number is the one in that file.

### 12.2 Proposed PRD amendments (for the guide)

The PRD is not edited by this document. These are the changes the proposals above need, to be made by the guide or through `/contract-change`.

| Section | Change | Source |
|---|---|---|
| A11 | Name the git source the sandbox host can reach: the lab Gitea (Q69, decided) | §9.2 |
| A11, OPS-01, SEC-04 | Name the host that SEC-04 requires, which runs no other LearnOps service (proposed as a dedicated VM, Q23); sandbox worker starts there; Docker control interface not network-exposed; clone egress limited to allow-listed git hosts | §3, §9.2, §6.4 |
| §C3.5 | **Made in the pull request that applied the 20 Dec 2026 decisions:** two containers per submission (Q66); the clone step reaches only the approved git source (Q57); the 10-minute limit covers the whole submission, clone included (Q58). SEC-04 already reads "no network" for learner code and is unchanged | §9.2 |
| §C3.7 | State what "reported" means for an attack the host cannot observe directly (Q65) | §9.2.9 |
| §C3.3, §C3.10 | §C3.3 (the FR-M-01 and FR-M-02 rows) and §C3.10 said Release 0; PRD §D1 says "the first release that uses them". **Decided: D1 wins** (guide, #112, 27 Nov, item 8, [comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371)); the first user is Video, so Release 3. PR #259 corrects §C3.3 and §C3.10, and the header, §2 and §13 here say the same | header, §2, §13 |
| §C3.7, FR-M-03 | Only if the guide accepts the owner's recommendation in §12.5: the comparison report covers "the tasks whose release is frozen; others are reported as not run" | §12.5 |
| SEC-03, App-C item 1 | Capability list recorded in B4 after lab work; replace item 1 with the 18 checks in B4 §5, plus check E1 of §4.1 if the guide accepts it (Q31) | §4.1 |
| C-05 | A written grade is undone by the mentor in Moodle while it is unreleased (manual undo, README steps); LearnOps does not write it back (guide, #186, 25 Nov 2026) | §10.1 |
| B1.1, B1.3, B1 | Submission-content rule, argument formats, criterion key rule, check-config schema; `command:setup` wording to match the dependency policy | §4.3, §9.2 |
| EXT-09 | The marking-table parser lives in `libs/contracts` | §4.3b |
| B4 | None needed for Q1 and Q37 (decided in PR #27). If a function name differs on a Moodle version, the PRD B4 text changes in the same pull request as the replacement (guide) | §4.1 |
| B5.1 to B5.3 | Registry rule, error types, retry rules, fake behaviour, speech file handling | §4.2 |
| §C3.5 | Additional grading tables; similarity method summary; Moodle semantics policy | §5.2, §3.1, §4.1 |
| A5, B3 | "Administrator: all courses" means any course through its own launch; record the launch container | §6.1 |
| C3.7, C3.8, C3.9 | Band definition, dataset split, A3 to A9; failure table; metric definitions and timing protocol | §10.2, §11 |
| SEC-06 | State whether data read through B4 is allowed, because SEC-06 names only what LTI provides (guide) | §9.1 |
| E6, SEC-07 | Excerpt retention, scrubbing, best-effort statement. **Decided** (Q34, [comment 7805723843](https://github.com/narenccode/learnops/issues/112#issuecomment-7805723843)); PRD C3.5 "What is kept" | §9.4, §9.5 |
| OPS-03 | Worker health through a heartbeat | §6.4 |

### 12.3 Provisional working assumptions for the sandbox (Q57 to Q66)

Rows marked **Decided** were answered by the guide on 20 Dec 2026 ([comment 7877257782](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)). The others are (provisional): the
design proceeds on them until the guide answers, and the question stays OPEN in §12. Where options exist,
the more conservative one is taken: less network, less privilege, shorter time, stronger cleanup. "If the guide decides otherwise" shows how much of the
design would change. None of these assumptions permits any learner code, including the malicious test
repositories, to run before the gate in the last row of this table is met.

| Q | Working assumption | Basis | If the guide decides otherwise |
|---|---|---|---|
| Q57 | **Decided:** a clone step that runs no learner code may reach the approved git source only; learner code runs only in a container that never had a network | (PRD) §C3.5 names a clone step; SEC-04 speaks of learner code and points to §C3.5; module rule 2 | Strict reading: code as a file through Moodle, which needs PRD changes (§4.3a, `repo_clone`, §C3.2, §C3.8, B8.4) |
| Q58 | **Decided:** the 10 minutes is the total wall time for one submission, clone included, enforced on the host; the value is validated in the lab. Budgets: setup 60 s, clone 120 s, fixed-helper and `command:` checks 300 s, cleanup 30 s (510 s of the 600 s) | (PRD) §C3.5 gives one limit with no scope | Another scope changes only §9.2.5 |
| Q59 | Per-job storage is a fixed-size filesystem image with an inode cap, created and mounted (`nosuid,nodev`) by a small fixed host helper the worker calls, and deleted after the run. If the sandbox VM cannot provide this, a tmpfs volume (counted against memory) is the fallback | Hard size and inode limits without reducing the learner's 2 GB; deterministic deletion | Another mechanism changes only §9.2.5 and the reaper's volume step |
| Q60 | User-namespace remapping on a rootful Docker daemon | Keeps the standard cgroup v2 limits, AppArmor and the Docker SDK path while removing host root from container UID 0. Rootless behaviour for cgroup delegation and networking is (lab) | Rootless: change §9.2.1 daemon settings and the worker install steps; container settings unchanged |
| Q61 | gVisor is optional. v1 is designed for `runc` and is to be reviewed with it; no gVisor evaluation starts without approval. `GRADING_SANDBOX_RUNTIME` keeps the choice to configuration | Root `CLAUDE.md` §8 (no new tool without approval); the VM is the proposed main boundary in either case (Q23) | If the evaluation is approved and adopted: add `runsc` to §8 with version and licence check, run T56; nothing else changes |
| Q62 | **Decided:** the sandbox host reaches the database only through `SECURITY DEFINER` functions with a lease token and a claim cap; no table grants; holds after T54 and the independent review | Least privilege on tables; the claim and forgery exposure remains (§9.2.9; §9.2.6) | Table grants: revert §5.3 roles to the earlier text and drop T54; accept the larger residual risk in §9.2.9 |
| Q63 | The lab administrator named by the guide provisions and patches the sandbox host. Check images are built off the sandbox VM (CI or the tools host), and their digests are listed in the file named by `GRADING_SANDBOX_IMAGE_DIGESTS` (§6.3; digests are not secrets). Kernel and runtime patches are applied at least monthly and promptly for critical advisories. Monitoring is the worker heartbeat on `/health` | OPS-03, §9.2.1; no owner is named in the PRD | Change owner or schedule only; no design change |
| Q64 | The guide named Akshita (Student 1, outside Module 3) as independent reviewer; she accepted. Two sign-offs: (1) review §9.2 design and configuration on the dedicated sandbox VM; when passed, this authorizes only T27–T32, T43–T55 and T57 with malicious test repositories on that VM; (2) review those results, including proof on the pinned Docker version that a container cannot rejoin the network. Repeat review after any §9.2 control change. **Gate:** no learner code runs until part two passes | Q30; App-D; module rule 2; guide, #112 comments 7770085378 and 7759479898; Akshita acceptance, #112 comment 7777923909 | Reviewer and stages decided; evidence/sign-offs pending |
| Q65 | **Decided:** "reported" means: the affected check is `fail` or `error`; its evidence shows the blocked action (for example a refused or unreachable connection in the captured output); and the run records that the container's network removal was confirmed on the host. A4 passes only if the mentor can see all three | (PRD) §C3.7; the host cannot observe a network attempt in a container with no network | A stricter definition would need host-side detection (for example syscall auditing): a new (proposed) item and possibly a new tool |
| Q66 | **Decided:** two containers per submission, one after the other; PRD §C3.5 amended | Guide, 20 Dec 2026 | — |

### 12.4 Conflicts in the owner's recommendations (flagged for the guide; rows marked "Resolved in this draft" are the owner's proposals, which the guide confirms when he approves)

| Recommendation | Conflicts with | Question |
|---|---|---|
| Two containers (Q66, §9.2) | §C3.5 "one container per submission"; the one-container design in §7, §9.2.2 and §12.3 | **Resolved by the guide** (20 Dec 2026): two containers; §C3.5, §7, §9.2 and §12.3 changed to match |
| Stage budgets (Q58, §9.2.5) | They totalled 690 s against the proposed 600 s overall deadline (§C3.5's 10-minute limit) | **Resolved in this draft (owner's proposal):** the dependency stage is removed; the stages total 510 s, inside 600 s. Removing the container counts towards the 600 s. The guide confirms or changes this when he approves the design |
| Dependency installation (Q58, Q66) | §9.2.12 and Q27: pre-baked images, no package installation, no package mirror. Fetching packages also needs network beyond allow-listed git sources (§9.2.4) | **Resolved in this draft (owner's proposal):** pre-baked images, no mirror in v1. A package missing from the image gives the check result `error` with reason `dependency_missing` (§9.2.12). A mirror can be proposed again in a later release with the guide's approval |
| Clone audit record (Q57, §9.2) | The sandbox-host role has no table grants (§5.3), so it cannot write `shared.audit_log` | **Resolved in this draft (owner's proposal):** the `SECURITY DEFINER` submit function writes the audit row (§9.2.6). A clone reads from a git host and changes no learner data; the row is for traceability (OPS-06) |
| Results through a narrow push channel instead of a database login (alternative, Q62, §9.2.9) | The sandbox-host role and `SECURITY DEFINER` functions in §5.3 and §9.2.6; Student 2's migration tool (Q36) | **Resolved by the guide** (20 Dec 2026): not adopted; the database route is accepted with the claim cap (§9.2.6). Revisit if the independent reviewer (Q64) asks for it |
| Run id (Q70, §5.3) | `job` has no run column, and `shared.audit_log` belongs to Module 2 (§5.3) | **Resolved in this draft (owner's proposal):** a `run_id` column on `grading.job`; no change to the audit log. To confirm with Student 2: audit entries hold object ids with no foreign key |

### 12.5 Release 4 comparison prompt dependency (review note: unresolved, awaiting the guide's judgement)

**Question (unresolved):** whose prompts does the Release 4 comparison use for chapters, summaries
and practice?

This note records a possible dependency. It does not change the PRD, the release dependency table
or §13, and it does not decide anything. Release 3 and Release 5 are **not** confirmed dependencies
of Release 4: the PRD lists only R0 and R1 (CK-09) for it. The question is open, and the guide's
judgement is awaited.

**Documented facts** (each can be checked in the document named):

- PRD B8, row B8.6: "Fixed inputs and expected outputs for practice drafts, grading drafts,
  chapters and summaries."
- PRD FR-M-03 (Release 4): "run B8.6 on the local small model and the hosted API; report quality
  (wrong-answer rate, agreement), mentor review time and cost per task."
- PRD C3.7: "Comparison report delivered with all three measures for both providers."
- PRD release table: Release 4 depends on "R0, R1 (CK-09)". Nothing else is listed.
- Chapters and summaries are produced by the video pipeline (FR-V-05 chapters, FR-V-06 summary,
  both through the B5.1 model interface), which is Release 3 (module 4).
- Practice drafts are FR-S-12, which is Release 5 (stretch).
- `modules/grading/CLAUDE.md`, rule 7: "The comparison study uses the fixed set B8.6 and the same
  prompts for every provider."
- §11.4 of this document: grading inputs come from B8.4; practice, chapter and summary inputs must
  be agreed with Students 1 and 4 (Q12); the set and its rubric are fixed before any comparison run.
- §13 of this document, work breakdown: PR 26 (`model-bench` and report) depends on PR 7
  (`model_interface`), PR 11 (the B8.6 set) and PR 20 (the draft worker with the `grade_draft` prompt
  v1). No chapter, summary or practice prompt appears in the list.
- B8.6 README (merged in #33): O1 (who supplies chapter, summary and practice inputs) is decided by
  the guide on issue #186 (grading inputs Student 3, practice inputs Student 1, chapter and summary
  inputs Student 4, coordination Student 2). O7 (practice task shape and output format) is proposed
  by Student 1 and approved by Akshita under PRD B.0 rule 3 (the rule: [comment 7088877318](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318), item 3; the approval: [comment 7096886192](https://github.com/narenccode/learnops/issues/186#issuecomment-7096886192); the guide's note: [comment 7156575234](https://github.com/narenccode/learnops/issues/186#issuecomment-7156575234)).

**Author's interpretation** (not a documented fact):

The comparison runs "the same prompts" on both providers, and the fixed set includes chapters,
summaries and practice. The grading draft prompt (PR 20) is planned inside Release 4. The chapter
and summary prompts belong to Release 3 and the practice prompt to Release 5, and none of the
three appears in the Release 4 work breakdown or in the Release 4 dependencies. The documents do
not say:

- a) whether the Release 4 report must cover chapters, summaries and practice, or only grading
  drafts;
- b) if it covers them, which prompt versions it uses, and who freezes them and records the
  provider they were developed on (§11.2, fairness notes);
- c) whether that makes Release 3 (and, for practice, Release 5) a dependency of FR-M-03.

**Options** (for the guide):

- A. The Release 4 report covers grading drafts only. Chapters, summaries and practice are
  reported as "not run", with the reason. FR-M-03 and C3.7 would then need a stated scope.
- B. The report covers grading drafts, chapters and summaries. It uses the prompts of Release 3,
  so Release 3 becomes a stated dependency of FR-M-03. Practice is reported as "not run".
- C. The report covers all four tasks. It needs the Release 5 practice prompt, so Release 5 is a
  stated dependency. Because Release 5 is stretch, the report could not be completed without it.
- D. The comparison writes its own prompt versions for the study. They would differ from the
  production prompts, so the result says less about what runs in production; module rule 7 (same
  prompts for every provider) would still hold.

Each option changes what "all three measures for both providers" in C3.7 means in practice.

**Owner's recommendation** (proposed; not a decision). Option A as the required report, with chapters and summaries added only if the Release 3 prompts are frozen before the comparison (option B, optional); the study then uses those prompts as they are and records the provider they were developed on (§11.2). Practice is reported as "not run, stretch (Release 5)". Option D is not recommended: it would say little about what runs in production. This keeps Release 4 dependent only on Release 0 and Release 1 (PRD D1). It needs one sentence in PRD C3.7 and FR-M-03, the guide's text: "for the tasks whose release is frozen; others are reported as not run".

**Status: OPEN for the guide.** The recommendation above is the owner's; no dependency is added to the
PRD, the release table or §13 until the guide decides.

## 13. Work breakdown

One requirement (or one tightly related group) per pull request. "Gate" is something that must be true before the pull request is merged or before its artifact is run. Every pull request updates `docs/traceability.md` and the README where relevant. The order below changes the earlier order so that lab verification comes before any fixture recorded from Moodle.

**Release 0** (foundation; allowed before this document is approved, except where noted). **Status on 23 Nov 2026:** PRD D1, which changed after this plan was written, moves `libs/lti`, `libs/moodle_ws` and `libs/model_interface` (FR-M-01, FR-M-02) out of Release 0 into the first release that uses them (for `model_interface` and the speech interface that is **Release 3**, where Video first uses them; guide, #112, 27 Nov, item 8). Rows 5a to 5g, 7 and 8 are therefore work of that later release that was done early; the other rows stay Release 0. PR #259 corrects the Release 0 tags of FR-M-01 and FR-M-02 in PRD §C3.3 and §C3.10 (§12.2).

| Order | Pull request | Requirements | Depends on | Notes |
|---|---|---|---|---|
| 1 | B1 submission rule, check-config schema, examples (Student 1) | B1 | Q33 (Q32 is decided: PRD B1.5, #87) | Release 0; the submission rule is merged (#87); examples validate (T35) |
| 2 | Marking-table parser in `libs/contracts` (Student 2) | B1.3, CK-09 | 1 | Release 0; T01 |
| 3 | Lab verification records for the 18 B4 §5 checks (the contract's list), and recorded fixtures (with Student 2) | App-C 1 | lab ready | Release 0; results in `docs/decisions/` |
| 4 | B4 rules, schema and allow-list example (`contracts/moodle-ws.v1.*`; merged as #27, #64, #150 and #167) | B4 | — | Frozen when #251 merged after the accepted Moodle 5.3 lab run (decisions 0018 and 0019); future changes use PRD B.0 rule 3 and `/contract-change`. |
| 5a | `libs/moodle_ws`: errors and messages | B4 (interim FR-G-01, FR-G-06; Q43) | 4 | Release 4 (PRD D1); merged (#151) |
| 5b | `libs/moodle_ws`: token wrapper and redaction | B4 (interim FR-G-01, FR-G-06; Q43) | 5a | Release 4 (PRD D1); merged (#151 token, #152 redaction); T05 |
| 5c | `libs/moodle_ws`: site settings, one token per site | B4 (interim FR-G-01, FR-G-06; Q43) | 5b | Release 4 (PRD D1); merged (#151; https only and a refusal of the same token on both sites in #168) |
| 5d | `libs/moodle_ws`: allow-list | B4 (interim FR-G-01, FR-G-06; Q43) | 5c | Release 4 (PRD D1); merged (#153); T04 |
| 5e | `libs/moodle_ws`: client, transport protocol and draft rule | B4 (interim FR-G-01, FR-G-06; Q43) | 5d | Release 4 (PRD D1); merged (#153 transport interface, #161 and #162 client guards, #164 outcomes, #165 and #166 the guarded write); fake transport only |
| 5f | `libs/moodle_ws`: client adversarial tests and final documentation | B4 (interim FR-G-01, FR-G-06; Q43) | 5e | Release 4 (PRD D1); merged with the pieces above (#161 to #168) |
| 5g | `libs/moodle_ws`: real transport, error mapping, normalized models, file download, response-shape tests | B4 (interim FR-G-01, FR-G-06; Q43) | 3, 5f | Implemented (#297, #315, #318, #322); direct Moodle 5.3 reads were tried on 7 Dec and a report file was downloaded on 8 Dec (decision 0019). Tests use fictional answers, not recorded lab fixtures. Full grading fetch through the lab remains unverified. |
| 6 | B5 contract, PRD text and examples (`contracts/model-interface.v1.schema.json`, decision 0001; ready to freeze as it is, guide, 30 Nov) | FR-M-01, FR-M-02 | Q38 (closed) | Release 0; merged (#25; the guide records the freeze with the whole contract set); reviewed by Students 1 and 4; T35 |
| 7, 8 | `libs/model_interface` (registry, errors, retries, budget, `CallLogger`, fake and local providers) and the speech interface (90-minute dry run) | FR-M-01, FR-M-02 | 6 | Release 3 (PRD D1; first user Video); no keys anywhere; T06 to T09; FR-M-01 is merged as seven pull requests, #170 to #176 (they replace #35, which is closed); the FR-M-02 speech skeleton is merged (#182); speech logging is in review (#187); a real speech service waits for ADR 0002 (#98) and the lab |
| 9 | Shared schema and migration tool (Student 2); `shared.course_link` columns recorded (Student 3, the B4 owner; guide, issue #146, [comment](https://github.com/narenccode/learnops/issues/146#issuecomment-7053266049)) | OPS-06, OPS-07 | Q36 | Release 0; T11; not done. The B3 contract, the Studio design and the guide agree that the columns stay with the B4 owner; this document said Module 2 until now |
| 10, 11 | B8.4 generator, development and test splits, reference grades; B8.6 set and rubric (with Students 1 and 4) | B8.4, B8.6 | 1, 2, Q12, Q13 | Release 0; splits sealed. B8.4 is merged (33 submissions in the B1.5 form, #31, #189 and #190, with 25 author grades that are labelled as not reference grades); its 33 mentor reference grades are in since 25 Nov 2026 (#221, a student acting as mentor, Q13), and it stays provisional. B8.6 is merged (#33, 23 November 2026); its grading-draft item `gd-001` is ready (provisional, not reviewed) and no model runs on it until `GradeDraftInputV1` / `GradeDraftV1` are agreed |
| 12 | Contract freeze gate (Student 2) | PRD §B.0 | 1 to 11 | Release 0; examples, fixtures, round trip, consumer tests pass; lab list recorded; guide approves the PRD amendments |

**Rows 5a to 5g were proposed as a sequence of stacked pull requests.** CLAUDE.md §7 item 9 now says a pull request is built on `main`, never on another unmerged one. The library pieces merged as separate pull requests (#151 to #153, #159 to #168, #297, #315, #318 and #322). Rows 5a to 5g name `B4` in the title or description because the library has no requirement ID of its own (Q43). The B4 lab run was accepted and the contract froze with #251. The real client read path and report-file download were exercised manually on Moodle 5.3; there is no full end-to-end grading-fetch run or checked-in set of recorded response fixtures.

**Release 4** (starts only when this document is approved):

| Order | Pull request | Requirements | Depends on | Notes |
|---|---|---|---|---|
| 13 | `grading` schema, queue, worker runner, heartbeat | FR-G-01 to FR-G-08 (foundation) | 9 | T11 to T14 |
| 14 | Web scaffold: LTI session, `require_course_access`, CSRF, error shape, strings module | SEC-01, SEC-02, SEC-09 | 13, `libs/lti` | T15 to T18 |
| 15 | Fetch worker and CLI | FR-G-01 | 2, 5g, 13 | Implemented across #397, #401, #403, #408, #413, #416, #420 and #426. Full end-to-end grading fetch against the Moodle 5.3 lab remains to be verified. |
| 16 | http_check worker | FR-G-02 | 15 | T33 |
| 17 | Sandbox image and in-container helpers (clone helper, file-check helper) | FR-G-02 | Q27, Q33, Q63 | Image digests pinned; T45 |
| 18 | Sandbox worker on the sandbox host (§9.2.2: preparation and execution containers), daemon settings, firewall rules, database functions with the claim cap, reaper, malicious and tampering repositories | FR-G-02 | 17, Q22, Q23, Q59, Q60 | **Independent review (Q30, Q64) before any learner code runs**; T27 to T32, T43 to T55, T57. If the review is not complete at the Release 4 gate, repository checks stay disabled until a later patch release (guide, 20 Dec 2026). A gVisor evaluation (T56) is a separate pull request, only if Q61 approves it |
| 19 | Machine checks (six) | FR-G-02 | 18 | T29, T30 |
| 20 | Draft worker, validation, `grade_draft` prompt v1 | FR-G-03 | 7, 19 | T10 |
| 21 | Review API and UI | FR-G-05 | 14, 20 | T19, T38 |
| 22 | Approval events and audit | FR-G-07 | 21 | T12, T37 |
| 23 | Write worker and protocol (no revert; manual undo steps for the README, checked on a lab site) | FR-G-06 | 5g, 22, 3 | T21 to T24 |
| 24 | Resubmission and stale handling | FR-G-08 | 23 | T26 |
| 25 | Similarity fingerprints, worker, UI, calibration set with fictional synthetic reference solutions | FR-G-04 | 19, Q49, Q68 | T34 |
| 26 | `model-bench` and report | FR-M-03 | 7, 11, 20 | T41 |
| 27 | Harness: grading smoke test and role test "no grade visible" (Student 2) | FR-C-08 | 23 | T25, T42 |
| 28 | Compose files, `.env.example`, README, data map, traceability | OPS-01 to OPS-09 | each pull request contributes | T36 |
| 29 | Measurement runs G-4, G-5, G-10 (with mentors; the guide checks) | A1, A2, A7 | 20 to 26 | T39 to T41 |

Release 4 work also depends on Release 1 (CK-09) (PRD §D1).

## 14. Review and approval

- [x] Owner: I understand and can explain every section.
- [x] Peer reviewer: checked against the PRD chapter and the contracts; comments resolved.
  - Limits of the peer check: it does **not** cover §9.2 (the sandbox design, about 270 lines, the SEC-04 part). The independent review of Q30 and Q64 is separate and has not been done. The owner's proposals added in #218 were read as proposals and not verified against a running system; nothing in the grading module has been built or tested. The peer check is not the guide's approval.
- [x] Guide: approved (sets `Status: Approved`), in [comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371) (27 Nov 2026, item 3). **Scope:** section 9.2 is outside the approval ([comment 7157135474](https://github.com/narenccode/learnops/issues/186#issuecomment-7157135474), item 3, 25 Nov 2026; confirmed 27 Nov, item 4); the rows about it (Q57, Q58, Q62, Q66) and the Release 4 comparison note in §12.5 stay open. The approval does not confirm any row marked "Resolved in this draft" in §12.4 that is not already in the guide's answers on #186; those stay proposals until he says so.
