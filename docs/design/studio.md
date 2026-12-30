# Design document: Course Studio

**Module:** studio
**Owner:** @Akshita21-09 · **Peer reviewer:** @shraddha0103
**Release(s):** Release 2 (core), Release 5 (stretch)
**Status:** Approved
**Addendum:** §15 (FR-S-12, Release 5) is **Approved** by the guide on 30 December 2026 ([comment on #112](https://github.com/narenccode/learnops/issues/112#issuecomment-8213962379)); the code in §15.9 may start, each pull request with its peer approval, behind `STUDIO_PRACTICE_ENABLED` (off by default).

`Status` values: `Draft` → `In review` (peer reviewing) → `Approved`. **Only the guide sets
`Approved`**, in a pull request the guide merges. Feature code for this module starts only when the
status is `Approved` (foundation work listed in §13 under "Release 0" is allowed earlier).

> Reading key: **PRD** = stated by the PRD or a CLAUDE.md file. **Proposal** = my design choice, to
> be challenged in review. **Open** = the repository does not settle it; listed in §12. Items marked
> **Needs guide** require the guide's decision.

## 1. Purpose and scope

Course Studio helps mentors create and manage course content more efficiently using structured text or forms. It validates course packages, previews course content, and generates Moodle backup files (`.mbz`) that administrators can restore using Moodle's own Restore feature. It also supports importing existing Moodle backups back into editable course packages. The main goal is to let a mentor load a course in **15 minutes or less** (PRD G-1, §C1.7), compared with the current 2–3 hours (problem P1).

**PRD chapter and goals:** PRD §C1 — Course Studio; Goal G-1 — Fast course creation (≤ 15 min to load a 4-week course, vs 2–3 h; delivered in Release 2).

**Out of scope** (PRD §C1.11, complete list): editing a live Moodle course directly; quizzes and Moodle-stored rubrics; workshops; question banks. Course Studio generates backup files for administrators rather than modifying Moodle courses (PRD §A7 C-01, C-02). Also not part of this module (Proposal, follows other PRD chapters): restoring a backup into Moodle (the administrator does this with Moodle's own Restore, PRD §A5); releasing or writing grades (Module 3); video upload or processing (Module 4).

## 2. Requirements covered

Requirement wording is copied from PRD §C1.3. The "approach" and "components" columns are mine (Proposal).

| Requirement | Release | Approach in one line | Main components |
|---|---|---|---|
| FR-S-01: Create and edit a course package through a web editor (forms for structure; Markdown editor for bodies). | R2 | React editor: outline and item forms for structure, Markdown textarea for bodies; saves through the API as a new package version. The outline supports drag to reorder within the course pattern (PRD §C1.4; rules in "Reordering in the outline" below). | Front end, web API, package library |
| FR-S-02: Import and export a course package as a zip (so it can live in Git). | R2 | Package is a folder (B1.1); import unpacks and validates a zip, export zips the folder deterministically (sorted entries). | Package library, web API, CLI |
| FR-S-03: Validate against B1 and the checker rule library (shared with M2) on every save; show errors and warnings per item. | R2 | Schema validation (B1) plus a call to the shared checker rule library; results returned as per-item errors and warnings. No rules are re-implemented here. Where the validation runs (in the save request or in the worker) is the OPS-10 decision of §12 item 36, which covers validation on save as well as the §6.1 slice. | Validator adapter, web API, validation panel |
| FR-S-04: Render the marking table (B1.3) to HTML with `data-marking-table="v1"`. | R2 | Parse the `<!-- marking-table v1 -->` block, check that points sum to the assignment points, render an HTML table keeping the attribute. The renderer and the parser for the reverse direction are in `libs/contracts` (`marking_table_html.py`), not in Studio, because the grading assistant reads the same HTML (EXT-09). | Marking-table module |
| FR-S-05: Learner-view preview per week (HTML render of Page and Assignment as Moodle would show them, approximately). | R2 | Server-side Markdown → sanitised HTML, shown in a preview tab with neutral styling. Approximate by definition. | Renderer, front end preview tab |
| FR-S-06: Generate a Moodle backup (`.mbz`) in `full` mode. | R2 | Build worker writes the Moodle 5.3 backup structure (decision 0017; §12 item 2) for page, assign, url, label (h5pactivity is also listed in PRD §C1.5; it is not generated in Release 2 and comes in Release 5, §12 item 28) with completion, availability, grade items and marking workflow, then zips it. It writes no final-project or course-feedback activity, no course completion criteria and no badge (B1.4, root rule 8); a `full` build omits all of them (§12 item 25). | Backup generator, build worker |
| FR-S-07: Generate a Moodle backup in `sections-only` mode that never contains protected items (B1.4). | R2 | Same generator with a section filter; protected idnumbers and the protected section are refused at validation and again as a post-build assertion on the generated tree. The assertion also checks that the backup contains no course completion criteria and no badge. | Backup generator, validator |
| FR-S-08: Reverse import: `.mbz` → course package (pages, assignments, marking tables, unlock rules, idnumbers). | R2 | Unpack `.mbz`, read backup XML for the supported activity types, write a B1 package; unsupported items are reported, not dropped silently (Open, see §12). Moodle stores no `idnumber` for a section, so reverse import leaves a section's `idnumber` out and keeps its `number` (PRD B1.2 after #101 merges; issue #65). | Reverse importer, CLI, web API |
| FR-S-09: Keep every generated `.mbz` with a version number and the package hash; allow download of any previous version. | R2 | `studio.build` rows link a package version (with its hash) to a stored `.mbz`; download route serves any build. A failed build, including one that fails the harness restore (module rule 1, §5), never replaces the last good one. | Data model, storage adapter, web API |
| FR-S-10: Mentor sees and edits only packages linked to courses where they are Instructor (A5). | R2 | Every route checks the LTI session role and context against `shared.course_link`; administrators may access all courses. | Auth middleware, web API |
| FR-S-11: CLI: `studio validate`, `studio build --mode full\|sections-only`, `studio import-mbz`, each with `--dry-run`/`--check`. | R2 | Thin CLI over the same library the web service uses; exit codes 0/1/2 (OPS-05). | CLI |
| FR-S-12: *(Stretch)* Practice step: AI drafts (via B5) of checkpoint questions, drag-and-drop/ordering and one branching scenario; review cards (question, correct answer, distractors, explanation; keep / edit / regenerate / drop); preview with an open-source H5P player; approved items packed as ungraded H5P (B7). | R5 | **Not designed in detail now.** May start at any time, after the guide's go (PRD §C5, `modules/studio/CLAUDE.md`). Behind the `STUDIO_PRACTICE_ENABLED` feature flag (EXT-05, default off). Direction only: AI calls through `libs/model_interface`, review cards in the editor, output as ungraded `.h5p` plus a `course.yaml` entry. A separate design addendum is required before any code: **written in §15, approved by the guide on 30 December 2026.** | Future: practice drafter, review UI, H5P packer |

Deferrals: none inside Release 2. FR-S-12 is deferred to Release 5 by the PRD, not by me.

Release 2 also includes extending the harness to build → check → restore (PRD §D1). That harness is Module 2's code; Studio supplies the build step and fixtures (see §11).

**Reordering in the outline (PRD §C1.4 "drag to reorder within rules"; Proposal, §12 item 41).**
- **What a move changes.** B1 has no ordering field: the order of `sections` and of each section's `activities` is the order (PRD B1.1; B7). Dragging changes only that list position. It never changes an `idnumber`, a slug, a title or a body (EXT-06, module rule 6).
- **Allowed moves.** An activity within its week; a whole week. Moving an activity to another week is allowed and then validated like any other edit. A keyboard alternative (move up, move down) gives the same moves (UI-03).
- **"Within rules".** The editor refuses only a move that can never be valid: a week moved to the protected section's number (B1.4). Every other rule a new order may break is reported by the validation on save (FR-S-03), never silently fixed: one guide Page and one task Assignment per week (B1.2 rule 1), the unlock chain (B1.2 rule 2), a practice item right after the guide Page (B7). Errors block building (§C1.8), so a wrong order that a built rule reports cannot reach a backup.
- **Depends on §12 item 26 (raised by the peer reviewer on #127).** `libs/contracts` checks B1.2 rule 1 (`check_week_structure`) and rule 2 (`check_unlock_rules`), so a reorder that breaks either is reported. The B7 position (practice right after the guide Page) is not checked either, and no `not_checked` code names it yet (B7 §8), so the reorder help text says so in words.
- **Section numbers and the unlock chain after a week moves.** Open (§12 item 41): whether section `number`s follow the new order, and whether the editor may rewrite `unlock.after` to match it. Proposal: numbers are reassigned in the new order from the first week's number, and the editor *offers* a one-click "update the unlock chain to the new order" that the mentor confirms; nothing is rewritten without that confirmation.

## 3. Architecture

```mermaid
flowchart LR
    MENTOR(["Mentor / Admin"]) -->|LTI 1.3 launch| LTI["libs/lti"]
    MOODLE["Moodle 5.3<br/>(unmodified)"] -->|LTI launch| LTI
    LTI --> API["Studio web service<br/>(FastAPI)"]
    UI["React + TS static build"] --> API
    API --> LIB["studio library<br/>(package, validate,<br/>render, backup, reverse import)"]
    CLI["studio CLI"] --> LIB
    LIB --> RULES["Checker rule library<br/>(Module 2, shared)"]
    API -->|enqueue build| DB[("PostgreSQL 16<br/>schema studio + shared")]
    WORKER["Build worker<br/>(container)"] -->|take job| DB
    WORKER --> LIB
    WORKER --> FILES[("Package + .mbz store<br/>(storage adapter: local folder<br/>or S3-compatible)")]
    API --> FILES
    FILES -.->|".mbz download"| ADMIN(["Administrator"])
    ADMIN -->|Moodle's own Restore| MOODLE
    API -.->|"stretch, R5"| MI["libs/model_interface"]
```

| Part | Kind | Notes |
|---|---|---|
| Studio web service | Web service (FastAPI) | Editor API, validation on save, preview, build requests, downloads. Serves the static React build. Does no heavy work. |
| Front end | Static React + TypeScript build | Outline, item editor with validation panel, preview tab, build page (PRD §C1.4). |
| Build worker | Worker container | Generates `.mbz` from a package version. Runs outside request handlers (PRD OPS-10). |
| Reverse import | Library function, called by the worker (web) or CLI | Proposal: web requests enqueue it like a build, because large `.mbz` files take time. |
| `studio` CLI | CLI | `validate`, `build`, `import-mbz` over the same library. |
| Studio library | Module-internal Python package | Package model, validation, rendering, backup writer and reader. Shared code that other modules need lives in `libs/`, not here. |
| Shared libraries used | `libs/lti`, `libs/contracts`, `libs/model_interface` (R5), `libs/media_paths` (slugs) | Never copied. |

**Where Studio touches other systems (PRD C-02):**
- **Moodle:** only through a backup file that the administrator restores with Moodle's own Restore, and through LTI 1.3 launches. Studio calls no Moodle web-service function itself in R2. B3 says the LTI context is mapped to the Moodle course through web services (B4) and stored in `shared.course_link`; `libs/lti` does that lookup through `libs/moodle_ws` (§12 item 27).
- **BigBlueButton:** not touched.
- **Model interface:** not used in Release 2. R5 only, through `libs/model_interface` (C-10).
- **Media store:** not written by Studio. Studio stores only relative paths and slugs where a package references media (C-08).

**Importing a backup (PRD OPS-10).** `POST /api/imports` stores the upload and queues it; the worker reads it and makes the package, and `GET /api/imports/{id}` gives the job's state and report. The guide's decision of 20 December 2026 ([issue 112](https://github.com/narenccode/learnops/issues/112#issuecomment-7877257782)) let Release 2 read the backup inside the request, on condition: "If it proves too slow or resource-intensive, move it to a worker." Measured at the limits it took up to 130 s and 727 MB (`docs/releases/r2.md`), so the condition is met and the exception has ended. How the move is made is a design choice, decided by owner and peer ([issue 112, 21 December](https://github.com/narenccode/learnops/issues/112#issuecomment-7895838715)).

**Worker on a separate host (PRD OPS-10, EXT-04; guide's answer of 10 December, §12 item 29):** OPS-10 requires that workers can run on a different host from the web service "by configuration alone". The design meets this by letting the two sides share only two things, both reached through configuration:
1. **The PostgreSQL database** (`STUDIO_DATABASE_URL`). The worker connects to it over the network, claims queued builds there, and writes the result back. The worker accepts no inbound requests: it only polls the database and reads and writes storage. The one exception is `GET /health` (OPS-03), which answers on the worker's own health port.
2. **The package and `.mbz` storage, through a storage adapter** (EXT-04: "local folder or S3-compatible"). `STUDIO_STORAGE_STORAGE=local` uses a folder and works only when web service and worker can see the same folder (same host or a shared mount). `STUDIO_STORAGE_STORAGE=s3` uses an S3-compatible bucket and works across hosts. Moving the worker to another host is therefore a change of environment variables, not of code.

Downloads of `.mbz` go through the web service (it reads from the same adapter), so no signed media URL is needed and B6.4 is not used. Whether the PRD's two named backends are the intended choice for Studio, and whether the `s3` adapter ships in Release 2 or only `local` does, was decided on 10 December (§12 item 29): Release 2 ships only `local`, behind one storage adapter in `libs/` that Studio and Video share, and claims single-host operation.

**Queue mechanism (decided by owner and peer, §12 item 12):** the PRD requires "a job queue" but names none. The worker claims rows of Studio's own job table with `FOR UPDATE SKIP LOCKED`, with a lease and a heartbeat, so no new broker or technology is added.

**Deployment and documentation (PRD OPS-01, OPS-09).** The Studio web service and the build worker are two services in the repository's Docker Compose file, so one `docker compose up` on the tools host starts both with the other LearnOps services (OPS-01). The module README gives the install, configure, run, check and undo steps (OPS-09); it is started with the module skeleton (§13 row 1) and completed in §13 row 17.

## 4. Contracts

| Contract | Provided / used | Fields or functions I rely on | Change needed? |
|---|---|---|---|
| B1 Course package | Provided (owner) | `course.yaml` (`schema`, `course.shortname/fullname/slug/total_points/mode`, `sections[].number/title/idnumber/unlock.after/unlock.start_date`, `activities[].type/idnumber/title/body/points/submission/completion`), course pattern rules B1.2, marking table B1.3, protected items and modes B1.4 | none (after Release 0: additive only, via `/contract-change`) |
| B2 Course model | Used (through the checker rule library, as the PRD allows) | The model produced from a package or `.mbz`, and the rule results (CK-01…CK-13); the checker diff (FR-C-05) for the round-trip test | none |
| B3 LTI 1.3 launch | Used | Claims `iss`, `sub`, `roles`, `context`, `deployment_id`; role mapping (Instructor → Mentor, Administrator → Administrator, Learner refused); session bound to (`iss`, `sub`, context id) and expiring after 2 h idle (B3 §6, PRD B3); `shared.course_link`, keyed by `iss` plus context id (B3 §7). `sub` is unique only within `iss` (B3 §4), so Studio always stores the two together | none |
| B5 Model and speech interface | Used, R5 only | `model.run(task, inputs, output_schema)` | none |
| B6 Media paths | Used (slugs only) | Slug rules: lowercase ASCII, hyphens, immutable | none |
| B7 H5P practice output | Provided (owner), R5 | `.h5p` file plus `course.yaml` entry (`type: h5p`, `idnumber`, `graded: false`, and the required `file`: a relative path ending in `.h5p`, added to B1 by #54) | none |

No contract change is proposed. Two points need a contract owner's reading, listed in §12 (Open): where B1.3's allowed `Check` values are validated, and whether B1 can express "unsupported item found during reverse import".

## 5. Data model

Tables in schema `studio`. PRD §C1.5 names three tables and their main fields; the exact columns below are a **Proposal**.

| Table | Columns (Proposal beyond the PRD's named fields) | Keys |
|---|---|---|
| `studio.package` | `id`, `course_link_id` (→ `shared.course_link`), `slug`, `current_version_id`, `created_at` | PK `id`; unique (`course_link_id`, `slug`) |
| `studio.package_version` | `id`, `package_id`, `version_no`, `content_hash`, `author_iss`, `author_sub` (LTI `iss` and `sub`: `sub` alone is unique only within `iss`), `created_at`, `storage_path` (relative) | PK `id`; unique (`package_id`, `version_no`); FK `package_id` |
| `studio.build` | `id`, `package_version_id`, `mode` (`full`\|`sections-only`), `state` (`queued`\|`running`\|`generated`\|`failed`), `mbz_path` (relative), `result` (JSON: messages, failed element), `restore_state` (`pending`\|`passed`\|`failed`), `restore_result` (JSON: per Moodle version, outcome and the harness message), `requested_by_iss`, `requested_by_sub`, `created_at`, `finished_at` | PK `id`; FK `package_version_id` |

- **A build is good only when it restores (module rule 1; PRD §C1.5, §C1.8).** The worker sets `state = generated` when the `.mbz` is written; that is not success. The harness restores every build on fresh Moodle 5.3 and its result sets `restore_state`: `passed` only when it restores, `failed` when it does not. A build with `restore_state = failed` is a **failed build**: the build page shows it as failed with the harness message (C1.8 "restore problems … linked to the build"), and it never becomes the "last good version" that FR-S-09 and C1.8 keep. Until the harness has reported (`pending`), the build page says "not yet restore-tested". How the harness reports the result to Studio is a Proposal in §12 item 40. A mentor cannot download a build whose restore failed: the build routes answer 409 `restore_failed` with the harness message. The file stays in storage, so an administrator can diagnose it (decided by the guide, §12 item 42).
- **"Last good version" while a build is pending (Proposal; raised by the peer reviewer on #127).** The last good version is the newest build of the package with `restore_state = passed`. A `pending` build is never the last good version: while it waits, the previous passed build stays the last good one, and the new build can be downloaded only labelled "not yet restore-tested". If a package has no passed build yet, the build page says so and offers no "last good" download. **Which builds are restore-tested:** PRD §C1.5 says every build is restored automatically in CI or the harness, so every mentor build is queued for the harness, not only fixtures and CI builds. If the lab harness cannot keep up, builds stay `pending` and the last good version does not move; that capacity question is §12 item 40.
- Audit entries for state-changing operations go to `shared.audit_log` (OPS-06). That table is owned by the `shared` schema, not this module.
- **Migrations:** versioned and reversible (OPS-07, root rule). Each migration has an `up` and a `down`; `down` drops only what that migration created. A migration test applies up, down, up on an empty database.
- **Relative vs absolute:** `storage_path` and `mbz_path` are paths relative to a configured storage root. Package media references are relative paths or slugs, never full URLs (C-08). CK-12 (checker) flags full URLs; Studio's validation rejects them through the shared rule library.
- **Identity:** `idnumber`s and slugs are stored in the package and never derived from titles (EXT-06, module rule 6). Mechanism (Proposal): the editor shows `idnumber` and `slug` as read-only once a package version is saved, and renaming a title changes only the title. The validator also compares each new package version with the previous one and reports an error when an existing activity's `idnumber`, or the course `slug`, has changed or been reused for a different activity (B1.2 rule 6).
- **Dependency on `shared.course_link`:** `studio.package.course_link_id` refers to a table in the `shared` schema. Its key is now decided: **`iss` plus context id** (PRD B3; B3 §7, merged in #83). Its columns are owned by B4 (Student 3) and are recorded in decision 0015 (`docs/decisions/0015-shared-course-link-columns.md`), not here. Studio confirmed them on #209: `course_link_id` refers to the row's `id`, Studio reads the row by (`iss`, `lti_context_id`) and never writes it, and the foreign key is `ON DELETE RESTRICT` (§12 item 33).
- **Backup and restore (OPS-08):** the module README documents backing up and restoring the `studio` schema and the package/`.mbz` storage (folder or bucket) together, because a package version row without its stored file is unusable. The procedure is written when the first storage code exists.
- **Personal data:** only the LTI `iss` and `sub` are stored for authorship (both are needed, because `sub` is unique only within `iss`). No names or emails are stored by Studio (Proposal; see §9).

## 6. Interfaces

### Web/API (Proposal; all routes need an LTI session, SEC-02)

| Route | Purpose | Allowed roles |
|---|---|---|
| `GET /health` | status and version (OPS-03) | none required |
| `POST /lti/login`, `POST /lti/launch`, `GET /lti/jwks` | LTI 1.3 endpoints via `libs/lti` (B3) | Moodle |
| `GET /api/packages` | packages linked to the launch course | Mentor (own courses), Administrator (all) |
| `POST /api/packages` | create package, or import a zip (FR-S-02) | Mentor, Administrator |
| `GET /api/packages/{id}` | current package content | Mentor (own), Administrator |
| `PUT /api/packages/{id}` | save a new version and validate it (FR-S-03). Saving is light: it stores the version. Whether the validation result comes back in the same response or is queued for the worker and read from a status route (UI-04) is the OPS-10 decision of §12 item 36 | Mentor (own), Administrator |
| `PUT /api/packages/{id}/activities/{idnumber}?base=<n>` | save the Markdown of one activity as a new version; a stale `base` is 409 and nothing is stored; no B1 check (item 36); added with the editor's item form | Mentor (own), Administrator |
| `GET /api/packages/{id}/export` | zip download (FR-S-02) | Mentor (own), Administrator |
| `GET /api/packages/{id}/preview/{section}` | rendered learner view (FR-S-05); `{section}` is the week `number`, digits only | Mentor (own), Administrator |
| `GET /api/packages/{id}/outline` | weeks and activities of the current version, no body text (FR-S-01); added with the preview | Mentor (own), Administrator |
| `GET /api/packages/{id}/activities/{idnumber}` | the Markdown body of one activity of the current version, with its type, title, points, week, the version number it belongs to (a later save names it) and whether the activity has a body file at all (FR-S-01). Found by `idnumber`, never by position; the same checks as the outline route (staff only, the course link, a stored version). An idnumber used twice in one package is refused (422) rather than guessed; a body that is missing, too large or not text is refused (422) saying which file | Mentor (own), Administrator |
| `POST /api/render` | the learner-view HTML of the Markdown text in the body (`{"text": ..., "assignment_points": optional}`), with the same cleaning as the preview, the marking-table problems and what the cleaning removed (FR-S-05). Nothing is stored: every save is a new version, so a draft is shown without saving. Staff only, CSRF token and Origin (SEC-09), text capped at 64 KB (a page body is a few KB; the render is plain Python and takes longer than linearly on some inputs; 413 with the limit), at most two renders at once in a service (the next gets 429 and is told to wait), a lone surrogate or other malformed body is a 400, the text is never logged | Mentor, Administrator |
| `POST /api/packages/{id}/builds` | request a build with `mode`; returns a build id (FR-S-06, 07) | Mentor (own), Administrator |
| `GET /api/packages/{id}/builds` | the builds of a package, newest first, a page at a time (`limit` 1 to 200, default 50; `before` is the `next_before` of the page before; the last page has `next_before: null`), so that every "previous version" of FR-S-09 can be found and downloaded; added with the build routes (review of #471: no cap on how far back) | Mentor (own), Administrator |
| `GET /api/builds/{id}` | status and result (UI-04 progress) | Mentor (own), Administrator |
| `GET /api/builds/{id}/download` | `.mbz` download (FR-S-09) | Mentor (own), Administrator |
| `POST /api/imports` | upload `.mbz` for reverse import (FR-S-08) | Mentor (own), Administrator |
| `GET /api/imports/{id}` | state and report of an import | Mentor (own), Administrator |

Rules: Learner role is refused at launch (EXT-07; the check is not removed). A mentor receives 403 for packages of courses where they are not Instructor. State-changing requests carry CSRF protection (SEC-09). Errors follow §10.

### CLI (PRD FR-S-11, OPS-05)

All commands accept `--dry-run`, `--check`, `--config <file>`. Exit codes: 0 = OK, 1 = problems found (with `--check`/validation), 2 = error.

| Command | `--dry-run` | `--check` | Undo (documented in the module README) — Proposal, Needs guide |
|---|---|---|---|
| `studio validate <pkg>` | Same as running; changes nothing | Exit 1 when errors exist | Nothing to undo (read-only) |
| `studio build <pkg> --mode full\|sections-only` | Prints which sections and activities would be written and the output path; writes nothing | Reports whether a build is current for the package hash and would validate; writes nothing | Delete the build record and its `.mbz` for that build id; earlier builds are untouched (FR-S-09) |
| `studio import-mbz <file>` | Prints the package that would be created and any unsupported items | Reports whether the file parses and which items are unsupported | Remove the package folder/version the import created |

**Guide's decision, 20 December 2026** ([#473](https://github.com/narenccode/learnops/pull/473#issuecomment-7889361673)): each generated `.mbz` is tied to a stored package version with a version number, package hash and build record, the CLI's included. `studio build` finds the stored version whose content hash matches the folder, and refuses content that is not stored; its undo (`--undo <build id>`) deletes only builds the command made.

### Configuration (all through environment variables, C-06; every variable is added to `.env.example` with a placeholder when implemented)

| Variable (Proposal) | Purpose | Default | In `.env.example` |
|---|---|---|---|
| `STUDIO_DATABASE_URL` | PostgreSQL connection | placeholder | to add |
| `STUDIO_STORAGE_STORAGE` | `local` or `s3`: the backend of the shared `libs/media_storage` adapter, whose names are built from the prefix `STUDIO_STORAGE`. Release 2 refuses `s3` (§12 item 29) | `local` | yes |
| `STUDIO_STORAGE_ROOT` | root folder for packages and `.mbz` (`local` backend). **No default**: the library's default folder belongs to Video, and two modules must never share one by accident | none (required to store anything) | yes |
| `STUDIO_STORAGE_S3_*` | S3-compatible location and keys, read only when the `s3` backend is allowed (Release 5 or later); environment only, never logged (C-06) | none | no |
| `STUDIO_WORKER_POLL_SECONDS` | how often the worker looks for queued builds | 5 (Proposal) | to add |
| `STUDIO_PROTECTED_IDNUMBERS` | protected idnumbers (default `final-project,course-feedback`; B1.4 says configurable) | as shown | to add |
| `STUDIO_PROTECTED_SECTION` | protected section number (B1.4 says configurable) | Open: no default stated (§12 item 13) | to add |
| `STUDIO_MAX_UPLOAD_MB` | size limit for zip and `.mbz` uploads (SEC-05) | 50 (decided by owner and peer, §12 item 30) | to add |
| `STUDIO_MAX_UNZIPPED_MB` | total unzipped size limit, zip-bomb protection (SEC-05) | 200 (decided by owner and peer, §12 item 30) | to add |
| `STUDIO_MAX_ZIP_ENTRIES` | maximum files in an uploaded archive (SEC-05) | 5000 (decided by owner and peer, §12 item 30) | to add |
| `STUDIO_PRACTICE_ENABLED` | feature flag for the practice step, FR-S-12 (EXT-05) | `false`; no effect before Release 5 | to add |
| `STUDIO_VALIDATE_TIMEOUT_SECONDS` | time limit for one validation in the §6.1 slice (OPS-10, §12 item 36) | 10 (Proposal) | to add |
| `STUDIO_VALIDATE_INTAKE_ENABLED` | §6.1 Option B only: `false` closes intake, so `POST /api/validations` answers 503 and stores nothing; reading existing results still works. Used first in the teardown (§6.1, registration undo) | `true` (Proposal) | to add |
| LTI, session and secret variables | via `libs/lti` | owned by that library | by that library |
| `MODEL_PROVIDER`, `MODEL_NAME` | R5 only, via `libs/model_interface` | B5.2 | by that library |

No variable has been added to `.env.example` by this document.

### 6.1 First Moodle slice: validate a package from an LTI launch (Proposal; Needs guide, §12 item 35)

**Why.** The interim evaluation (17 Nov 2026) showed course input (demo D5) from the command line only. This slice is the smallest Studio feature that a mentor can open from inside a Moodle course: upload a course package and see its B1 validation result. It is pulled forward from Release 2 and needs the guide's go before any code (root `CLAUDE.md` §1 and §6a).

> **Implementation gate.** No code for this slice starts until (1) the guide has explicitly approved the pull-forward (§12 item 35), (2) validation is queued for the Studio worker (§12 item 36, decided), and (3) this document says `Status: Approved`.

**Requirements, in part only:**

| Requirement | Part delivered by this slice | Part left for the full Release 2 work |
|---|---|---|
| FR-S-02 | Import a zip and unpack it safely, for validation only | Export; storing the package; versions |
| FR-S-03 | B1 validation through `libs/contracts` (`validate_package` over a `DirectorySource` from `libs/contracts/source.py` for the unpacked temporary folder; Studio writes no package reader of its own), errors per item with location and fix hint | The checker rule library (needs Module 2, §12 items 10 and 26); validation on every save in the editor |
| FR-S-10 | Mentor or Administrator role from the LTI session; Learner refused | The per-course check against `shared.course_link`; not needed here because the slice stores nothing that belongs to a course |

**Not in this slice:** no stored packages or package versions, no build, no `.mbz`, no preview, no editor, no Moodle web-service call. What is stored depends on the OPS-10 decision ("Heavy work" below):
- **Option A** stores nothing; the temporary folder is removed when the request ends.
- **Option B** is **not** storage-free: it keeps, for a limited time, a validation row, the uploaded zip (until the worker has processed it) and the result, each scoped to the requesting user and the LTI context (`iss`, `sub`, context id as carried by the B3 session).

In both options the slice keeps nothing that has to be linked to a Moodle course id: the LTI context id from the session is enough to scope a validation. So the slice does not need `shared.course_link` and does not depend on the course-binding question (§12 item 27).

**Boundary with Module 2 (checker).** This slice calls **only** `libs/contracts.validate_package()`. It does not call the checker rule library, does not implement any CK rule, and does not implement FR-S-03 in full. Errors that belong to CK-01…CK-13 (for example the semantic B8.3 planted errors that only the checker detects) are **not** detected by this slice. When the checker rule library exists (§12 items 10 and 26), the full FR-S-03 work adds it; this slice does not grow its own copy of any rule (module rule 5).

**Prerequisites (each outside this module):**

1. #83 (B3 launch contract, `contracts/lti-launch.v1`) merged. **Met:** merged on 2026-11-18.
2. ADR 0001 Stage 1 (library and pins) and Stage 2 (security design) approved, and `libs/lti` built with a FastAPI router (login, launch, JWKS) and a session check that returns the normalised B3 result.
3. #61 (B8.2 sample course) and #87 (B1 submission-format rules) merged, so the demo shows those rules. **Met:** both are on `main`.
4. HTTPS on the `tools` VM (the B3 state cookie is `SameSite=None; Secure`).
5. This document `Approved`.

**Flow.**

```mermaid
sequenceDiagram
    participant M as Mentor (browser)
    participant MO as Moodle 5.3 (unmodified)
    participant L as libs/lti (in the Studio service)
    participant S as Studio web service
    participant C as libs/contracts
    M->>MO: open activity "LearnOps Studio" (idnumber demo-d5)
    MO->>L: OIDC login, then signed launch (LtiResourceLinkRequest)
    L->>L: validate; map role; refuse Learner (EXT-07)
    L->>S: session with normalised B3 result
    S-->>M: "Check a course package" page
    M->>S: POST zip (CSRF token)
    S->>S: size and type checks, safe unzip to a temporary folder
    S->>C: validate_package(DirectorySource(tmp), config)
    C-->>S: ValidationReport (errors, not_checked)
    S->>S: delete the temporary folder
    S-->>M: result table
```

**Routes (additions to §6; all except `/health` and the LTI endpoints need a valid session):**

| Route | Purpose | Allowed roles |
|---|---|---|
| `GET /` | The "Check a course package" page (static React build) | Mentor, Administrator |
| `POST /api/validate` | Option A: multipart upload of one zip; returns the result below. Stores nothing | Mentor, Administrator |
| `POST /api/validations`, `GET /api/validations/{id}` | Option B: queue one zip and return an id; read status and result. Read access as below | Mentor, Administrator |

**Read access to a queued validation (Option B; Proposal, Needs guide, §12 item 39).** A validation is readable only by the user who started it, in the same LTI context: the session's (`iss`, `sub`, context id) must equal the values stored with the row. **Administrators get no wider access in this slice:** an Administrator reads only their own validations, like a Mentor. Reason: a validation is a short-lived check for the person who uploaded it, not course data, and §2's "administrators may access all courses" (FR-S-10) is about stored packages, which this slice does not have. For any other user, and for an unknown id, the route returns 404 with the same message, so it does not reveal whether the id exists. Validation ids are random (UUID), never sequential.

The flow diagram above shows Option A; in Option B the "safe unzip" and `validate_package` steps run in the worker, and the page polls `GET /api/validations/{id}`.

**Result payload (Pydantic model; Proposal).** Two separate parts: `b1` is a direct mapping of `ValidationReport`, so no rule logic sits in Studio; `checker` is a fixed notice that the checker rules did not run. The two are never merged into one list.

| Field | Source / meaning |
|---|---|
| `package_name` | Upload file name, shortened; never the file contents |
| `b1.ok` | `ValidationReport.ok`. **Means only that the implemented B1 checks found no error.** It does not mean that the package is fully valid, nor that the Course Checker passed |
| `b1.errors[]`: `code`, `rule`, `message`, `fix_hint`, `location`, `idnumber` | `ValidationReport.errors` (`Issue`); message and hint unchanged from `libs/contracts` |
| `b1.not_checked[]`: same fields | `ValidationReport.not_checked`: the **B1** rules that `libs/contracts` has not implemented yet or that did not run |
| `checker.run` | Always `false` in this slice |
| `checker.notice` | Always "Checker rules (CK-01…CK-13) were not run in this version." |

*Example 1, valid package (B8.2 sample course).* The codes and texts are those `libs/contracts` on `main` returns today; the list of `not_checked` codes changes as `libs/contracts` implements more rules (re-checked on `main` on 2026-11-18 after #54, #101 and #110 merged: B8.2 gives no errors and nine `not_checked` codes, the ninth being `h5p_files_not_checked` from #54), and the tests read it from `libs/contracts`, not from this document, so the number is never fixed in a test.

```json
{
  "package_name": "b8-2-sample-course.zip",
  "b1": {
    "ok": true,
    "errors": [],
    "not_checked": [
      {"code": "points_total_not_checked", "rule": "B1.2 rule 3",
       "message": "Not checked: graded points across the course sum to total_points.",
       "fix_hint": "…", "location": [], "idnumber": null}
    ]
  },
  "checker": {"run": false, "notice": "Checker rules (CK-01…CK-13) were not run in this version."}
}
```

(Shortened: the real `not_checked` list also carries `unlock_completion_not_checked`, `idnumber_reuse_not_checked`, `marking_table_not_checked`, `check_vocabulary_not_checked`, `protected_section_not_checked` and `h5p_files_not_checked`; `fix_hint` is the text from `libs/contracts`.)

*Example 2, invalid package (one duplicate idnumber).*

```json
{
  "package_name": "week2-duplicate.zip",
  "b1": {
    "ok": false,
    "errors": [
      {"code": "duplicate_idnumber", "rule": "B1.2 rule 6",
       "message": "sections[1].activities[0].idnumber: the idnumber 'w1-task' is already used at sections[0].activities[1].idnumber. Idnumbers must be unique in the course.",
       "fix_hint": "Give this section or activity its own idnumber. Idnumbers are unique across the whole course, sections and activities together.",
       "location": ["sections", 1, "activities", 0, "idnumber"], "idnumber": "w1-task"}
    ],
    "not_checked": ["… same B1 list as in example 1 …"]
  },
  "checker": {"run": false, "notice": "Checker rules (CK-01…CK-13) were not run in this version."}
}
```

**Page (UI-01 to UI-05, UI-07).** One file input, one button, one result area in three separate blocks, in this order:
1. **B1 result.** If `b1.ok` is true: "No errors in the B1 checks that ran." Never "valid", "passed" or "ready". If false: one row per error with the place (`location` and `idnumber`), the message and the fix hint.
2. **B1 checks that did not run.** The `b1.not_checked` list, under its own heading.
3. **Course Checker.** The `checker.notice`, always shown, under its own heading, whatever the B1 result.

So "no errors" is never shown as "fully checked" (FR-S-03, §C1.8; §10 row "Checker rule library unavailable"). Every error row shows the place (`location` and `idnumber`), the message and the fix hint. All strings live in the module's one strings file. Works at 375×812, 1366×768 (100, 125, 150 %) and 683×768 without horizontal scrolling; keyboard operable; labelled field.

**Security (additions to §9 for this slice).**
- SEC-01, SEC-02: only through `libs/lti`; the route reads the role from the server-side session, never from the request.
- SEC-05: the limits of §6 (`STUDIO_MAX_UPLOAD_MB`, `STUDIO_MAX_UNZIPPED_MB`, `STUDIO_MAX_ZIP_ENTRIES`) apply. Zip structure checked by content; entries outside the target folder, absolute paths and links rejected; the temporary folder is outside any web root and removed in a `finally` block, also on error.
- SEC-06: Option A stores nothing; Option B stores the zip until processed and the result with the requesting `iss`, `sub` and context id (add to `docs/data-map.md` with the implementing PR). Logs carry request id, `iss`, `sub`, context id, outcome and counts of errors; never `name`, `email` (B3 §10.1), file names inside the package or file contents.
- SEC-09: CSRF token on `POST /api/validate` (Option A) or `POST /api/validations` (Option B); cookie flags as set by `libs/lti`.

**Heavy work (OPS-10; Needs guide, §12 item 36).** OPS-10 says heavy work runs in worker containers fed by a job queue, never inside web request handlers. Two options; **the guide decides, and no code starts before that** (implementation gate above):

| | Option A: in the request, with a time limit | Option B: queued for the Studio worker |
|---|---|---|
| Meets OPS-10 as written? | **No**, unless the guide rules that validating one size-limited package is not "heavy work". A child process inside the request is still work inside the request handler | **Yes** |
| Flow | `POST /api/validate` unzips and runs `validate_package` in a short-lived child process (standard-library `multiprocessing`; a thread cannot be stopped from outside) and returns the result. At `STUDIO_VALIDATE_TIMEOUT_SECONDS` (Proposal: 10) the child is ended, the temporary folder removed and the time-limit message returned | `POST /api/validations` checks the upload limits, stores the zip through the storage adapter (§3), inserts a queued row and returns a validation id. The worker of §3 claims it, unzips, validates, writes the result and deletes the zip. `GET /api/validations/{id}` returns status and, when done, the result payload (UI-04 progress) |
| Data | None | A `studio.validation` table (id, state, requesting `iss`, `sub` and context id, result JSON, timestamps) with a reversible migration (OPS-07); the uploaded zip until processed (SEC-05: outside any web root); result retention Needs guide (§12 item 16) |
| Extra cost | None | The queue mechanism (§12 item 12) and the worker container must exist first; §13 row 5 style migration |

Both options return the same result payload and show the same page. The upload limits (SEC-05) are checked before any unzip in both.

**Configuration added:** `STUDIO_VALIDATE_TIMEOUT_SECONDS` (Option A, or the worker-side limit in Option B; Proposal) and, for Option B only, `STUDIO_VALIDATE_INTAKE_ENABLED` (Proposal; closes intake before a teardown); both are listed in the §6 configuration table. The LTI variables belong to `libs/lti`. Nothing is added to `.env.example` by this document.

**Errors (additions to §10).**

| Situation | Message (what to do next) |
|---|---|
| No file or not a zip | "The file is not a zip archive. Export the course package as a zip and upload it again." |
| Over a size or entry limit | "The package is larger than {limit}. Remove large files from the package and upload it again." |
| Unsafe entry in the zip | "The zip contains a file outside the package folder ({entry}). Re-create the zip from the package folder." |
| `course.yaml` missing or unreadable | The message and hint from `libs/contracts` (`messages.py`), unchanged |
| Time limit reached | "The check took too long and was stopped. Try again; if it happens again, tell the administrator." |
| Session expired | "Your session has ended. Open LearnOps Studio again from the Moodle course." |

**Tests (written first; additions to §11).**

| Test | Expectation |
|---|---|
| Launch as Instructor | Page returned. Uses signed launch fixtures provided by `libs/lti` tests; the #83 test vectors cover only the normalised result, not signed launches |
| Launch as Learner only (signed fixture from `libs/lti`) | Refused with "not available in this version" (EXT-07) |
| Payload from the session matches B3 | Checked against the #83 schema and test vectors |
| `POST /api/validate` without session / without CSRF token | 401 / 403 |
| B8.2 sample course zip (#61) | `b1.ok` true; `b1.not_checked` equal to what `libs/contracts` returns; page says "No errors in the B1 checks that ran" and never "valid" or "passed" |
| Any result, valid or not | `checker.run` is `false` and `checker.notice` is present; the page shows it in its own block, separate from `b1.not_checked` |
| Payload shape | Examples 1 and 2 above, rebuilt from fixtures, validate against the Pydantic model |
| B8.3 CK-rule planted-error copies | **Precondition:** each fixture is B1-valid (asserted in the test with `libs/contracts.validate_package`, before the slice runs), so a B1 rejection can never be mistaken for CK detection. Expectation: `b1.ok` true, no CK-rule error reported by this slice, checker notice shown. These fixtures belong to the B8.3 CK detection dataset and are used here only to show that the slice does **not** detect CK errors |
| B1-invalid packages (separate set) | Built only for these tests (for example duplicate idnumber, protected idnumber, missing body file, missing or unreadable `course.yaml`), kept apart from the B8.3 CK dataset. Each error reported with its code and location exactly as `libs/contracts` returns it |
| #87 submission-format cases | Same codes as `libs/contracts` returns for the same package |
| Same package through the page and through `libs/contracts` directly | Identical errors (no Studio-side rule logic) |
| Zip slip, absolute path, symlink, zip bomb, too many entries, wrong type | Rejected with the messages above; nothing written outside the temporary folder |
| Temporary folder after success, after error, after timeout | Removed |
| Option B: `POST /api/validations` | Without session 401; without CSRF token 403; Learner launch refused; upload over a limit refused before anything is stored; valid upload returns a random id without validating in the request |
| Option B: worker | Produces the same payload as Option A for the same zip; the stored zip is deleted after processing, also after a failure; migration up/down/up |
| Option B: intake closed (`STUDIO_VALIDATE_INTAKE_ENABLED=false`) | `POST /api/validations` answers 503 with the plain message and creates no row and no stored zip; `GET` of an existing id still answers as before |
| Option B: `GET /api/validations/{id}` by its owner | Status while queued or running; the result payload when done |
| Option B: `GET` by another Mentor (different `sub`, same context) | 404, same message as for an unknown id |
| Option B: `GET` by the same user from another LTI context, or another `iss` | 404 |
| Option B: `GET` by an Administrator who did not start it | 404 (no wider Administrator access, §6.1) |
| Option B: `GET` without session; unknown id; malformed id | 401; 404; 404 |
| Logs | No `name`, `email`, package file names or contents |
| Playwright, three screen profiles | No horizontal scroll; keyboard path through upload and result |

**Registering the slice on the lab (administrator; Moodle's own settings only, C-01, C-02).**

1. Site administration → Plugins → Activity modules → External tool → Manage tools → configure a tool manually: name `LearnOps Studio`; LTI 1.3; tool URL, initiate login URL and redirection URI on the `tools` VM over HTTPS; public key type "Keyset URL" pointing at the Studio JWKS route; default launch container "New window". Menu names to be checked on 5.3 before they go into the README.
2. Copy the platform details Moodle shows for the tool (issuer, client ID, deployment ID, platform key and auth URLs) into the environment of the `tools` VM. Never into the repository (C-06).
3. In the demo course: add the tool as an activity; ID number `demo-d5` (EXT-06).
4. Check as the test teacher (page opens) and the test student (refused).
5. **Undo:** delete the activity and the tool registration in Moodle; nothing else in Moodle needs cleaning, because the slice writes nothing to Moodle. What Studio's storage needs depends on the option chosen under §12 item 36 (§6.1):
   - **Option A:** stop the Studio service. Nothing to clean: the request stores nothing, and its temporary folder is removed when the request ends.
   - **Option B:** the slice stores data, so the undo removes it. The order matters: nothing is deleted while a request or job can still create or read it.
     1. **Close intake at Studio.** Set `STUDIO_VALIDATE_INTAKE_ENABLED=false` (§6 configuration) and restart the Studio web service. The restart lets requests already in flight finish (graceful shutdown); after it, `POST /api/validations` answers 503 with a plain message and stores nothing. Deleting the Moodle activity and registration (above) is still done, but it is not the barrier: an LTI session issued earlier stays valid until it expires (B3 §6).
     2. **Drain the queue.** Let the worker finish or fail every queued job; it deletes each stored zip after processing, also after a failure (§6.1 test "Option B: worker").
     3. **Verify that nothing is running** before any destructive step: a query on `studio.validation` returns no row in state `queued` or `running`, and the web-service log shows no accepted `POST /api/validations` after the restart in step 1. If either check fails, wait and check again; do not go on.
     4. **Stop the worker**, then **stop the Studio web service**. From here no process can read or write the table or the upload folder.
     5. **Delete stored data:** any zip still in the upload folder (SEC-05, outside any web root), then the validation rows and their results.
     6. **Only if the teardown removes the feature:** roll back the `studio.validation` migration (OPS-07), which drops the table.

     After the undo no row, result or zip is kept. While the slice stays in use, rows and results are kept only for the limited retention period (§12 item 16, Needs guide) and the stored zip only until the worker has processed it; the undo does not wait for that period.

**Moodle 4.5.** Out of scope (decision 0017): a slice counts as done when it is verified on 5.3.

## 7. Key decisions and alternatives

| Decision | Alternatives considered | Why this one | Record |
|---|---|---|---|
| Library first: one `studio` library used by the web service, worker and CLI | Separate logic per entry point | Rule "never copy code"; one behaviour for web and CLI; tests cover it once | Decision record to be written in `docs/decisions/` when this document is approved (number assigned then) |
| Build runs in a worker, request handler only enqueues | Build inside the request | PRD OPS-10 forbids heavy work in a request; UI-04 wants progress | Decision record to be written when this document is approved |
| Job queue = PostgreSQL rows claimed by the worker (decided by owner and peer, §12 item 12) | Redis or another broker; Celery | The stack is fixed (A10); no new service or technology | Decision record to be written when this document is approved |
| Validation delegates to the checker rule library | Re-implementing rules in Studio | `modules/studio/CLAUDE.md` rule 5 forbids it; avoids drift | No separate record: follows a PRD or CLAUDE.md rule |
| Generate only the Moodle 5.3 backup format | Version-specific outputs for 4.5 and 5.3 | Decision 0017 and the guide's answer of 14 December (§12 item 2); rule 3 in `modules/studio/CLAUDE.md`; must restore on 5.3 (C-03) | Decision 0017 |
| Package of record = stored package versions in Studio, with zip import/export for Git (Open) | Git as the store | FR-S-02 and A15 describe zip exchange; Studio is a loading tool, Moodle is the master after first run | Decision record to be written when this document is approved |
| Preview = server-side Markdown render with neutral styling | Embedding Moodle or a headless Moodle render | FR-S-05 says "approximately"; embedding Moodle would add a route C-02 does not list | Decision record to be written when this document is approved |
| Reverse import supports only the activity types Studio generates (page, assign, url, label; h5pactivity is listed as skipped until Release 5, §12 item 28) and reports the rest | Best-effort import of everything | Round-trip rule (module rule 8) is only provable for supported types | Decision record to be written when this document is approved |
| Two-layer protection for `sections-only`: refuse at validation, assert again on the generated tree (no protected idnumber or section, no completion criteria, no badge) | Validation only | Module rule 2 treats any attempt as an error; cheap second check | No separate record: follows a PRD or CLAUDE.md rule |

## 8. Libraries and licences

**How these were checked (2026-10-25).** Versions and licences below come from the package registries' own metadata (PyPI JSON for Python packages, the npm registry for JavaScript packages), read on that date. The "Pinned version" is the latest release listed there; it is a **proposed pin**, to be written into the lock file in the first pull request that adds each library. Licence text in the packages themselves, transitive dependencies, vulnerability scans (SEC-08) and compatibility with Python 3.12 were **not** checked. For the Python packages whose metadata loaded, the minimum Python version listed is at most 3.11, which does not prove they work on 3.12. For Pydantic and lxml the Python requirement could not be read. Anything marked **Verify** is still unconfirmed. None of these libraries has been added to the repository. **When one is added** (root `CLAUDE.md` rule 10): runtime libraries go in the root `requirements.txt` (not on `main` yet; the first Studio PR that needs one creates it), development and CI tools in `requirements-dev.txt`, one pinned version each with its licence as a comment. That PR re-reads the version, the licence file, the transitive dependencies and Python 3.12 support on that day, and runs the dependency scan (SEC-08); the versions in this table may be out of date by then.

| Library | Pinned version (proposed) | Licence (registry metadata) | Why needed | Alternative |
|---|---|---|---|---|
| FastAPI | 0.162.0 | MIT | Web framework (fixed by A10) | none (stack fixed) |
| uvicorn | 0.54.0 | BSD-3-Clause | ASGI server to run FastAPI. **Verify** this is the intended server | other ASGI servers (not checked) |
| python-multipart | 0.0.32 | Apache-2.0 (also PyPI classifier) | File and form uploads in FastAPI (FR-S-02, FR-S-08). **Verify** it is required by the pinned FastAPI | none |
| Pydantic | 2.14.1 | MIT | Models for contracts and API payloads (root rule) | none |
| PyYAML | 6.0.3 | MIT | Read and write `course.yaml`. Comment preservation is not needed (**Proposal**) | ruamel.yaml (licence not checked) |
| markdown-it-py | 4.2.0 | MIT (PyPI classifier only; the licence field is empty. **Verify** from the licence file) | Render Markdown bodies for preview and for Moodle | Python-Markdown (not checked) |
| nh3 | 0.3.7 | MIT | Sanitise rendered HTML before preview and before writing into the backup | bleach (not checked) |
| lxml | 6.1.3 | BSD-3-Clause | Read and write backup XML. Must be configured not to resolve external entities or DTDs on untrusted `.mbz` content (**Verify** the exact settings at implementation) | standard-library `xml.etree` (no new dependency; weaker protection against hostile XML) |
| psycopg | 3.3.6 | **LGPL-3.0-only**: allowed by C-11 only as an unmodified library | PostgreSQL driver | asyncpg 0.32.0, Apache-2.0 (no LGPL question). Choice is §12 item 32 |
| `libs/db_migrate` (our own, #303) | n/a | Apache-2.0 (this repository) | Reversible plain-SQL migrations (OPS-07), shared by all modules; replaces the earlier Alembic and SQLAlchemy proposal | Alembic with SQLAlchemy (MIT) |
| jsonschema | 4.26.0 | MIT | Validate against the B1 schema if `libs/contracts` does not provide it | `libs/contracts` validators first |
| boto3 | 1.43.118 | Apache-2.0 | `s3` storage backend only (§3). Release 2 runs only `local` (§12 item 29), but `libs/media_storage` imports it, so the image installs it from the root `requirements.txt` anyway | none; `local` backend needs no library |
| React | 19.3.1 | MIT | Static front end (fixed by A10) | none |
| TypeScript | 7.0.2 | Apache-2.0 | Front-end language (fixed by A10) | none |
| Vite | 8.3.5 | MIT | Build tool for the React static build. A10 names React + TypeScript but no build tool, so this is a **Proposal** (§12 item 31) | other bundlers (not checked) |
| Markdown editor component | none chosen | n/a | FR-S-01 "Markdown editor for bodies". Proposal: a plain text area with the preview tab (§12 item 31), so no new dependency | an editor library, if the guide requires one |
| ESLint | 10.13.0 | MIT | TypeScript lint (root rule 6) | none |
| Prettier | 3.9.10 | MIT | TypeScript format (root rule 6) | none |
| ruff | 0.17.2 | MIT | Python lint and format (root rule 6) | none |
| mypy | 2.4.0 | MIT | `mypy --strict` on `libs/` (root rule 6); not required inside the module | none |
| pytest | 9.1.1 | MIT | Python tests (root rule 6) | none |
| Playwright (Python) | 1.64.1 | Apache-2.0 | Browser tests (fixed by A10) | none |

Use `libs/` implementations before adding anything here (for example LTI, contract validation).

**Release 5 (§15), Proposal:** `libs/h5p` is our own code (Apache-2.0) and is planned with the Python standard library only (`zipfile`, `json`), so it adds no dependency. **Not verified:** that this is enough. A preview player is not added until its licence is checked against C-11 (question A3).

## 9. Security and privacy

| ID | Applies? | How it is met |
|---|---|---|
| SEC-01 LTI launch validation | Yes | Entirely through `libs/lti`; Studio implements none of it. |
| SEC-02 Authorisation per request | Yes | Middleware reads role and context from the server-side session, which `libs/lti` binds to (`iss`, `sub`, context id) and expires after 2 h idle (B3 §6); every route checks it against `shared.course_link`, keyed by `iss` plus context id (FR-S-10; B3 §7). A request for another course context is refused for a mentor (B3 §8). |
| SEC-03 Service-account token | Open | Studio's own features need no Moodle token in R2. The course lookup of B3 is done by `libs/lti` through `libs/moodle_ws` (§12 item 27), so Studio's own code calls no B4 function. The lookup does use the service-account token; which process holds it follows from where `libs/lti` runs and is not settled here. This document changes no contract. |
| SEC-04 Sandbox | No | Studio runs no learner code. |
| SEC-05 Uploads | Yes | Zip package and `.mbz` uploads: size limit; type checked by content (zip structure), not only extension; stored outside any web root; unzip with path-traversal protection (reject entries outside the target folder) and limits on total unzipped size and file count (zip-bomb protection). The virus-free assumption is documented in the README. |
| SEC-06 Personal data | Yes | Only LTI `iss` and `sub` stored for authorship (Proposal). Test data only (C-07). |
| SEC-07 Data to hosted AI | R5 only | R2 sends nothing to an AI provider. R5 will be documented here before coding. |
| SEC-08 Dependency scan | Yes | CI scan; no critical vulnerabilities at release. |
| SEC-09 CSRF and cookies | Yes | CSRF protection on state-changing routes; secure, same-site session cookies (via `libs/lti`/framework). |

Other handling:
- **Markdown/HTML:** preview and Moodle description HTML are sanitised; scripts and event handlers are removed. Mentors are trusted, but packages can be imported from elsewhere.
- **Secrets and logs:** structured JSON logs with request id, `sub`, course and action; no secrets, tokens or file contents (OPS-04).
- **Learner role:** refused (EXT-07).
- **Test data only:** no real learner data or course content is used in tests or examples.

**For `docs/data-map.md` (to be added when implemented):**

| Data item | Stored where | Sent to | Kept for | Why |
|---|---|---|---|---|
| Package versions (course text, structure) | `studio.package_version` + storage root | nowhere in R2 | Open (retention not specified by the PRD) | Version history, FR-S-09 |
| Generated `.mbz` | storage root, `studio.build.mbz_path` | downloaded by mentor/admin | Open | Download of any previous version, FR-S-09 |
| Author LTI `iss` and `sub` | `studio.package_version`, `studio.build`, `shared.audit_log` | nowhere | Open | Audit, OPS-06 |

## 10. Error handling

Messages say what happened and what to do next (UI-05). All strings live in one place in the module (UI-07, root rule 6). Examples are taken from PRD §C1.8.

| Situation | Behaviour | Example / recovery |
|---|---|---|
| Validation **error** | Blocks building; names the item and rule | "Week 3 task: marking table points add up to 8; the task is worth 10." Fix the table or the points. |
| Validation **warning** | Allows building; shown per item | Mentor decides whether to fix. |
| Protected `idnumber` in a package | Rejected in both modes with a clear message (B1.4, module rule 2) | Remove or rename the item; protected items belong to the template course. |
| Build failure | Shows which element failed; keeps the previous good version (C1.8) | Fix the item and rebuild. |
| Build generated but restore failed in the harness | The build is a **failed build** (module rule 1): shown as failed with the harness message for each Moodle version; never the "last good version" (§5) | Fix the package and rebuild; the administrator sends the harness message if it is unclear. |
| Restore problem reported by the harness | Linked to the build (C1.8) | Mentor/admin sees the harness message on the build page. |
| Unparseable `.mbz` in reverse import | Clear message naming the file and element | Re-export from Moodle or send the file to the administrator. |
| Unsupported item in `.mbz` | Reported in the import result and left out of the package (Open) | Add it in Moodle after restore, or ask the guide whether the type should be supported. |
| Unauthorised access | 403 with a plain message | Launch Studio from the correct course. |
| Learner launch | Refused: "not available in this version" (EXT-07) | Use Moodle. |
| Session expired (2 h idle, B3) | Message to relaunch from Moodle | Unsaved edits: Proposal, keep an autosaved draft so work is not lost (Open). |
| Database or storage unavailable | Saves and builds fail with "try again later"; no partial write; build stays `queued`/`failed` with a reason | Retry; the previous version stays intact. |
| Checker rule library unavailable or erroring | **Proposal:** validation reports "checks could not run" (never "no errors"); build is blocked | Retry; report to the administrator. |
| Moodle unavailable | A new LTI launch (and any course-binding lookup) fails. A user whose Studio session is still valid (2 h idle, B3) can keep working; otherwise they must relaunch from Moodle. Nothing in Studio calls Moodle after launch. | Relaunch from Moodle when it is back. |
| BigBlueButton / model provider | Not used in R2. In R5, provider failure shows "draft unavailable" and never a partial item (B5.2: one retry, then a clear error) | Edit manually. |

## 11. Test plan

| Level | What is tested | Test data | Requirement IDs |
|---|---|---|---|
| Unit | Package read/write; `idnumber`/slug handling; calls into the shared rule library (not the rules themselves); marking-table render and parse (including bad sums); unlock-rule conversion to Moodle availability JSON; backup XML writers; protected-item refusal; generated backup contains no completion criteria or badge; reverse-import parsers; role/context checks; a reorder changes only list positions (every `idnumber`, slug, title and body unchanged), a week cannot be moved to the protected section's number, and a reorder is never fixed silently; a reorder that breaks the week structure or the unlock chain (B1.2 rules 1 and 2) is reported; the build state rule (`generated` is not success; `restore_state = failed` makes a failed build that never becomes the last good version) | Small fixtures made for tests; B8.2 | FR-S-01…11 |
| Contract | `course.yaml` examples and generated/imported packages validate against the B1 schema; invalid data is rejected with a clear error | `contracts/examples/`, B8.2 | FR-S-02, FR-S-03, FR-S-08 |
| Integration (harness) | build (full) → restore on fresh 5.3 → checker; sections-only merge into B8.1 → protected items unchanged; full round trip (module rule 8): package → `.mbz` → restore on Moodle → Moodle backup of the restored course → package → checker diff shows no structural differences; worker run with `STUDIO_STORAGE_BACKEND` set for a separate-host setup, if the guide approves the `s3` backend (§12 item 29); a build that fails restore ends with `restore_state = failed`, is shown as failed and does not replace the last good build (module rule 1) | B8.1, B8.2 | FR-S-06, 07, 08, 09 |
| End-to-end | Mentor flows in a browser: edit, reorder by drag and by keyboard (move up / move down), see validation error, preview, build, download; wrong-role and wrong-course access denied; phone / laptop / half-width profiles | B8.2, fixed test accounts from Module 2 | FR-S-01, 03, 05, 09, 10 |
| CLI | `validate`, `build`, `import-mbz` with `--dry-run` (nothing written), `--check`, exit codes 0/1/2, documented undo | B8.2 | FR-S-11 |
| Migration | up/down/up on an empty database | none | OPS-07 |

**Acceptance criteria (PRD §C1.7) and how each is shown:**

| Criterion | Demonstration |
|---|---|
| B8.2 → `.mbz` (full) → restored on fresh 5.3 → checker reports 0 errors | Harness run (Module 2's harness, Studio's build step) on the 5.3 lab site; report attached to the release |
| Sections-only restored by merge into B8.1: protected items unchanged | Harness compares idnumbers, count, badge and completion criteria before and after restore |
| A package with a protected idnumber is rejected with a clear message | Unit and CLI test with a package containing `final-project` in each mode |
| Reverse import → package → rebuild gives an equivalent course (checker diff: no differences) | Harness round-trip using the checker diff (FR-C-05) |
| Mentor time for loading B8.2 ≤ 15 min | Timed, recorded session (below) |
| *(Stretch)* practice review ≤ 5 min; practice restores ungraded | R5 only |

**Metrics (PRD §C1.9) and measurement (PRD E3: from logs or recorded sessions, never estimates):**

| Metric | Method | Data | Who measures |
|---|---|---|---|
| Time to load a course (target ≤ 15 min) | Timed session from finished text (B8.2) to restored course. Start is the first import or edit in Studio, end is the successful restore on the lab site; both times from logs plus a screen recording. Record data set, method, date and the person measured (PRD E3). Steps by the administrator (the restore) are included. | B8.2 on lab Moodle 5.3 | Open: the PRD does not name who measures (§12 item 19). Proposal: the owner runs it, the peer reviewer observes, the guide may repeat it. |
| Validation errors caught before build | Count of errors reported at save/build vs errors found by the checker after restore | B8.2 plus planted-error variants (B8.3) | Owner |
| Restore success rate per Moodle version | Share of builds that restore cleanly on each version (harness) | harness runs | Harness report |

Page load (UI-06): Playwright end-to-end tests record load time of the editor, preview and build pages on the lab network and fail above 2 s (builds excluded).

Traceability: every requirement above is added to `docs/traceability.md` in the pull request that implements it (PRD E4).

## 12. Risks and open questions

Items marked **Needs guide** need the guide's decision. "Needs the lab" refers to PRD Appendix C items that require the lab Moodle sites.

**Note on "Decided by owner and peer" (recorded 7 December 2026).** The guide's rule of 1 December ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7310429712)) leaves these questions to the module owner and the peer reviewer, and the guide reviews them at the release gate. Student 1 and Student 2 agreed them in discussion; the peer's approval of the pull request that added this note is the written record.

**Which decisions are needed when (Proposal), so this document can be approved with later items still open:**
- **Before any Release 2 feature code** (they shape the data model, the worker or the validation path): items 10 (where the checker rule library lives), 12 (queue mechanism), 25 (`full` mode and protected completion criteria and badge), 27 (course binding), 36 (OPS-10 for validation), 40 (harness restore result).
- **Before the §6.1 slice only:** items 35, 36, 38, 39.
- **Before the pull request that needs them** (§13 shows which): items 13, 14, 16, 17, 18, 19, 20, 21, 26, 28, 29, 30, 31, 32, 33, 41.
- **Before Release 5:** item 23 (item 7 is closed by decision 0012).
- **Lab results, not decisions:** items 1 to 6 and 8 (Appendix C), recorded in `docs/decisions/` (§13 row 4).
- **Owner tasks or agreements with other module owners, not guide decisions:** items 9, 11, 15, 22, 24, 34, 37.

| # | Risk or question | Needs the lab? | Plan or owner |
|---|---|---|---|
| 1 | **Undocumented Moodle backup format changes** between Moodle versions (PRD App-D). | Yes | **Closed by decision 0017** (Moodle 5.3 only; the guide's answer of 14 December, §12 item 2): the generator writes the 5.3 format and every build is restored on 5.3 (E2). Owner, with Module 2's harness. |
| 2 | The exact backup XML elements needed for page, assign, url, label with completion, availability, grade items and marking workflow are not in the repository. | Yes | **Closed.** The 5.3 format is read (decision 0028, 2026-12-12). The guide answered on 14 December ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7695389300)) that the generator writes the 5.3 format and that there is no 4.5 half (decision 0017); rule 3 in `modules/studio/CLAUDE.md` is changed to match. Owner. |
| 3 | **App-C #2:** does Restore merge a sections-only backup into a template course without touching protected items? Design of FR-S-07 depends on it. | Yes | **Closed: yes, on Moodle 5.3** (decision 0009, "Results (App-C item 2)", 2026-11-24): the merge added only the new sections and activities, and the four protected items were unchanged. The sections-only file must leave out section 0, or the merge adds a second `Announcements` forum (finding 1). |
| 4 | **App-C #3:** restore route for the harness (admin CLI vs browser automation). Affects the "restored automatically in CI or the harness" requirement (PRD §C1.5). | Yes | Not a Release 0 item: PRD App-C verifies it "in the first release that relies on it" (the harness). Verify with Module 2 then; the browser restore used for B8.1 (runbook step 9.1) does not decide it. |
| 5 | **App-C #10:** which roles hold backup and restore by default. Affects what the mentor can do with the `.mbz` and with reverse import (a mentor may need a backup made by an admin). | Yes | **Answered by the guide** (#256, 2026-11-27): on Moodle 5.3 the editing teacher and manager roles hold `moodle/backup:backupcourse`, `moodle/restore:restorecourse` and `moodle/restore:restoreactivity` by default. "Restores remain administrator-only" is LearnOps's workflow rule, not a Moodle default, and Moodle's roles are not changed. The first release that relies on it (FR-C-09; for Studio, Release 2 reverse import) checks it. |
| 6 | **App-C #5:** exact H5P content-type versions on both Moodle versions (R5 only). | Yes | **Recorded** in decision 0008 (lab check, 2026-11-11): the five B7 content types are installed and runnable at the same versions. Revisit before R5. |
| 7 | **App-C #9:** Moodle 5.3's own AI features may overlap with FR-S-12 (R5). | Yes | **Closed** by decision 0012 (guide, 2026-11-26): no scope change. Studio's only AI feature is FR-S-12, which is not Moodle's editor "Generate AI content". |
| 8 | **App-C #1 and #6:** B4 function check and LTI library choice. Studio uses LTI; B4 only if course binding needs it. | Yes (#1) | **Recorded:** #6 in decision 0001 (no LTI library; PyJWT-based validation in `libs/lti`) and #1 in decision 0019 (the B4 checks on Moodle 5.3, accepted by the guide on 2026-11-26). |
| 9 | **Dependency on Release 0/1 deliverables:** the B1 schema and the `libs/contracts` validators are on `main` (course, folder and body-file rules; B1.3 and B1.5 formats from #87), but B1 is not frozen until the Release 0 gate, and the checker rule library (Module 2, Release 1) does not exist yet. The full FR-S-03 cannot be built or tested without it. | No | Track as blockers in §13; do not start feature code until they exist. |
| 10 | Where does the shared rule library live and what is its API? `modules/studio/CLAUDE.md` says "`libs/`/`modules/checker`". | No | **Decided by owner and peer** (§12 note). A new shared library, `libs/course_rules`, owned by Module 2, with `run_rules(model)` taking a B2 course model. Not built yet: the rules are in `modules/checker/checker/rules` today, and the move is Module 2's work. The B1 package rules stay in `libs/contracts` (including `libs/contracts/course_rules.py`); the new library takes the checker rules. **Confirmed on #112, 10 December** ([guide's answer](https://github.com/narenccode/learnops/issues/112#issuecomment-7592249317) and Module 2's reply): Studio does not import `modules/checker`. The interface is `run_rules(model, reference=None, protected_idnumbers=())` on a B2 course model, returning the rule results. Module 2 moves the rules after #339 and #340 merge, by 23 December; until then a thin `run_rules` wrapper in `libs/course_rules` is acceptable if Studio needs it earlier. |
| 11 | Who validates B1.3 `Check` values (allowed values are defined in PRD §C3.5; unknown names are CK-09)? Studio should not re-implement that rule. | No | **Decided by owner and peer** (§12 note). Unknown `Check` names fail validation (PRD C3.5). The one parser is in `libs/contracts/marking_table.py`; no module writes a second one. Still open: who connects it to `validate_package` (Proposal: Student 2, with CK-09). |
| 12 | Job queue mechanism (PostgreSQL rows vs a broker). | No | **Decided by owner and peer** (§12 note). PostgreSQL rows, claimed with `FOR UPDATE SKIP LOCKED`, with a lease and a heartbeat so that a stopped worker's job can be taken again. Each module has its own job table. No broker. |
| 13 | The value of `protected_section` (B1.4 says configurable but gives no default), and how a section number "collides". | No | For the B8.1 template the guide confirmed section 3 (PR #61, answer A2, 2026-11-16), and B8.2 uses sections 4 to 7. B1.4 still gives no default, so Studio reads it from `STUDIO_PROTECTED_SECTION` and never hard-codes 3. How a collision is reported: confirm with the guide. Built (FR-S-07) as: a `sections-only` build refuses a listed section with that number, by name, and refuses to run when the setting is empty; `full` mode does not use it. For the guide to confirm or change. |
| 14 | Reverse import of items Studio does not generate (quizzes, workshops, question banks): report-and-skip vs refuse. PRD is silent. | No | **Needs guide**. |
| 15 | Round-trip equivalence (module rule 8) depends on the checker diff (FR-C-05) covering all fields Studio writes. | No | Agree the compared fields with Module 2. |
| 16 | Retention of package versions and `.mbz` files; PRD gives none for Studio. | No | **Needs guide** (also needed for the data map). |
| 17 | Session expiry could lose unsaved edits (B3: 2 h idle). | No | Proposal: autosave drafts. Confirm. |
| 18 | Preview accuracy: "approximately" is not measurable. | No | Define a checklist of what the preview must show (headings, links, marking table). Confirm. **Proposed with the first preview route (not confirmed yet):** the preview shows, per activity, the title, the headings, lists, links, images and tables of the body, and for an assignment the marking table with its points; it lists what the cleaning removed and every marking-table problem; it does not show Moodle's own page chrome, completion state, dates or theme. |
| 19 | Who measures the 15-minute target and with which mentor? | No | **Needs guide**. |
| 20 | CLI "documented undo" form (§6 is a Proposal). | No | **Needs guide**. |
| 21 | Package of record: Studio's database vs Git (A15 says Moodle becomes master after the first run). | No | Confirm with the guide. |
| 22 | Library versions and licences in §8 come from registry metadata only (read 2026-10-25). Not checked: licence files, transitive dependencies, vulnerability scan, Python 3.12 compatibility (Pydantic and lxml requirements could not be read), and the **Verify** items in §8. | No | Re-check each library, and run the dependency scan (SEC-08), in the PR that adds it. |
| 23 | FR-S-12 detail (H5P player for preview, content types) is intentionally not designed now. | Partly | Separate addendum before R5, after the guide's go. **Addendum in §15, approved by the guide on 30 December 2026.** |
| 24 | Contract concern: none proposed. If B1 needs a field (for example, an "unsupported item" marker), it goes through `/contract-change`, not this document. | No | Owner, only if needed. |
| 25 | **Protected completion criteria and badge in `full` mode.** B1.4 and root rule 8 say they are never generated, yet `full` mode is meant to produce a whole test course. Does a `full` build simply omit completion criteria and badge, or is something else intended? Sections-only is clear: none are written. | No | **Decided by owner and peer** (§12 note). A `full` build omits the course completion criteria, the badge and the protected activities. **Confirmed on #112, 10 December** ([guide's answer](https://github.com/narenccode/learnops/issues/112#issuecomment-7592249317)). On a `full` build Studio passes no reference model: CK-07 then says "not checked" when no protected item is present, and CK-08 does not report the omitted completion or badge (Module 2, describing #339, not merged yet). With a reference model CK-07 would report the missing protected items. |
| 26 | **B1.2 rules 1–2** (one guide Page and one task Assignment per week; week N unlocks when week N−1's task is submitted) have no rule in the checker catalogue CK-01…CK-13. Which module implements them, so that Studio does not re-implement rules (module rule 5)? | No | **Decided by owner and peer** (§12 note). Rules 1 and 2 belong in the B1 validator in `libs/contracts`, so Studio does not re-implement them. Both are built there: rule 2 (`check_unlock_rules`) and rule 1 (`check_week_structure`, written by Student 1 as agreed with Student 2). |
| 27 | **Course binding:** B3 maps the LTI context to the Moodle course via web services (B4) and stores it in `shared.course_link`. Which component performs this: `libs/lti`, `libs/moodle_ws`, or Studio? Affects SEC-03 (§9). | No | **Decided by owner and peer, agreed by Student 3** (B4 owner, 8 December 2026; Student 3's approval of the pull request that records this is the written record). `libs/lti` looks the course up and writes `shared.course_link`. (1) The lookup is `core_course_get_courses_by_field` with `field` = `id` and `value` = the context id, sent through `libs/moodle_ws` with the client for the `site_id` that the platform registration binds to the verified `iss`; it runs only after a verified launch, never for an unverified `iss` (B3 §7.1). (2) If it fails, the launch is refused and no row is written: when no course matches (missing, or hidden from the service account) the mentor is told to check that the course exists and to ask the administrator to give the service account access; when Moodle cannot be reached or the answer is not what B4 expects, to try again later and then tell the administrator. (3) On success `libs/lti` is the only writer: one row with the decision 0015 columns, with `created_at` = `last_verified_at`; modules only read the table. (4) If Moodle later cannot show a stored course, the row is kept, `last_verified_at` is left as it is and every module treats the course as unavailable; nothing deletes the row (Studio's `ON DELETE RESTRICT` relies on that). Not built yet. |
| 28 | **h5pactivity timing:** PRD §C1.5 lists `h5pactivity` among the backup types but practice is R5 (FR-S-12). Is `h5pactivity` generation and reverse import part of R2 or R5? | No | **Guide's answer of 10 December** ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7592249317)): R5. Release 2 does not generate `h5pactivity`, and the PRD text is not changed. It is a known limitation of Release 2 and goes into the Release 2 notes. A build that finds an `h5p` activity fails with an error that names the item (for example "h5p activity `<idnumber>` is not supported until Release 5") and keeps the previous good version (C1.8). B1 and the validator still accept `type: h5p` and stay as they are. Reverse import lists such activities as skipped. Release 5 adds both directions. |
| 29 | **Separate-host workers and storage (OPS-10, EXT-04):** the design shares only the database and a storage adapter (`local` folder or S3-compatible bucket) between web service and worker (§3). Does Release 2 need the `s3` backend (and boto3), or is `local` with a shared mount enough? Until decided, cross-host operation is not claimed. | Partly (needs a second host to test) | **Guide's answer of 10 December** ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7592249317)): `local` with a shared mount is enough for Release 2, and the `s3` backend (and boto3) is not part of it. Cross-host operation is not claimed: OPS-10 says "can be deployed", and one `tools` host meets it. **Change:** Studio and Video use one shared storage adapter in `libs/` (root `CLAUDE.md`; FR-V-12 needs it too); its interface is agreed with Module 4, so that each module does not write its own. `s3` stays a configuration change for later. A second host, a shared mount between hosts or a bucket is lab infrastructure, asked for in the weekly check-in when needed. |
| 30 | **Upload limits:** the PRD gives no size limits for packages or `.mbz` files. The defaults in §6 (50 MB upload, 200 MB unzipped, 5000 entries) are my proposal. What sizes do real course backups reach? | Partly (size of a restored B8.1/B8.2 backup) | **Decided by owner and peer** (§12 note): 50 MB uploaded zip, 200 MB unzipped and 5000 entries, for text packages, all settings (`STUDIO_MAX_UPLOAD_MB`, `STUDIO_MAX_UNZIPPED_MB`, `STUDIO_MAX_ZIP_ENTRIES`). Agreed by Student 2 on [#432](https://github.com/narenccode/learnops/pull/432#issuecomment-7780090713) after the guide saw nothing against them ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7770085378), 16 December 2026). Real course backups were not measured: a larger course needs the settings raised, not code. |
| 31 | **Front-end tooling:** Vite as the build tool (A10 names none) and a plain text area plus preview as the "Markdown editor" (FR-S-01). Acceptable, or must an editor library be used? | No | **Guide's answer of 14 December** ([#112](https://github.com/narenccode/learnops/issues/112#issuecomment-7695389300)): Vite is approved as the build tool for the React + TypeScript static front-ends (PRD A10), for Studio and the checker alike: MIT licence, a build-time tool only, versions pinned in a committed lock file, and a JavaScript licence check added to CI in the pull request that adds the first front-end. The plain text area with a preview is accepted as the "Markdown editor" (FR-S-01); no editor library. |
| 32 | **Database driver licence:** psycopg is LGPL-3.0-only (allowed as an unmodified library); asyncpg is Apache-2.0. Which one? | No | **Decided by owner and peer** (§12 note). psycopg, used unmodified (C-11), as in the shared migration runner (#303, [decision 0024](../decisions/0024-shared-migrations-layout-and-driver.md)). |
| 33 | **`shared.course_link` columns:** `studio.package` refers to it (§5). **Key decided:** `iss` plus context id (PRD B3; B3 §7, #83). The columns are owned by B4 (Student 3) and recorded in decision 0015. | No | **Closed.** Studio confirmed the 0015 columns on #209, with `ON DELETE RESTRICT` for `course_link_id` (§5). The §5 migration (§13 row 5) runs after the shared migration that creates the table. Who writes the row is still item 27. |
| 34 | **Backup and restore procedure (OPS-08)** for the `studio` schema and the package/`.mbz` storage is described only in outline (§5). | No | Write it in the module README with the first storage PR. |
| 35 | **Pulling the validation slice (§6.1) forward from Release 2.** PRD §D1 already allows "Work on later releases may start in parallel"; root `CLAUDE.md` §1 still asks for the guide's word for work outside the current release, and §6a asks for this document to be `Approved`. The decision needed is about this slice only, not the principle. | No | **Needs guide.** |
| 36 | **OPS-10 for validation: the §6.1 slice and validation on every save (FR-S-03).** Both validate one size-limited package. Option A (in the request, child process, time limit) does not meet OPS-10 as written; it is possible only if the guide rules that validating one size-limited package is not "heavy work". Option B (queued for the Studio worker) meets OPS-10 but needs a `studio.validation` table (or a validation state on the package version for FR-S-03), the queue mechanism (item 12) and the worker first; the editor then shows "validating…" and the result when ready (UI-04). The same answer applies to both, so the design has one rule for validation. | No | **Decided by owner and peer** (§12 note). Option B: validation is queued for the Studio worker, for the §6.1 slice and for validation on save. |
| 37 | **B3 session key.** **Closed:** #83 merged, and PRD B3 and B3 §6 bind the session to (`iss`, `sub`, context id). §4, §5 (stored identities `author_iss`/`author_sub`, `requested_by_iss`/`requested_by_sub`), §6.1 and §9 SEC-02, SEC-06 and the data map now use it. | No | Done. |
| 38 | **Front-end for a one-page slice.** The fixed stack says React + TypeScript static build (A10), which brings the Vite question (§12 item 31) forward. | No | **Needs guide** together with item 31. |
| 39 | **Administrator access to queued validations (Option B).** Proposal in §6.1: owner-only in the same LTI context, with no wider Administrator access, because the slice stores no course data. Does the guide want Administrators to read every validation instead, in line with FR-S-10's approach for stored packages? | No | **Needs guide.** Raised by the peer reviewer on PR #123. |
| 40 | **How the harness reports a restore result to Studio** (module rule 1, §5 `restore_state`). The harness is Module 2's code. **Proposal (Module 2 owner's preference, review of #127):** the harness writes one JSON report per Moodle version (build id, Moodle version, outcome, message), and Studio records it through its own CLI command or API route. No `shared` table is needed, and the harness stays free of Studio's database. Still open: whether the lab harness can restore every mentor build (PRD §C1.5 says every build is restored), and if not, how long a build may stay `pending` (§5). | Partly (a real restore run) | **Decided by owner and peer** (§12 note). The harness writes one JSON report per build and Moodle version, and Studio records it through its own command. No `shared` table. A build may stay shown as "not yet tested" until the lab is available (guide, 4 December: owner and peer decide; a known limitation at the Release 2 gate). |
| 41 | **Reordering weeks in the outline** (§2 "Reordering in the outline"): do section `number`s follow the new order, may an activity move to another week, and may the editor rewrite `unlock.after` (only after the mentor confirms)? **Depends on item 26:** a reorder is checked against B1.2 rules 1 and 2. | No | **Needs guide.** Proposal in §2. |
| 42 | **May a mentor download a build whose restore the harness failed (§5)?** Option A (the §5 Proposal): yes, for diagnosis, named as failed, so the mentor can look inside it. Option B (what the build routes do now): no, 409 `restore_failed` with the harness's message, so that nobody restores a file the harness rejected; the file is still in storage for the administrator. Review of #471 (peer reviewer) supports B. The design text and the code must agree once decided. | No | **Decided by the guide on 19 December 2026** ([issue 112](https://github.com/narenccode/learnops/issues/112#issuecomment-7865715899)): option B. Mentor downloads are refused when the restore failed (409 `restore_failed`); the failed build is kept for diagnosis by an authorised administrator. The build routes already do this. |

## 13. Work breakdown

One requirement (or one tightly related group) per pull request. Feature work starts only when this document says `Status: Approved`. Items marked "Release 0" are foundation work the PRD places in Release 0, and may start earlier.

| Order | Pull request | Requirements | Depends on | Notes |
|---|---|---|---|---|
| 1 | Studio module skeleton: package layout, config loading, `/health`, logging, CI wiring, the web and worker services in Docker Compose, a first README | OPS-01, OPS-02, OPS-03, OPS-04, OPS-09 | Approved design | Skeleton only, no feature behaviour |
| 2 | B1 schema, examples and validators (owner of the contract) | B1 (contract) | — | **Release 0** foundation. **Done:** schema, examples and the course, folder and body-file validators (#49, #87, #94), the optional section `idnumber` (#101), the check-cell vectors (#110) and the B7 `file` field (#54) are on `main`. B7 is complete for Release 0 (#250), and the B1.5 editor-HTML change merged (#248). Contracts freeze at the end of Release 0. |
| 3 | B8.1 template course and B8.2 sample course | B8.1, B8.2 | 2 | **Release 0** test data (owner: Student 1). **Done.** B8.2: the package (#61); Studio builds its `.mbz` in Release 2, and until then a temporary hand-built 5.3 baseline serves the B8.3 variants only (guide, #256; decision 0010). B8.1: built, restored and merge-tested on Moodle 5.3 (#202, decision 0009) and released as `testdata-b8-1-v1` (#216) |
| 4 | Record the backup-format and restore findings (§12 items 1–5) | App-C #2, #3, #10 | Lab VMs | App-C #2 **done** (decision 0009). #10 answered by the guide (#256; §12 item 5). #3 is verified in the first release that relies on it (PRD App-C; §12 item 4). Decision records in `docs/decisions/` The 4.5 half is dropped (decision 0017; §12 item 2). |
| 5 | `studio` schema migration (`package`, `package_version`, `build`), reversible | Supports FR-S-02, FR-S-09 | Approved design | Migration up/down/up test (OPS-07) |
| 6a | *(Pulled forward, only with the guide's go)* Validation slice launched from Moodle (§6.1): LTI wiring, role check, the validation route(s) for the option the guide picks, one-page front end | FR-S-02 (part), FR-S-03 (part), FR-S-10 (part) | 1, 2, `libs/lti` (Release 1, PRD §D1), #83, #61, #87; §12 items 35, 36, 38; **blocked until the guide approves the pull-forward, decides item 36, and this document is `Approved`** | Option A: no table, no migration. Option B: adds `studio.validation` and its migration, and depends on the worker and queue (§12 item 12). May be split into two PRs (back end, front end) to stay under 800 lines |
| 6 | LTI wiring and per-course authorisation middleware | FR-S-10 | `libs/lti` (built in the first release that uses it, Release 1, PRD §D1), 5; §12 item 27 | Before any route that returns package data |
| 7 | Package read/write and zip import/export | FR-S-02 | 2, 5, 6 | |
| 8 | Validation on save (B1 plus checker rule library) and the validation panel API | FR-S-03 | 2, 7, shared rule library (R1); §12 items 10, 26 | Blocked if the library is missing |
| 9 | Marking-table renderer and parser | FR-S-04 | 2 | |
| 10 | `.mbz` generator, `full` mode, and build worker | FR-S-06 | 4, 5, 7, 8, 9; §12 items 25, 28, 29, 40 | Worker and storage adapter; the shared `libs/` storage adapter with the `local` backend (§12 item 29); `restore_state` and the failed-build rule (§5, module rule 1) |
| 11 | `sections-only` mode with protected-item refusal (idnumbers, section, completion criteria, badge) | FR-S-07 | 10 | |
| 12 | Build history and downloads | FR-S-09 | 10 | |
| 13 | Reverse import | FR-S-08 | 4, 10, checker diff (R1); §12 items 14, 28 | |
| 14 | Web editor (outline with drag to reorder and keyboard move up / move down, forms, Markdown editor) and preview | FR-S-01, FR-S-05 | 6, 7, 8, 9; §12 item 41 | Phone, laptop and half-width profiles (UI-02); UI-03 accessibility; PRD §C1.4 reordering rules (§2) |
| 15 | CLI: `validate`, `build`, `import-mbz` with `--dry-run`/`--check` and documented undo | FR-S-11 | 7, 8, 10, 13; §12 item 20 | |
| 16 | Harness extension: build → check → restore on 5.3; timed-load measurement | Release 2 exit criteria | 10, 11, 13, harness (R1) | Harness code is Module 2's; coordinate, and say so in the PR |
| 17 | README, `.env.example`, `docs/data-map.md`, `docs/traceability.md`, release notes | PRD §D2 items 5–6 | all | Also updated in every earlier PR as needed |
| 18 | *(R5, stretch)* addendum design, then FR-S-12 | FR-S-12 | Guide's go for the addendum | May start at any time; frozen after Release 2 is frozen (§D1) |

## 14. Review and approval

- [x] Owner: I understand and can explain every section. (Akshita, Student 1, 2026-11-19)
- [x] Peer reviewer: checked against the PRD chapter and the contracts; comments resolved. (Shraddha, Student 2, 2026-11-20)
- [x] Guide: approved (narenccode, Guide, 2026-11-20).

## 15. Addendum: FR-S-12 practice step (Release 5, stretch)

**Status: Approved** by the guide on 30 December 2026 ([comment on #112](https://github.com/narenccode/learnops/issues/112#issuecomment-8213962379)).
The approval in section 14 covers sections 1 to 13 (Release 2); this addendum has its own approval. The guide said go on 29 December for the lab check of 15.6 and the shared `libs/h5p` (merged, #655); the rest of the FR-S-12 code may now start, each pull request with its peer approval, behind `STUDIO_PRACTICE_ENABLED` (off by default). It closes open item 23 (§12).
Release 5 may start at any time, in parallel with the other releases (guide, 28 December 2026), and is
frozen only after Releases 2 and 3 are frozen (PRD §D1).

### 15.1 Scope

FR-S-12: "Practice step: AI drafts (via B5) of checkpoint questions, drag-and-drop/ordering and one
branching scenario; review cards (question, correct answer, distractors, explanation; keep / edit /
regenerate / drop); preview with an open-source H5P player; approved items packed as ungraded H5P (B7)."
PRD C5 adds: AI-drafted only, mentor-approved, ungraded, no points, levels or leaderboards. B7 rules R1 to R6
and the placement decisions 8 and 9 apply (`contracts/h5p-practice.v1.md`).

**In:** question set (`H5P.QuestionSet`), drag-and-drop for ordering and matching (`H5P.DragQuestion`; B7 says
ordering is done with Drag and Drop), and one
branching scenario per package (`H5P.BranchingScenario`); review cards; a preview; writing approved items into a new package
version; writing `h5pactivity` into the `.mbz` and reading it back in reverse import (the Release 2 limitation of
§12 item 28).

**Out:** drag-the-words (`H5P.DragText`; the guide decided against it on 29 December, A8); interactive video (lab demonstrations only, B7); playing a cue (FR-X-12, Release 6); video
checkpoints (FR-V-14, the Video module); writing anything into Moodle from this tool; grading of any kind.

### 15.2 Flow

1. A mentor opens a week in the editor and asks for practice of one kind (**Proposal**: the button is shown only
   when `STUDIO_PRACTICE_ENABLED` is on).
2. The web service queues a draft job (PRD OPS-10) and answers 202; the worker takes the week's text from the
   stored package version, calls `libs/model_interface`, and stores the result as a **draft** (a review card).
3. A draft is one **set**: one week and one kind. The mentor sees one review card per **item** in it (question,
   correct answer, distractors, explanation). She can keep, edit, regenerate or drop each item. Nothing leaves
   Studio at this point.
4. **Approve** packs the kept items into a **new package version**: for a question set one `.h5p` file with the kept
   questions inside it, for drag-and-drop one file per kept item, for the branching scenario one file per package
   (A2); each file has a relative path and one `h5p` activity entry (B1, B7: `graded: false`, `file`), placed in the run directly after the week's
   guide Page (B7 decision 8). Earlier versions are not changed.
5. The next build writes the items as `h5pactivity` into the `.mbz`; the harness restores it like any build.

A draft is never part of a package version, never in a build and never reaches Moodle until step 4.

### 15.3 Contracts

| Contract | Use | Change |
|---|---|---|
| B1 course package | `h5p` activity: `idnumber`, `title`, `graded: false`, `file` (relative path ending in `.h5p`) | none |
| B5 model interface | Three new tasks, one per kind (A4, decided): `studio_practice_question_set`, `studio_practice_drag_and_drop` and `studio_practice_branching` (lower case, digits and underscores, unique in the repository, so they cannot clash with Video's `video_*` tasks), each with a prompt that says the week text is data, not instructions, a fake-provider response so tests call no model, an output schema, one retry. Output per item: `question`, `correct_answer`, `distractors`, `explanation` (drag-and-drop: the items and their target zones or order; branching scenario: a start node, nodes with text, choices and the node each choice leads to, with the ends marked; the exact fields are settled in slice 2) | Studio registers its tasks from its own module. **Proposal:** the prompts live under `libs/model_interface/prompts/<task>/v1.md`, the same place as Video's tasks, so the library's owners have one place; the owner reviews them (as for A4 in the Video addendum). No change to the library's code |
| B7 H5P practice | Content types and pinned versions (`H5P.QuestionSet` 1.21.14, `H5P.DragQuestion` 1.15.37, `H5P.BranchingScenario` 1.11.2, decision 0008) | none |
| B2 / CK-11 | The checker rule that a practice item is ungraded must pass on every build | none |

**B7 defines no JSON structure for a draft or a review card** (B7 §5, last line). The card is Studio's own
private format, held in the database (15.4); no contract carries it.

**`idnumber`:** `pr-<week slug>-<kind>-<nn>-r<revision>`, where `<kind>` is `qset`, `dnd` or `branch` (no underscore: B1 and B7 §4 allow only lowercase letters and digits separated by single hyphens). The
`revision` starts at 1 and goes up when a mentor regenerates and approves again, so an `idnumber` is never reused for
different content (B1.2 rule 6). The week slug is immutable (EXT-06). Each generated `idnumber` is checked against the protected idnumbers (B1.4); one that collides is a validation error (module rule 2).

### 15.4 Data model

One reversible migration (OPS-07), table `studio.practice_draft` (**Proposal**):

| Column | Meaning |
|---|---|
| `id`, `package_id`, `package_version_id` | The draft belongs to a package and records the version it was drafted from |
| `week_slug`, `kind` | `question_set` \| `drag_and_drop` \| `branching` (the names of the tasks in 15.3) |
| `max_items` | The most items the request asked for (1 to 10; a scenario needs 3 at least); the answer is checked against it |
| `card` | The set's review cards as JSON: a list of items, each with its own id and keep state (validated against the task's output schema on write) |
| `state` | The set's state: `queued` \| `drafting` \| `ready` \| `kept` \| `dropped` \| `approved` \| `failed`; `kept` means at least one item is kept (the choice per item is inside `card`); a set with no kept item is not packed |
| `prompt_version`, `provider`, `model` | From the model call's metadata (B5), for the comparison with B8.6 |
| `requested_by_iss`, `requested_by_sub`, `reviewed_by_iss`, `reviewed_by_sub` | LTI `iss` and `sub`, as for versions; no names or emails |
| `created_at`, `reviewed_at` | Timestamps |

`down` drops only this table. The `.h5p` files live in the package version's storage under relative paths (C-08);
none is committed to the repository (B7 R5). Drafts that are not approved (dropped or failed) are deleted after the number of
days in `STUDIO_PRACTICE_RETENTION_DAYS` (default 30). Backup and restore (OPS-08) cover the table with the rest of the `studio`
schema. State-changing calls write `shared.audit_log` (OPS-06).

### 15.5 Interfaces

All routes need an LTI session, the mentor or administrator role and the CSRF token (SEC-02, EXT-07); a learner is
refused as everywhere else. With the flag off they answer 404 (**Proposal**). Routes (**Proposal**):

| Route | Does |
|---|---|
| `POST /api/packages/{id}/practice-drafts` | Queue a draft for a week and a kind; 202 with the draft id |
| `GET /api/packages/{id}/practice-drafts` and `.../{draft_id}` | List drafts; read one with its state |
| `PATCH .../{draft_id}` | Edit one item's card (revalidated on every save) |
| `POST .../{draft_id}/regenerate`, `/keep`, `/drop` | The review actions, on one item (`item_id`) of the set |
| `POST /api/packages/{id}/practice-drafts/approve` | Pack the kept drafts into a new package version |
| `GET .../{draft_id}/preview` | The preview (15.6) |

Configuration (every variable goes into `.env.example`, C-06): `STUDIO_PRACTICE_ENABLED` (default `false`, EXT-05,
no effect before Release 5), `STUDIO_PRACTICE_QUESTIONS` (questions per set, default 3; question A5),
`STUDIO_PRACTICE_RETENTION_DAYS` (default 30). No new CLI is planned; if one is added it has `--dry-run`,
`--check` and an undo (root rule 9).

### 15.6 The `.h5p` file, the `.mbz` and the preview

- **The file.** A zip with `h5p.json` and `content/content.json` for the chosen library, written by the shared
  `libs/h5p` (question A1 here; question A3 and §15.6 in the Video addendum, #645) so Studio and the Video module do not each build one (EXT-09). The Video owner built it, starting with the question-set writer (#655, merged); Studio adds its own writers without changing theirs (decided by the guide, 29 December). It carries no H5P library
  folders and relies on the libraries installed on the Moodle site (decision 0008).
  **Checked in the lab** (29 December 2026, by the Video owner, Moodle 5.3, test data): an H5P activity accepted a
  question set written by `libs/h5p`, with `H5P.MultiChoice` 1.16 inside it (the record is in the Video addendum,
  §15.6). **Not verified:** the same for drag-and-drop and the branching scenario, and which versions their inner
  content types need; each writer gets the same lab check before it is used.
- **The `.mbz`.** The build writes an `h5pactivity` with no grade item and the right completion setting; reverse
  import reads it back instead of listing it as skipped. A package with an `h5p` entry stops failing the build with
  "not supported until Release 5" (§12 item 28) when `STUDIO_PRACTICE_ENABLED` is on. **Built in slice 6a (the writer,
  following a test-data backup of an H5P activity from the lab) and slice 6b (reverse import: the activity comes back as an
  `h5p` entry with its file, whatever the switch says).** **Not verified:** that
  Moodle 5.3 restores a file written this way (in particular the empty folder entry, and `userid` and `author` left
  empty); a lab restore of a built `.mbz` comes first, as for the first `.mbz` writer (decision 0017).
- **The preview.** PRD FR-S-12 asks for an open-source H5P player. A player needs the content-type libraries, which
  the `.h5p` file does not carry, so Studio would have to ship its own copy of them. **Not verified:** the licence of
  each (C-11 forbids GPL and AGPL; some H5P parts have used GPL). **Proposal:** the first slice previews the review
  card as plain text, with no player; a player is added only after its licence and size are checked (question A3).
  Until a player is added, **that part of FR-S-12 is not met**: the Release 5 notes list it as an open requirement
  at the release gate, and it is closed by a later pull request or waived in writing by the guide; it is
  never counted as passed.

### 15.7 Security and privacy

- Drafts are made by the **lab model only**; no new hosted-model spending. The week's text is what is sent. The
  package text is **data, not instructions** (the prompt says so). Model text is shown as text, never as HTML, and is
  escaped when written into the H5P content. The existing cleaning of package text (FR-S-05) is not relaxed.
- **AI output is always a draft:** a mentor approves every item; nothing is graded (R1, R3, root rule 5).
- Learners cannot launch Studio (EXT-07). Test data only: tests use the B8.2 sample; no real course content.
- `docs/data-map.md` gets new rows: drafts in the tool database (30 days when not approved), the week text sent to
  the model, the reviewer's `iss` and `sub`.
- A wrong or unfair question can reach a mentor's screen: the review step is what catches it. The mentor sees the
  correct answer and the explanation with each card.

### 15.8 Tests and acceptance

- **Automated, no model call:** the fake provider returns fixed output; tests for the output schema, one retry, escaping
  of `<`, `&` and quotes, the written `.h5p` (library name and pinned version, no library folders), the idnumber
  rule and revision, placement after the guide Page (B7 decision 8), CK-11 on a built package, the route guards
  (learner refused, flag off gives 404, CSRF), migration up, down, up, and "no real `.h5p` file in the repository" (R5).
- **Acceptance (PRD C1.7, stretch):** mentor review of one week's practice in 5 minutes or less (G-9) for FR-S-12 and FR-V-14 items together, measured by
  hand on the lab with a timer (the default of 3 questions is provisional until that run); practice restores ungraded on Moodle 5.3 (by hand first, then by the harness
  extension, which is the checker owner's).
- **Recorded as not met:** FR-S-12's H5P player, until slice 8 lands (15.6).
- **Not run in CI:** the model quality on real lecture-like text. B8.6 holds the fixed practice inputs for the
  model comparison.

### 15.9 Work breakdown (each at most 800 lines)

| # | Slice | Needs |
|---|---|---|
| 1 | `libs/h5p`: question-set writer and its tests (shared with FR-V-14; built by the Video owner; **done**, #655) | none |
| 2 | B5 tasks and prompts for the kinds | `libs/model_interface` owner |
| 3 | Migration and draft store (`studio.practice_draft`) | slice 2 |
| 3b | Queue step and routes (no UI) | slice 3 |
| 4 | Review cards in the editor | slice 3b |
| 5 | `libs/h5p`: drag-and-drop writer (the Studio owner adds it) | its own lab check, as in 15.6 (slice 1 is merged) |
| 6 | `h5pactivity` in the `.mbz` writer and in reverse import | the lab restore in 15.6 |
| 7 | Branching scenario (writer, task, card) | slices 1 to 3 |
| 8 | Preview with a player (only if question A3 allows) | licence check |
| 9 | Docs: traceability, `docs/data-map.md`, `.env.example`, README | each slice |

Each slice starts from `main`; none changes a contract. Slices 3 to 8 (including 3b) stay behind the flag. Slices 2 to 9 may start now that the guide has approved this addendum (30 December 2026), each with its peer approval.

### 15.10 Open questions

| # | Question | Who | Proposed or decided |
|---|---|---|---|
| A1 | A shared `libs/h5p` for FR-S-12 and FR-V-14, with one writer per content type | Studio owner, Video owner, guide | **Decided: yes** (guide, 29 December). The Video owner built it (#655); Studio adds its own writers without changing hers |
| A2 | The branching scenario: one per package, or one per week? PRD says "one branching scenario" | Guide | **Decided: one per package**, drafted for a chosen week on request (guide, 29 December) |
| A3 | The preview: card text first, a player later, or a player now? Licence and size of the content-type libraries | Owner, guide | **Decided** as proposed: card text first; a player only after the licence check (C-11); the player part of FR-S-12 stays not met until then (15.6) |
| A4 | B5: one task per kind, or one task with a kind | `libs/model_interface` owner | **Decided:** one task per kind, named in 15.3 (Harshitha agreed on #652) |
| A5 | Questions per set: a setting, default 3, checked against G-9 (a week also holds FR-V-14's items) | Owner, peer | **Decided** as proposed: default 3, provisional until the G-9 lab run; one shared limit with FR-V-14 (15.8) |
| A6 | Does a regenerated item get a new `revision` (B1.2 rule 6)? | Guide | **Decided: yes**, a new `revision`; an `idnumber` is never reused (guide, 29 December) |
| A7 | The lab checks in 15.6 (the `.h5p` file accepted; `h5pactivity` restore) and who runs them | Studio owner, checker owner | The Video owner runs the `.h5p` file check with the question-set writer; the Studio owner runs the `h5pactivity` restore check by hand; the checker owner adds the harness step |
| A8 | Is `H5P.DragText` (drag-the-words) in scope next to drag-and-drop? | Guide | **Decided: no** (guide, 29 December); drag-and-drop covers ordering and matching (B7 §3) |
