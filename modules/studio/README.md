# Course Studio (module 1)

Writes a course as text, checks it, and builds a Moodle backup (`.mbz`) that the administrator restores
with Moodle's own Restore. Specification: PRD §C1. Design: [docs/design/studio.md](../../docs/design/studio.md).

**Status: Release 2, merged to `main`, not accepted by the guide.** The module has a web service with a session from the
LTI gateway; routes to list, read, export, create (from a zip) and import (from a Moodle backup) packages, to save the text
of one activity as a new version, to show the validation result of a version, and to request, list and download builds;
stored packages and versions (PostgreSQL and a storage folder); a build and import worker; the commands `studio validate`,
`studio build`, `studio import-mbz` and `studio record-restore`; and the front-end pages served at `/app/` (package list,
package page with outline, week preview, item form, validation result, builds screen and import page). JSON logging and
configuration are in place.

**What is not built:** saving a changed order of activities, adding or removing an activity, and autosave (FR-S-01);
`sections-only` is a library only, not offered by the worker, the routes or `studio build` (FR-S-07, FR-S-11); there is no
validation on save (a saved version is checked afterwards by the worker).

**What is checked, and by whom (kept apart on purpose):**

- **Automated tests,** run in CI (including the database tests on PostgreSQL 16).
- **Checked by hand by the Studio owner on the lab Moodle 5.3,** 19 to 22 December 2026: a Studio-built `.mbz` restored as a
  new course; a Moodle backup read back; Studio launched from a Moodle course on the lab tools server, a student refused.
  These are single manual runs.
- **Harness results,** run by the checker owner: restores of Studio-built files passed, with 25 of 25 role tests. The
  harness has not run `sections-only` (design test row 500).
- **Guide acceptance:** none yet. Details, dates and limits are in [docs/releases/r2.md](../../docs/releases/r2.md).

## Course package zips (FR-S-02)

`studio.package_zip` turns a course package folder (B1.1) into a zip and back. `studio.package_store` (below)
uses it to keep versions, the create route unpacks an upload with it, and `studio validate` reads a zip with it.

- `unpack_zip(archive, target, *, limits)` unpacks into a new or empty folder with every check of the zip itself and
  no B1 check; the create route uses it, because the worker validates (design section 12 item 36).
- `import_zip(archive, target)` does the same and then returns the B1 validation report. A
  package with B1 errors is unpacked, so that it can be corrected. `course.yaml` may be at the top of the zip
  or inside its one folder.
- `export_zip(folder, archive)` writes sorted entries with fixed dates, so the same files give the same bytes
  (with the same zlib). It does not validate the package.
- `.git`, `__MACOSX` and `.DS_Store` are left out both ways. Empty folders are not kept.
- A zip is refused, and nothing is left behind, when it is not a zip or is damaged, has a password, holds a
  link or an unsafe or colliding file name, or is over a limit (PRD SEC-05).
- Limits: 50 MB zip, 200 MB unpacked and 5000 files are settings (`STUDIO_MAX_UPLOAD_MB` and the two after it), and their defaults are decided by the owner and the peer (design section 12 item 30); 1024 bytes and 20 levels in one name are fixed.

**Assumption (SEC-05):** uploaded files are not scanned for viruses.

**Undo:** delete the folder or zip that was written. Nothing else is changed.

## Stored packages and versions (FR-S-02)

`studio.package_store` keeps a course's packages: rows in `studio.package` and `studio.package_version`, and one
zip per version in the storage folder. The three read routes, the create route and the activity save route below call it. The Studio image copies `libs/media_storage`
and `libs/media_paths`; a test reads the Dockerfile. (Written when no image was built yet; the image has since been built and run on the lab tools server on 21 and 22 December, see `docs/releases/r2.md`.)

- `create_package(connection, store, course_link_id, slug, folder, author, *, limits, before_commit)` stores `folder` as version 1; the route passes a `before_commit` that writes the audit entry in the same transaction.
- `save_version(..., base_number=N)` stores the next version. If someone saved after version `N`, nothing is
  stored (`version_conflict`). Content equal to the current version stores nothing and returns the current one.
- `get_package`, `list_packages`, `export_version` and `unpack_version` read. Every call names the course: a
  package of another course is "not found", exactly like an unknown one (SEC-02).
- A version is the whole package as one zip made by `export_zip`, under the key
  `packages/<package-id>/v<number>-<start of the hash>.zip`. `content_hash` is the SHA-256 of the zip.
- The file is written first, then one transaction adds the version row and moves the package's current
  version. If the database step fails, the earlier version stays current. A failed save can leave a file
  that no row refers to; it is harmless, and is deleted only when the failure is certain (a refused name).
- Errors are `PackageStoreError` with a stable `code` (`bad_slug`, `slug_taken`, `version_conflict`,
  `not_found`, `read_failed`, `storage_failed`, `database_unavailable`, and `audit_failed` from the route's hook) and a
  message for the mentor.
- The functions take an open psycopg connection in autocommit mode. One account, in `STUDIO_DATABASE_URL`, serves
  reads and writes; its grants are listed under "Package route that creates".

**Backup and restore (PRD OPS-08).** The rows and the files belong together: a version row without its zip is
unusable, and a zip without a row is never shown. Back both up at the same moment, and restore both.
A package points at its course in `shared.course_link`, so a dump of `studio` alone cannot be restored. A dump
of `shared` is not enough either: `shared.schema_migration` also lists the migrations of Checker and Video, so
after loading it `db_migrate up --check` says "Nothing to apply" while those two schemas do not exist, and both
modules fail on missing tables. Pick the line that fits the deployment:

```bash
# One database serves every module (the Compose setup): dump all of it.
pg_dump --file=learnops-backup.sql "$DATABASE_URL"
tar -czf studio-packages.tar.gz -C "$STUDIO_STORAGE_ROOT" .
# restore: load the SQL into an empty database (it brings back every schema), then unpack the archive
tar -xzf studio-packages.tar.gz -C "$STUDIO_STORAGE_ROOT"
```

To restore Studio alone, dump `shared` and `studio`, and after loading remove the other modules' migration rows,
so that `db_migrate up` creates their (empty) schemas again:

```bash
pg_dump --schema=shared --schema=studio --file=studio-backup.sql "$DATABASE_URL"
# restore: load the SQL into an empty database, then
psql "$DATABASE_URL" -c "DELETE FROM shared.schema_migration WHERE area NOT IN ('shared','studio')"
PYTHONPATH=libs python -m db_migrate up
```

Both dumps hold `shared.audit_log` (the audit entries of every module) and `shared.course_link` (the LTI issuer
and context of each course), and the package rows hold the LTI `iss` and `sub` of each author. The backup file
is kept like the database: same access, same retention, never in a shared folder or in Git.

A file in `packages/` that no `studio.package_version.storage_path` names can be deleted; that is the only
cleanup there is, and nothing does it yet.

**Undo:** delete the rows (the Database section below) and the folder `STUDIO_STORAGE_ROOT`. Nothing else
is changed.

**Not verified:** two Studio services sharing one folder over a network share was not tried. (Written earlier, when
the SQL had run only in a throwaway container and the image was not built. Since then CI runs the database tests on
PostgreSQL 16, and the image was built and run on the lab tools server on 21 and 22 December: `docs/releases/r2.md`.)

## Package routes that read (FR-S-02, FR-S-10)

Three routes, for a mentor of the course or an administrator. A learner is refused (403, EXT-07) before
anything is read. They need a gateway session, `STUDIO_DATABASE_URL` and `STUDIO_STORAGE_ROOT`; without the
last two they answer 503 and say which to set. Nothing is written: the database connection is read-only.

| Route | Answer |
|---|---|
| `GET /api/packages` | The packages of the **launch course**, by name, each with its current version (`number`, `content_hash`, `created_at`) or `null` if it has none. An administrator gets the launch course too. A course that is not in `shared.course_link` is 403 `course_not_linked`. |
| `GET /api/packages/{id}` | The same fields for one package. |
| `GET /api/packages/{id}/export` | The current version as the zip that was stored, `attachment; filename="<name>-v<number>.zip"`. The zip is checked against its saved SHA-256 first; a copy that no longer matches is never sent. |
| `GET /api/packages/{id}/outline` | The weeks and their activities of the current version, in order: week `number`, `title`, `idnumber`, and each activity's `type`, `idnumber`, `title` and `points`. No body text. |
| `GET /api/packages/{id}/preview/{section}` | One week as a learner sees it. `{section}` is the week **number** (digits only, no leading zero). Each activity has its `html` (Pages and Assignments; the marking table is drawn by the shared renderer), the marking-table `problems` and what the cleaning `removed`. |

- **Another course's package:** 403 `other_course` for a mentor; an administrator reaches any package. An id
  that does not exist, or is not a lower-case hyphenated UUID, is 404 `not_found`.
- **The answers hold no author, no storage key and no course link.** An author's `sub` means nothing to a mentor.
- **A package with no version** opens with `current: null` and has nothing to export (404).
- **Database or storage down:** 503 "try again in a minute"; a stored zip that no longer matches its hash is 500
  and tells the mentor to ask the LearnOps administrator, who can restore the packages from the backup.
- **The download** is copied to a folder of its own under the tool host's temporary folder and removed when the
  answer has been sent, or at once if the copy fails.
- **Outline and preview (FR-S-05, FR-S-01):** the stored zip is copied to a folder of its own, checked as an import
  is checked, and only `course.yaml` and the body files of the one week are read from it: nothing is unpacked
  (up to 200 MB). Each body is capped at 1 MiB. A body that is missing, too large, damaged or not UTF-8 text is a
  `problems` entry on that activity, with what to do next, and the other activities are still shown. A
  `course.yaml` that cannot be read at all answers 422 `package_unreadable`. A week that is not in the package is
  404 `section_not_found`. Another course's package is 403 and a learner is refused, as above. Answers are never
  cached.
- **Not done:** validation on save (a saved version is checked afterwards by the worker, see "Validation of stored
  versions"). The preview tab and the editor are built (see "Pages"). The week preview was compared with how Moodle
  shows the weeks by hand on the lab, weeks 1 to 4, guide text not compared (21 and 22 December,
  `docs/releases/r2.md`); the guide has not accepted that. The routes have been run from a live Moodle launch on the
  lab, by hand.

**Undo:** nothing is stored by these routes, so there is nothing to undo; unset `STUDIO_STORAGE_ROOT` or
`STUDIO_DATABASE_URL` and they answer 503.

## Package route that creates (FR-S-02, FR-S-10, SEC-05, SEC-09, OPS-06)

`POST /api/packages?slug=<name>` creates a package of the **launch course** from a zip sent as the raw body
(`Content-Type: application/zip`). It answers 201 with the same fields as the routes above, the new
package's `current.number` being 1. The writes use a database connection of their own, and need
`STUDIO_DATABASE_URL`, `STUDIO_STORAGE_ROOT` and `GATEWAY_BASE_URL`.

**The database account.** One account serves the read routes and this one (`STUDIO_DATABASE_URL`). Do not use the
owner or a superuser. This is the least it needs; `test_every_documented_grant_is_needed` takes each line away
in turn and checks that the flow then fails, and `test_the_create_flow_works_with_only_the_documented_grants` runs
create, list, export, a build request, reading that build and the build list as an account with only these lines:

```sql
-- Run once, as the database owner, in Studio's database. studio_app is the account of STUDIO_DATABASE_URL.
GRANT USAGE ON SCHEMA shared TO studio_app;
GRANT USAGE ON SCHEMA studio TO studio_app;
GRANT SELECT ON shared.course_link TO studio_app;
GRANT SELECT, INSERT ON studio.package TO studio_app;
GRANT UPDATE (current_version_id) ON studio.package TO studio_app;
GRANT SELECT, INSERT ON studio.package_version TO studio_app;
GRANT SELECT ON studio.build TO studio_app;
GRANT INSERT (package_version_id, mode, requested_by_iss, requested_by_sub) ON studio.build TO studio_app;
GRANT INSERT ON shared.audit_log TO studio_app;
GRANT SELECT ON studio.import_job TO studio_app;
GRANT INSERT (id, course_link_id, slug, upload_path, requested_by_iss, requested_by_sub, context_id)
    ON studio.import_job TO studio_app;
```

The ids come from the database (`gen_random_uuid()`) and the audit id is an identity column, so no sequence
rights are needed. The last two `studio.build` lines are for the build routes below: the web service may read a
build and queue one, but it cannot change the state or the file of a build, which only the worker does. Saving one
activity (below) needs nothing more: it takes a row lock (`FOR UPDATE`, which the column `UPDATE` right above
allows) and inserts a version, and `test_the_save_works_with_only_the_documented_grants` shows it. The build worker
has an account of its own, with its own list, under "The build worker" below.

The checks come in this order, and the body is not read until the first six have passed:

1. a gateway session (401); 2. a mentor or an administrator, never a learner (403 `not_allowed`, EXT-07);
3. the CSRF token and the `Origin` of the page (403 `csrf_refused`, SEC-09; 503 `gateway_url_not_set` if
`GATEWAY_BASE_URL` is empty); 4. a package name of the B1 form (400 `bad_slug`; B1 gives a name a pattern and no length, so the route sets none);
5. a course linked to Studio (403 `course_not_linked`); 6. a `Content-Length` within `STUDIO_MAX_UPLOAD_MB`
(411 `length_required` for a chunked body or none, 413 `upload_too_large`). The body is then copied to a file
with a cap of its own, so a header that lies cannot let a larger body through.

- **The zip** is unpacked with every check of the zip itself (unsafe names, too many entries, too much data,
  encryption, a missing `course.yaml`): 400 with the check's code, or 413 for the three size ones.
- **No B1 check on save** (design section 12 item 36): a package with B1 errors is stored, so work in progress
  is not lost; the worker validates. `studio validate` and the build report the errors.
- **One transaction:** the package, its version 1 and the audit entry (`package.create`, ids only, OPS-06) are
  committed together. If the entry cannot be written (503 `audit_failed`) or the name is taken (409
  `slug_taken`) nothing is stored, and the zip file made first is removed again. So it is for a database error
  inside the transaction (503 `database_unavailable`). **An error while COMMIT itself runs keeps the file:** the
  version may have been committed (the connection was lost after the server wrote it), and a version without its
  file is unusable, while an orphan file is harmless.
- **Verified on PostgreSQL 16 only,** with a role made for the test that has exactly the grants above. **Not verified:**
  the limits against a real large upload. (Written earlier: the deployment's own account and a save from a Moodle launch
  in a browser were checked by hand on the lab on 21 and 22 December, `docs/releases/r2.md`; not accepted by the guide.)
  The other tests use fakes.

**Undo:** there is no delete route yet. A package made by mistake is removed by the LearnOps administrator in
the database (`studio.package` and its versions) and its zip in the storage folder.

## Build routes (FR-S-06, FR-S-09, FR-S-10, SEC-09, OPS-06)

A mentor of the course (or an administrator) asks for a build, follows it, and downloads any earlier one; a
learner never can (EXT-07). The routes queue and read; the worker (below) makes the file. They need
`STUDIO_DATABASE_URL`, `STUDIO_STORAGE_ROOT` and `GATEWAY_BASE_URL`, and the grants above.

| Route | What it does |
|---|---|
| `POST /api/packages/{id}/builds` | Body `{"mode": "full"}`. Queues a build of the package's **current** version and answers 201 with the build; if one is already queued or running for that version and mode it answers 200 with that one and queues nothing. |
| `GET /api/packages/{id}/builds` | The history of the package, newest first, a page at a time: `?limit=` (1 to 200, default 50) and `?before=<id>`. The answer is `{"builds": [...], "next_before": "<id>" or null}`; pass `next_before` as `before` to read the next, older page, until it is null. Every build can be reached (FR-S-09 "any previous version"). A size that is not a whole number from 1 to 200 is 400 `bad_limit`; a `before` that is not a build of this package is 400 `bad_cursor`. |
| `GET /api/builds/{id}` | One build: its state, the version number and package hash it was made from, the SHA-256 and size of its file, and why it failed. The path of the file in storage is never shown. |
| `GET /api/builds/{id}/download` | The `.mbz`. |

- **The checks come in this order:** a gateway session (401); a mentor or an administrator (403 `not_allowed`); for
  the request, the CSRF token and `Origin` (403 `csrf_refused`); the package or build in a course the person may
  reach (403 for another course's, 404 for an unknown or malformed id, and 404 for a package with no version);
  and only then the body: a `Content-Length` of at most 1 KB (411, 413), JSON with a `mode` of `full` or
  `sections-only` (400 `bad_mode`). `sections-only` is 400 `mode_not_available` until FR-S-07.
- **Two requests at once make one build.** The request takes a database lock for the version and mode, so the
  second one finds the row of the first. A finished build (generated or failed) does not stop a new request: that
  is how a failed build is tried again.
- **One transaction:** the build row and its audit entry (`build.request`: the package id, the version number, the
  build id and the mode, never text, OPS-06) are committed together. If the entry cannot be written (503
  `audit_failed`) nothing is queued. A repeat request writes no second entry.
- **A generated file is good only when it restores** (module rule 1). The download is named
  `<slug>-v<n>.mbz` when the harness has said it restores, and `<slug>-v<n>-not-restore-tested.mbz` until it has.
  A build whose restore the harness **failed** is not handed out: 409 `restore_failed` with the harness's message.
  A build that is queued or running is 409 `build_not_ready`; one that failed is 409 `build_failed` with the
  reasons the worker wrote. The file is refused so that nobody restores one the harness rejected; it stays in
  storage, so an administrator can diagnose it (decided by the guide, design section 12 item 42).
- **The file is checked on the way out.** Its SHA-256 is compared with the one the worker saved; a file that no
  longer matches is never sent (500 `storage_failed`, with a sentence that says to tell the administrator). The
  copy is made in a folder of its own that is removed after the answer.
- **Logs** name the route template, never the build id in the address, the key of the file or its content.
- **Tests:** PostgreSQL 16 only, with a role made for the test that has exactly the grants above. On the lab tools
  server the deployed accounts, a build made by the worker and its download were used by hand on 21 and 22 December,
  and a restore of such a file on Moodle 5.3 was done by hand and by the harness (`docs/releases/r2.md`; not accepted
  by the guide). `studio record-restore` (#520) records a harness result (design item 40); a build with no recorded
  result stays "not yet restore-tested". The build and download screen is built (#521).

**Undo:** there is no cancel route. A build queued by mistake is removed by the LearnOps administrator by deleting
its row in `studio.build` (and, if it was made, the file named in its `mbz_path`); other builds are untouched.

## Package route that saves an activity (FR-S-01, FR-S-02, FR-S-10, SEC-02, SEC-05, SEC-09, OPS-06)

`PUT /api/packages/{id}/activities/{idnumber}?base=<n>` takes the Markdown of **one activity** as the raw body
(any content type; it is read as UTF-8 text) and stores a new version of the package in which only that
activity's body file differs. `base` is the version number the author opened. It answers 200 with
`{package_id, version: {number, content_hash, created_at}, changed}`; `changed` is `false` when the text was
the same as the stored one, which stores nothing and writes no audit entry. The activity is named by its
`idnumber`, never by its position or title. It uses the same settings and the same database account as the create
route, with no further grants.

The checks come in this order, and the body is not read until the first seven have passed:

1. a gateway session (401); 2. a mentor or an administrator, never a learner (403 `not_allowed`, EXT-07);
3. the CSRF token and the `Origin` (403 `csrf_refused`; 503 `gateway_url_not_set`); 4. the package: an unknown or
malformed id is 404, a package of another course is 403, a package without a version is 404;
5. `base` is digits only, from 1, no leading zero (400 `bad_base`); 6. a protected item (`final-project`,
`course-feedback`, or an idnumber the site adds with `STUDIO_PROTECTED_IDNUMBERS`) is 403 `activity_protected`
(PRD B1.4: Studio never changes it; the idnumber is refused before the package is read, so it does not matter whether
the package has such an activity); 7. a `Content-Length` within
1 MiB (411 `length_required`, 413 `text_too_large`). The body must then be UTF-8 without a NUL character (400
`text_not_utf8`).

- **Only the named body file changes.** The stored version is copied out and unpacked with every check of the zip
  itself, the activity is found in `course.yaml` (404 `activity_not_found`; 422 `activity_duplicate` if two
  activities share the idnumber), and the text is written to the file `course.yaml` names for it. That path must
  stay inside the package, must not be `course.yaml` or a file that is not there (422 `body_path_unsafe`,
  `body_missing`), and no other activity may use the same file (422 `body_shared`). An activity with no body file
  is 409 `activity_no_body`: the route adds no file and changes no structure.
- **A stale `base` is a 409 `version_conflict`** and stores nothing: the text is never put on top of newer work.
  The copy that was read must be the version `base` names, and the store checks the same again under a row lock, so
  of two saves from the same version exactly one wins.
- **One transaction:** the new version and the audit entry (`package.save`: the package id, the version number and the activity's idnumber, never text,
  OPS-06) are committed together. If the entry cannot be written (503 `audit_failed`) or the database fails inside
  the transaction (503 `database_unavailable`) nothing is stored, and the zip file made first is removed again.
  **An error while COMMIT itself runs keeps the file:** the version may have been committed (the connection was
  lost after the server wrote it), and a version without its file is unusable, while an orphan file is harmless.
- **No B1 check on save** (design section 12 item 36), as for the create route: a text with mistakes is stored.
- **Not done, and not verified:** validation on save; creating or removing an activity or a body file; autosave.
  (A save from a Moodle launch in a browser was tried by hand on the lab on 21 December: `docs/releases/r2.md`; not accepted by
  the guide.) **Verified on PostgreSQL 16 only**; the other tests use fakes.

**Undo:** there is no delete route. The earlier version is still stored: the LearnOps administrator makes it current
again by setting `current_version_id` of the package to that version's row (`studio.package_version`) in the
database. A new version is never removed by a later one.

## The command line: `studio validate` (FR-S-11, part)

```bash
python -m studio validate <package folder or zip> [--dry-run | --check]
```

Checks a course package against B1 and prints each error with what to do next. Run it from `modules/studio` with
`PYTHONPATH=.:../../libs` (the Docker image sets the path itself once a command is added to it).

- **Exit codes (OPS-05):** `0` no B1 errors, `1` B1 errors found, `2` the package could not be read or the command was wrong
  (a missing path, a file that is not a zip, a refused zip, a bad option, or a crash inside the checker, which is never
  reported as `1`). A folder without `course.yaml` is a B1 error
  (exit `1`); a zip without one is refused (exit `2`).
- **Read-only.** `--dry-run` and `--check` run the same check, as the design says; `--dry-run` also prints a line saying so.
  Using both is refused. A zip is unpacked into a temporary folder that is removed afterwards, with the same limits
  as the upload (PRD SEC-05).
- **Not a full check.** Only B1 runs. The output always says "Not checked" for the course rules (FR-S-03) and for the B1 rules
  that need the course rules library, so "no B1 errors" is never read as "the course is good".
- **Course text is escaped** (control, direction and invisible characters), so a title cannot rewrite the screen.
- **Setting:** `STUDIO_PROTECTED_IDNUMBERS` (comma-separated) adds site idnumbers to `final-project` and `course-feedback`.
- **`--config <file>`** (OPS-05, decision 0020): a small YAML file whose keys are the option names, for example
  `check: true`. A flag on the command line beats the file. `validate` reads `dry-run` and `check`; `build` and `import-mbz` also `output` (`build` also `package-id` and `undo`); `record-restore`
  reads `dry-run`, `check`, `undo`, `mbz` and `build-id` (paths are relative to the current folder). An unknown key or
  a wrong type exits `2`. No secrets go in the file: the database address stays in the environment.
- `import-mbz` is described below (FR-S-08).

**Undo:** nothing to undo; the command only reads.

## The command line: `studio build` (FR-S-11, part)

```bash
python -m studio build <package folder or zip> --output <file.mbz> [--mode full] [--dry-run | --check]
```

Checks the package against B1, finds the version Studio stores with exactly that content, builds its Moodle backup in
`full` mode with the worker's code, keeps a **build record** and writes **one new file**, the one named with `--output`.
Run it from `modules/studio` with `PYTHONPATH=.:../../libs`.

- **The record** (FR-S-09, FR-S-11; the guide's decision of 20 December 2026,
  [#473](https://github.com/narenccode/learnops/pull/473#issuecomment-7889361673)): the same row as a build asked for in
  Studio, with the version, the package hash, the file's SHA-256 and an audit entry. It is in the package's build history,
  can be downloaded there, and `record-restore` can record its restore.
- **Upload first.** Content that no stored version has is not built (exit 1). When several packages have it, name one
  with `--package-id`.

- **Exit codes (OPS-05):** `0` built (or, with `--dry-run` or `--check`, would build), `1` the package has B1 errors or cannot
  be built (nothing is written) or is not stored, `2` the command was wrong or the file could not be written.
- **Never replaces a file.** An `--output` that already exists is refused, as is one in a folder that does not exist; the file is
  made with "create only", so a file made by someone else a moment earlier is not replaced either. A write that fails (a full
  disk) removes the half-written file. A zip is unpacked into a temporary folder that is removed afterwards.
- **`--dry-run`** prints the sections and activities that would be written and the output path, and writes nothing.
  **`--check`** says whether the package would validate and build, and writes nothing. With the database set, both also
  name the stored version and its current build. Both build in memory, so they refuse
  what a real run would refuse, an existing `--output` included. Using both is refused.
- **Settings** (environment, as for the worker): `STUDIO_DATABASE_URL` and `STUDIO_STORAGE_ROOT` (needed to write),
  `STUDIO_BUILD_TIMEZONE` (the zone a week's `start_date` is a midnight in)
  and `STUDIO_PROTECTED_IDNUMBERS`. A bad value exits `2` naming the variable. The time in the file is the clock's.
- **Not offered yet:**
  - **`--mode sections-only`** is refused with a message (the library builds it only after FR-S-07 merges, and this command
    opens it only after the harness has shown that a file in that mode merges into the template).
- **A built file is not a restored file.** The output always says "Not checked" for the restore; only the harness shows that
  Moodle accepts it (design row 16).

**Undo:** `studio build --undo <build id>` deletes the record and the stored file of a build this command made, with an
audit entry; then delete the file you wrote with `--output`. A build asked for in Studio is never deleted (FR-S-09), nor
is one that is queued or running. `--dry-run` or `--check` with `--undo` writes nothing.

The account of `STUDIO_DATABASE_URL` for this command cannot write to `studio.build`. Migration
`0004_cli_build_access` gives it a view, `studio.cli_build`, to write through, and a function,
`studio.delete_cli_build`, to delete with. Both reach only builds made by this command, so the database itself refuses a
change to a mentor's build. It needs:

```sql
GRANT USAGE ON SCHEMA studio TO studio_builder;
GRANT USAGE ON SCHEMA shared TO studio_builder;
GRANT SELECT ON studio.package TO studio_builder;
GRANT SELECT ON studio.package_version TO studio_builder;
GRANT SELECT ON studio.build TO studio_builder;
GRANT SELECT ON studio.cli_build TO studio_builder;
GRANT INSERT (package_version_id, mode, requested_by_iss, requested_by_sub) ON studio.cli_build TO studio_builder;
GRANT UPDATE (state, claimed_by, attempts, lease_expires_at, heartbeat_at, mbz_path, mbz_sha256, result, finished_at)
    ON studio.cli_build TO studio_builder;
GRANT EXECUTE ON FUNCTION studio.delete_cli_build(uuid) TO studio_builder;
GRANT INSERT ON shared.audit_log TO studio_builder;
```

## The command line: `studio import-mbz` (FR-S-11, FR-S-08)

`python -m studio import-mbz course.mbz --output my-course` (run as for `studio validate`) reads a Moodle backup, writes
the course package into a new folder and prints every item it left out or changed (what is read is described under
"Reading a `.mbz` back into a package").

- `--dry-run` prints the files it would write and the report; `--check` prints the report. Neither writes anything.
- **Exit codes:** 0 no problems; 1 the package has problems (it is still written, to be corrected); 2 the command could
  not run (no file, not a backup, the folder exists).
- **Undo:** delete the folder named with `--output`. It never writes into a folder that exists.
- Settings: `STUDIO_BUILD_TIMEZONE`, `STUDIO_PROTECTED_IDNUMBERS`, `STUDIO_MAX_UNZIPPED_MB`, `STUDIO_MAX_ZIP_ENTRIES`.
- `--config <file>`: as above; the keys are `dry-run`, `check` and `output`.

## Page HTML (FR-S-05, library only)

`studio.page_html.render_page(body)` turns a Page or Assignment body into safe HTML. The preview route above uses it;
there is no preview tab yet.

- Headings, lists, links, tables, code, images, video and audio are kept. Media addresses stay as written (C-08).
- Scripts, styles, event handlers, frames, forms and addresses other than `http`, `https`, `mailto`, relative ones
  and `data:` images are removed (PRD SEC-05). `removed` lists what was taken out.
- For a graded assignment give `assignment_points`: the marking table is rendered as B1.3 requires. A missing or
  wrong table is listed in `problems`.
- The result is approximate: it is not how Moodle's theme will show the page.

## Building a `.mbz` (FR-S-06)

`studio.backup.build_mbz(folder, now=<unix time>, timezone="UTC")` turns a valid course package folder into the bytes of a
Moodle backup (`.mbz`) in the mode its `course.yaml` names, `full` or `sections-only` (below). It is a library call; the
build worker calls it for each queued build.

- **Format.** Moodle 5.3 only (decision 0017). The element names and their order come from decision 0028.
- **Activities.** Page, assignment (points, marking workflow, completion on submit, the submission types) and label. A section
  that waits for the previous task, or for a start date, gets Moodle's availability JSON.
- **Refused, by name, before anything is written:** a package with validation errors or a protected `idnumber`, an `h5p`
  activity (Release 5), a `url` activity (B1 does not say where its address comes from), a marking table that does not add up, assignments whose points do not add up to `total_points` (B1.2 rule 3, below), an
  unknown time zone and a character that XML cannot hold. A refusal names every problem found, not only the first.
- **The points total.** `validate_package` still lists B1.2 rule 3 as not checked, because B8.3's CK-03 variant
  (`total_points: 120`) has to stay a valid B1 package. So the build calls `contracts.course_rules.check_points_total`
  itself and refuses a package whose assignments are worth a different number than `total_points` (100 when it is absent),
  naming both numbers. Only assignments count. Agreed with the peer on #393 (16 December 2026). The checker rules now
  live in [libs/course_rules](../../libs/course_rules/README.md) (design item 10); this B1 rule stays in
  `libs/contracts`. The build does not call `run_rules`; validation of a stored version does.
- **Same input, same bytes.** The member order, owners, modes and gzip header carry nothing that changes between runs.
- **Time zone.** A `start_date` is midnight in the zone you give (default `UTC`); the lab's zone is not assumed.
- **No user data and no site address.** Users, enrolments, grades, logs and badges are written empty, and `original_wwwroot`
  is the placeholder `http://localhost`.

**Restore:** when this was written, Moodle's restore of the file was not verified; only the harness can show it (design row 16). Since then a
Studio-built file was restored by hand on the lab Moodle 5.3 on 21 December, and the harness restored Studio-built files on 21 and 22 December (25 of 25 role
tests); see `docs/releases/r2.md`. Not accepted by the guide yet.

**Undo:** the function only returns bytes, so there is nothing to undo. A caller that writes the file undoes it by deleting it.

### `sections-only` mode (FR-S-07, PRD B1.4)

A package whose `course.yaml` says `mode: sections-only` is built for an administrator to restore by **merging** into a
course made from the template. The file holds only the sections the package lists.

- **No section 0, no course completion criteria, no badge, no protected item.** The finished files are read again and the
  build is refused if any of those four is there (`studio/backup/protected.py`). This is the second check; the first is the
  validator, which already rejects a protected `idnumber` in either mode.
- **The template's protected section.** Set `STUDIO_PROTECTED_SECTION` to the number of the section your template keeps for
  its protected items. It has no default (design section 12 item 13): a wrong guess could write over the template's own
  section, so without it a `sections-only` build is refused and says so. A package section with that number is refused by
  name, not dropped. `full` mode does not use the setting.
- **A week that waits for a template task.** B1.2 requires `unlock.after` on every listed section, and the first one names an
  activity of the template, which the file does not hold. A backup cannot carry that rule (Moodle matches a rule to an
  activity of the file), so that section is written **without** it. `studio.backup.unlocks_outside_package(folder)` lists
  those sections, one sentence each, so the build can tell the administrator to set the rule in Moodle after the merge.
  The checker's CK-04 then checks it. Later weeks keep their rule, which names the previous week's task in the file.
- **`mode` argument.** `build_mbz(..., mode="sections-only")` refuses a package whose `course.yaml` names another mode.
- **Not built yet:** the build worker and `POST /api/packages/{id}/builds` still refuse `sections-only`. They are opened in
  a small follow-up, after the harness has shown that a file of this mode merges into the B8.1 template with its protected
  items, badge and completion criteria unchanged (design test row 500). Until then this mode is **built, not proved**.

### Practice items in a build (`h5p` entries, FR-S-12, slice 6a, Release 5 stretch)

- **Switch.** `STUDIO_PRACTICE_ENABLED` (default `false`; `compose.yaml` passes it to both Studio services, so a value in `.env` reaches the worker that builds). While it is off, a package with an `h5p` entry is refused by name,
  as in Release 2. While it is on, `build_mbz(..., practice_enabled=True)` writes an `h5pactivity` for the entry.
- **What is written.** The activity's own files (`module.xml`, `h5pactivity.xml`, `roles.xml`, `grades.xml`,
  `grade_history.xml`, `inforef.xml`), the `.h5p` file under `files/<first two characters of its sha1>/<sha1>`, its entry (and the
  folder entry that holds it) in `files.xml`, and the activity in `moodle_backup.xml` and the section's sequence. The activity
  has no grade item, no completion rule, and no user is named in `files.xml` (B7: practice is never graded).
- **What is refused.** A file that is not a zip holding `h5p.json`, and a file over 20 MB, each by activity and file name. The
  zip is listed, never unpacked. The file is copied as it is: Studio does not read or change what is inside it.
- **Not verified.** That Moodle 5.3 restores such a file. The writer follows a test-data backup of an H5P activity from the
  lab; a lab restore of a built `.mbz` comes first and is recorded in design 15.6. Reverse import reads the activity back
  (slice 6b, below).

## Reading a `.mbz` back into a package (FR-S-08, library only)

`studio.reverse.import_mbz(path, timezone="UTC", config=None, limits=None)` reads a Moodle backup and returns an
`ImportResult`: `files` (the package as `{path: text}`, `course.yaml` first, then `weeks/NN-<idnumber>.md`), `binary_files`
(the files that are not text, `{path: bytes}`: the `.h5p` of a practice item, empty for a backup with none) and a
`report`. It is a library call that **writes nothing**. `POST /api/imports` (below) queues a backup for the worker, which stores what it makes; the command `studio import-mbz` (above) writes it to
a folder. The library reads no environment variable itself (`Limits` carries the two limits; the defaults are 200 MB
unpacked and 5,000 entries).

- **What is brought in.** Pages, assignments, labels and practice items (below), with an `idnumber` a package accepts. Points come from the
  assignment's grade, `completion` is `submit`, the submission types are the ones switched on. A section keeps its number
  and title; its `idnumber` is left out (B1.2).
- **What is never dropped silently.** The report lists, each with the place and what to do: an item of another kind
  (`quiz`, `forum`, ...) or a web link (B1 has no place for its address); an item without a usable `idnumber`, or one used
  twice; items in the general section; a section with nothing to bring in; hidden items; files kept in Moodle (pictures
  are not imported, so their links break); what the build's cleaning would take out of a page; a start time that is not
  midnight; an unlock rule a package cannot say (the section is imported open and the rule is quoted); the slug, which
  Moodle does not store and is made from the short name.
- **Practice items (FR-S-12, slice 6b).** An `h5pactivity` comes back as an `h5p` entry with `graded: false` and its `.h5p`
  file in `binary_files` at `practice/<idnumber>.h5p`, byte for byte (the path is made from the idnumber, never from a name
  in the backup). It is read whatever `STUDIO_PRACTICE_ENABLED` says: that setting only decides whether such an entry can be
  built. The first pass keeps only `.xml` files; when the backup has such an activity, a second pass over the same archive
  keeps only the stored files they name, with the same limits and refusals. The file is kept only when the backup names it,
  the listed size is at most 20 MB, the bytes match the sha1 the backup lists, and it is a zip that holds `h5p.json` (listed,
  never unpacked; nothing inside it is read). Otherwise the activity is left out and named in the report, with what to do.
  The listed size must also be the file's real size. `studio import-mbz` and the import queue write the bytes into the
  package folder. A file made by someone else is kept as it is: its content type and libraries are not checked here.
- **One stored file, many activities.** Several activities can name the same stored file, and each gets its own path in
  the package, so a small backup could be written out many times over. `import_mbz` therefore adds up the practice files of
  the whole package and refuses the backup when they are more than a backup may unpack to (`Limits.max_unpacked_bytes`;
  `STUDIO_MAX_UNZIPPED_MB` for the command line and the queue, 200 MB by default). It does so before it returns, so
  `studio import-mbz` and the worker write nothing and the job fails with a sentence that names the backup, the size and the
  limit.
- **An activity's own access rule is not imported.** B1 has `unlock` on a section only, so a package cannot hold it. The
  report names the activity and shows the rule, so that it can be set on the section or again in Moodle.
- **Protected items** (`final-project`, `course-feedback` and the idnumbers a site adds) are left out and named (B1.4). The points of a left-out
  protected assignment are taken off the course total, when they are what makes it differ from the package's points.
- **Page text stays HTML.** Bodies already accept HTML, so a page is not converted to Markdown. It is read back the way a
  build reads it and listed when it does not come out the same. The marking table is the exception: it becomes the
  Markdown table of B1.3 and is read back to be sure it says the same.
- **The result is validated** with the shared package validator and the points-total rule (the same ones the build uses).
  Each finding is in the report as a `problem` with the item's idnumber, and `ok` is false. The package is still returned
  so it can be looked at and fixed.
- **A backup that cannot be read is refused, naming the file and the element:** not gzip or tar, a damaged archive, an
  entry that could leave the folder (`..`, an absolute path, a backslash), a link or special file, the same entry twice,
  more entries or more unpacked bytes than the limits (counted while it unpacks, not from the file's size), an `.xml` over
  20 MB, a missing or broken `moodle_backup.xml`, `course/course.xml`, section or activity file, an unknown time zone, or
  a backup with nothing in it Studio can bring in.
- **Learner data is never opened.** Only the files that describe the course are read; `users.xml`, enrolments and grades
  of people are not looked at. The first pass keeps only `.xml` entries in memory; the second keeps only the `.h5p` files of
  practice items, each at most 20 MB.

**Duplication, on purpose.** The checker has its own reader of backups. Studio does not import another module (module rule
5), so this one is separate and smaller. Both belong in `libs/` after Release 2; that needs the checker's owner.

**Not verified by an automated check:** the round trip of module rule 8 (package, build, restore, back up, import,
compare). The practice item's round trip (package, build, import, build again, same `.h5p` bytes) is a test of the library;
that Moodle 5.3 restores a built `.h5p` and writes one the same way when it is backed up is shown only in the lab. The tests build their backups with the Studio writer and change them by hand. A real export of Moodle 5.3+
(Build 20261030) was read back by hand on the lab on 19 and 21 December with the same structure, page and task text and
marking tables (`docs/releases/r2.md`); the guide has not accepted that. Only the harness in the lab can show the rest.

**Undo:** the function writes nothing, so there is nothing to undo.

## The build worker (FR-S-06, FR-S-09, OPS-10)

`python -m studio.worker` takes build jobs from the queue and writes the `.mbz`. It runs outside any web request, and
it can run on another host than the web service: the two share only the database and the package storage
(design section 3). The queue is the rows of `studio.build` (design section 12 item 12); no broker is added.

- **Taking a job.** The worker claims the oldest `queued` build with `FOR UPDATE SKIP LOCKED`, so two workers never
  take one row. It holds the build for `STUDIO_WORKER_LEASE_SECONDS` and renews that between the steps of a build.
  When the queue is empty it waits `STUDIO_WORKER_POLL_SECONDS`; after a job it looks for the next one at once.
- **A worker that stops.** Its build keeps `running` until the lease runs out, then another worker takes it. After 3
  takes the build is `failed` with a sentence that says so, so a package that kills its worker is not tried for ever.
  Keep the lease longer than one build takes: it is not renewed while a build is being written.
- **One build.** It reads the stored zip of the version the build names (not the newest one), checks it against the
  version's hash, unpacks it with the upload limits, and calls `build_mbz` with `STUDIO_BUILD_TIMEZONE` and the site's
  protected idnumbers. The file goes to the storage folder under `builds/<build id>/<start of its SHA-256>.mbz`, and
  the row records the path, the full SHA-256 and the size. A relative path only, never an address (C-08).
- **`generated` is not "restores".** A finished build has `state = generated` and `restore_state = pending`. Only the
  harness can show that Moodle 5.3 restores the file (module rule 1; design item 40), and nothing here sets
  `restore_state`. The download (Build routes above) says "not restore-tested" in the file name until it has.
- **A build that cannot be made** is `failed`, with the sentences of the refusal in `result` (every problem found, as
  `build_mbz` names them), and no file is stored. This covers a package with errors, a protected idnumber, an `h5p` or
  `url` activity, a stored zip that is missing, damaged or changed, and a `sections-only` build, which the worker still
  refuses until the merge test has passed (the build says so; the library builds it, see "`sections-only` mode" above).
- **Logs** name the build id and the outcome (`generated`, `failed`, `lost`). They never hold a path, the package text
  or the text of an error: a database that cannot be reached is logged by the error's class only.
- **Without `STUDIO_DATABASE_URL` and `STUDIO_STORAGE_ROOT`** the worker answers `/health` and takes no jobs, and
  says so once at start.

**The worker's database account.** Give the worker its own account (`STUDIO_DATABASE_URL` of the worker container),
not the web service's: it needs less. `test_a_build_runs_with_only_the_documented_grants` runs a build as a role with
only these lines, and `test_every_documented_worker_grant_is_needed` takes each in turn.

```sql
-- Run once, as the database owner. studio_worker is the account of the worker's STUDIO_DATABASE_URL.
GRANT USAGE ON SCHEMA studio TO studio_worker;
GRANT SELECT ON studio.package_version TO studio_worker;
GRANT SELECT ON studio.build TO studio_worker;
GRANT UPDATE (state, claimed_by, attempts, lease_expires_at, heartbeat_at, mbz_path, mbz_sha256, result, finished_at)
    ON studio.build TO studio_worker;
GRANT UPDATE (validation_state, validation_result, validation_claimed_by, validation_lease_expires_at, validation_attempts)
    ON studio.package_version TO studio_worker;
GRANT SELECT ON studio.import_job TO studio_worker;
GRANT UPDATE (state, result, claimed_by, attempts, lease_expires_at, finished_at, upload_removed)
    ON studio.import_job TO studio_worker;
GRANT EXECUTE ON FUNCTION studio.complete_import(uuid, text, uuid, text, text, text, jsonb) TO studio_worker;
```

### The import queue (FR-S-08, OPS-10)

The worker also takes backup imports from the rows of `studio.import_job`, with the same lease and 3 takes as a build.
It reads the stored upload, writes the package and finishes through `studio.complete_import`, which makes the package,
its audit entry and the job's `done` in one transaction, only for an import this worker holds; so the worker's account
still cannot create a package or write in `shared` on its own. The upload is removed after the import ends, done or
failed, and the row records it (`upload_removed`): if a worker stops in between, or the storage cannot delete the
file, a later poll of any worker removes it. One exception: if the database connection fails while an import is being
queued, so that it is unknown whether the job was committed, the upload is kept, because a queued job needs it. If the
job was not committed, its `imports/<id>/` folder has no row in `studio.import_job` and nothing removes it; an
administrator may delete such a folder.

**Upgrade.** Run migration `0005_import_queue` and add the grants above and the two `studio.import_job` grants of the web account
**before** starting the new code.
Without them each poll logs a failure and the worker waits between polls.

### Recording a restore result (FR-S-09, design item 40)

```powershell
python -m studio record-restore restore-<build id>-5.3.json --mbz <the file that was restored>
```

The harness (`checker integration --build-id`) writes the report. The command records `passed` or `failed` for the
build, with an audit entry. It refuses (exit 1) an unknown build, one without a file, a file whose SHA-256 is not the
build's, and an outcome that differs from one already recorded. `--dry-run` and `--check` write nothing (use one of them, not both: the command refuses both). **Undo:**
`python -m studio record-restore --undo --build-id <build id>` sets the build back to not yet restore-tested; the report
is not needed. Run it with `STUDIO_DATABASE_URL` set
to an account with these grants:

```sql
GRANT USAGE ON SCHEMA studio TO studio_recorder;
GRANT USAGE ON SCHEMA shared TO studio_recorder;
GRANT SELECT ON studio.build TO studio_recorder;
GRANT UPDATE (restore_state, restore_result) ON studio.build TO studio_recorder;
GRANT INSERT ON shared.audit_log TO studio_recorder;
```

**Not done, and not verified.**
- **A build that takes longer than `STUDIO_WORKER_LEASE_SECONDS` can be taken a second time.** The lease is renewed
  once before `build_mbz`, not while it runs. After 3 takes the build is `failed`. Set the lease longer than one build.
- A build is queued by `POST /api/packages/{id}/builds` (Build routes above); the command `studio build` makes one too,
  for a stored version.
- `sections-only` in the worker and the route (FR-S-07: the library builds it, they do not yet) is later.
- No worker ran on a second host. (A build was restored in Moodle by hand on 21 December and by the harness on 21 and 22 December: `docs/releases/r2.md`.)

**Undo.** Stop the worker (`docker compose stop studio-worker`): a running build keeps its lease and is taken again
when a worker starts, or failed after 3 takes. To remove one build, delete its `studio.build` row and the file named in
its `mbz_path`; earlier builds are untouched. A worker that dies between writing the file and recording it leaves a
file under `builds/<build id>/` that no row names: the folder name holds the build id, so an administrator can find and
delete it, and a retry writes under a new hash prefix, so nothing is overwritten. The migration `0002_build_lease` is
undone under Database below.

## Importing a Moodle backup over the web (FR-S-08)

`POST /api/imports` takes a `.mbz` as the raw body and queues it for the worker, for a mentor of the launch course or an
administrator. The checks and limits of the upload are those of creating a package from a zip (`STUDIO_MAX_UPLOAD_MB`,
CSRF token and Origin); the worker applies `STUDIO_MAX_UNZIPPED_MB` and `STUDIO_MAX_ZIP_ENTRIES`. `?slug=` names the
package; without it the slug made from the course's short name is used.

- **202:** `{"id", "state": "queued"}`, with an audit entry `import.request`.
- **`GET /api/imports/{id}`** (mentor of that course, or administrator): `{"id", "state", "messages", "result"}`.
  `state` is `queued`, `running`, `done` or `failed`. `done` has `result` = `{"package": {"id", "slug"}, "ok",
  "sections", "activities", "report"}`; the package is stored even when `ok` is false, so that it can be corrected, and
  `report` lists every item left out or changed, as `{kind, place, message}`. `failed` says why in `messages` (a file
  that is not a backup, a limit, a name that is taken); nothing is stored.
- **The worker must be running.** Without it an import stays `queued`.
- **Undo.** No route removes a package yet.
- **Measured** with synthetic backups on one Windows development machine, reading the backup only (`import_mbz`): up to
  130 s and 727 MB of peak memory at the limits (`docs/releases/r2.md`). That is why the import is a job (PRD OPS-10).
  Give the worker that much memory. Keep `STUDIO_WORKER_LEASE_SECONDS` as it is: the lease is renewed while a backup is
  read. Not verified: a real large course, or several imports at once.
- **Page:** "Import a Moodle backup" on the package list sends the file, waits for the worker, shows the counts and
  every item of `report`, links to the new package and reads the list again. Leaving the page stops the waiting, not the
  import: the package appears in the list when it is made.

## Validation of stored versions (FR-S-03, part)

Every new package version starts with `validation_state = queued`, whichever route stored it, and the build worker checks it
with the B1 rules of `libs/contracts` and then the checker's rules of `libs/course_rules` (design section 12 items 10
and 36: validation is queued, not run in the request).

- **States.** `queued`, `running`, `done`, `failed`. `done` means the rules ran, not that the package is good: the result is
  `{"ok", "errors", "not_checked", "rules_ran", "findings", "rules_not_checked"}`, each error and finding with its place,
  `idnumber`, message and fix hint. The checker's rules run only on a package that passes B1 (`rules_ran`); `ok` is true
  when there is no error and no finding. Without a template course, some rules (for example CK-07) are `not checked`. `failed` means it could not
  be checked (the stored file is missing or changed, or 3 workers stopped on it), with a sentence in `messages`.
- **Reading it.** `GET /api/packages/{id}/validation` answers `{"version", "state", "result"}` for the current version
  (`result` is null until there is one), for the same people as the package routes.
- **Page.** The package page shows the result: problems by activity with what to do, and what was not checked (folded,
  with its count). It asks again while the state is `queued` or `running`.
  A problem that names a page, assignment or label of the outline links to its edit form.
- **Worker.** Each poll takes one validation and one build. A version is held for `STUDIO_WORKER_LEASE_SECONDS`,
  renewed every third of that while the validation runs, so a long one is not taken by another worker; the lease of a
  worker that stopped runs out. A finished row names no worker.
- **Upgrade.** Migration `0003_version_validation` queues the versions that are already stored. The worker's account needs
  the new `UPDATE` grant listed above.
- **Not done.** A problem is not linked to the activity's edit form. FR-S-03 has not been accepted.

**Undo.** `down studio` undoes `0006_practice_draft` first (nothing else refers to it), then `0005_import_queue` (imports made stay as packages), then `0004_cli_build_access` (no row changes), then `0003_version_validation`: versions stay,
their results are lost. Stop the worker before it, and go back to the earlier code.

## Session and course access (FR-S-10)

Studio does no LTI itself. The LTI gateway (`libs/lti/gateway`) verifies the Moodle launch and sets the
`__Host-learnops-session` cookie; Studio asks the gateway about that cookie (`GET /lti/session?tool=studio`)
on every request except `/health` (SEC-02). `GET /api/session` returns the role and the course of the session
and nothing else (no name, email or cookie).

- **No cookie, or an ended session:** 401, "open Course Studio again from your course in Moodle".
- **A learner, or any role other than mentor and administrator:** 403 (EXT-07). The gateway refuses a learner
  first; Studio checks again.
- **Gateway down, too slow, not set up for Studio, or an answer that is not a B3 result for Studio:** 503 with a
  message. Studio never lets a request through when it cannot check it.
- **Courses:** `studio.course_access.check_package_access` lets a mentor reach only the packages of the course
  they launched from (by issuer plus context id in `shared.course_link`) and an administrator every course.
  The package routes below call it.
- **The course lookup:** `studio.db.PostgresCourseLinks` reads `shared.course_link` by issuer plus context id
  (STUDIO_DATABASE_URL). The connection is read-only, limited in time, and one short connection per lookup. A
  database that is not set or down gives a 503, never an allow; a slow one is cut off by the server's own limits (`connect_timeout`, `statement_timeout`). A server that goes silent after connecting is not cut off by the client in this version: that needs a client-side deadline, in a follow-up. `libs/lti` is the only writer of that table.
- **Checked by hand, not accepted by the guide:** Studio was launched from a Moodle course on the lab tools server on 21 December, and the
  checker owner checked the deployed launch on 22 December (a student is refused; a launch from a second course shows none of
  the first course's packages): `docs/releases/r2.md`. These are single manual runs. The gateway lists Studio as a tool
  (`Tool.STUDIO`, destination `STUDIO_APP_URL`).

**Undo:** unset `STUDIO_LTI_GATEWAY_URL` and `STUDIO_DATABASE_URL`. Studio then answers 503 on every route that needs
them, and `/health` still works. Nothing is stored.

## Install

Needs Docker with Compose, or Python 3.12 for running from source.

```bash
git clone https://github.com/narenccode/learnops.git
cd learnops
cp .env.example .env        # .env is ignored by Git and must never be committed
```

From source, in a virtual environment (Linux, macOS or WSL):

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

## Configure

Only environment variables are read (PRD OPS-02). They are listed in `.env.example`; none is a secret.

| Variable | Meaning | Default |
|---|---|---|
| `STUDIO_LOG_LEVEL` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `INFO` |
| `STUDIO_WEB_PORT` | Port on the tools host. Compose publishes it on `127.0.0.1` only | `8000` |
| `STUDIO_WORKER_POLL_SECONDS` | How long the worker waits when the queue is empty | `5` |
| `STUDIO_WORKER_LEASE_SECONDS` | How long a worker holds a build before another may take it. Longer than one build takes | `60` |
| `STUDIO_BUILD_TIMEZONE` | The time zone in which a section's `start_date` is a midnight (an IANA name such as `Asia/Kolkata`) | `UTC` |
| `STUDIO_PROTECTED_IDNUMBERS` | Comma-separated idnumbers a site adds to `final-project` and `course-feedback` (PRD B1.4); used by `studio validate` and by builds | empty |
| `STUDIO_PROTECTED_SECTION` | The section number (1 or more) the template keeps for its protected items (PRD B1.4); a `sections-only` build refuses a package section with this number | empty: a `sections-only` build is refused |
| `STUDIO_PRACTICE_ENABLED` | `true` or `false`. FR-S-12 (Release 5, design 15.5). While `false`, a build refuses a package that has an `h5p` entry, naming it. While `true`, the build writes an `h5pactivity` for it. Any other value stops the service with a message naming the variable | `false` |
| `STUDIO_PRACTICE_QUESTIONS` | Questions, exercises or scenes a practice draft asks the model for when the request gives no `count` (FR-S-12, slice 3b). A whole number from 1 to 10; anything else stops the service. A scenario always asks for at least 3 | `3` |
| `STUDIO_PRACTICE_RETENTION_DAYS` | Days after which a dropped or failed practice draft is deleted (FR-S-12, slice 3b). A whole number from 1 to 365; anything else stops the service | `30` |
| `STUDIO_WORKER_HEALTH_PORT` | The worker's `/health` port, inside its container only | `8001` |
| `STUDIO_LTI_GATEWAY_URL` | Address of the LTI gateway, `http` or `https`, no user name, query or fragment. Empty: every route that needs a session answers 503 | empty |
| `STUDIO_LTI_GATEWAY_TIMEOUT_SECONDS` | How long Studio waits for the gateway | `5` |
| `STUDIO_STORAGE_ROOT` | Folder where packages are kept (libs/media_storage, prefix `STUDIO_STORAGE`). **No default**, so Studio never shares Video's folder. Unset: packages cannot be stored | none |
| `STUDIO_STORAGE_STORAGE` | `local` only in Release 2; `s3` is refused (design section 12 item 29) | `local` |
| `STUDIO_DATABASE_URL` | PostgreSQL address (`postgresql://`). **It holds a password: set it in your own `.env`, never in the repository.** It is never printed or logged. Empty: routes that need the database answer 503 | empty |
| `STUDIO_DATABASE_TIMEOUT_SECONDS` | How long Studio waits to connect and for one query | `5` |
| `GATEWAY_BASE_URL` | The address users open (the gateway's own setting). A save is accepted only from a page there (the `Origin` check). Empty: every save answers 503 | empty |
| `STUDIO_MAX_UPLOAD_MB` | The largest zip a mentor can upload (SEC-05). Decided by owner and peer (section 12 item 30) | `50` |
| `STUDIO_MAX_UNZIPPED_MB` | The most a zip may hold once unpacked | `200` |
| `STUDIO_MAX_ZIP_ENTRIES` | The most files a zip may hold | `5000` |

A wrong value stops the service with exit code 2 and one log line that names the variable and says what
to set instead. The worker takes no command-line arguments and refuses any (exit code 2) without
repeating their text; it has no `--dry-run`, `--check` or `--config` yet. If its health port is already
taken, it stops the same way and says which variable to change. All log lines, uvicorn's included, are
JSON.

## The text of one activity, and a preview of unsaved text (FR-S-01, FR-S-05)

`GET /api/packages/{id}/activities/{idnumber}` returns the Markdown body of one activity of the current version
(`body`), with its `type`, `title`, `points`, week (`section`), `has_body`, and the `version` number it belongs to,
which a later save names. The activity is found by `idnumber`; two activities with the same idnumber are refused
(422) instead of guessed. It has the same checks as the outline route and reads only `course.yaml` and that
activity's file. A body that is missing, larger than 1 MiB or not text is refused (422), saying which file.

`POST /api/render` takes `{"text": "...", "assignment_points": 25}` (the points are optional, for a graded
assignment) and returns `{html, problems, removed}` with the same cleaning as the week preview. **Nothing is
stored**, and no package is read. It needs the mentor or administrator role and the CSRF token and Origin of any
change (SEC-09). Because the render is plain Python and takes longer than linearly on some inputs (400 KB of `[`
took 11 s on a reviewer's machine), **the text is capped at 64 KB** (413 names the limit; a page body is a few KB)
and **at most two renders run at once** in a service: the next one is refused at once with 429 and a message that says
to wait a few seconds. A text with a lone surrogate (valid JSON that cannot be written as UTF-8) is a 400. The text
is never logged. (The week preview reads a stored body of up to 1 MiB and has the same cost; that is not changed here.)

## Pages (front end, PRD C1; UI-01 to UI-07, part)

The editor's pages are React and TypeScript (strict), built with Vite to static files in
`modules/studio/frontend/`. They mirror the setup of Video's pages (same tools, same pinned lock file, same
licence check). **This first slice has the setup, the session and two screens:** the package list
(`GET /api/packages`) with an Open link, and a package page (`GET /api/packages/{id}`) with its version and a
download of the zip (`/api/packages/{id}/export`). **The outline** (`#/packages/<id>/outline`,
`GET /api/packages/{id}/outline`) lists the weeks and their activities (kind, idnumber, points). Each activity
has **Up and Down buttons**, named by the item, so it can be moved with the keyboard alone: the pressed button
keeps focus, the new place is announced to a screen reader, and the first and last items cannot go further. **The
changed order is only held in the page for now** (it says so, and has a button to put the first order back):
saving is the `PUT` route that is not written yet, so the order is lost when the page is left. Moving whole weeks is
not built (week numbers are part of the file). **The week preview** (`#/packages/<id>/weeks/<n>`,
`GET /api/packages/{id}/preview/{n}`) shows each activity as a learner would see it, in a frame that runs no script
(`sandbox` with no permissions) and has a title naming the item. The problems of an activity are listed with what to
fix (and the row of a marking table), and what the cleaning removed is named. It shows the **stored** version. **The
item form** (`#/packages/<id>/activities/<idnumber>`, opened by the **Edit** link of each activity in the outline)
has a plain Markdown box (`GET /api/packages/{id}/activities/{idnumber}`), a **Write / Preview** switch
(`POST /api/render`, which shows the text in the box, saved or not, in the same no-script frame, with the problems and
what was removed) and a **Save** button (`PUT /api/packages/{id}/activities/{idnumber}?base=<n>`, the Markdown as
plain text, with the CSRF token). `base` is the version the text was opened at; after a real change it becomes the new
version, and after "nothing changed" it stays. A **409 `version_conflict`** shows the service's message, keeps the
author's text in the box, stops further saves and offers to reload; every other refusal shows the service's own
message. Unsaved changes are named. **Leaving asks first:** closing or reloading the tab uses the browser's own question, and a move inside Studio (a link, the header, the browser's Back button) asks in the page and, if you stay, puts the address back and keeps the text. An assignment without points is previewed as ungraded (the service checks a marking table only when points are sent). A preview answer that arrives after the text changed is ignored. **Not done:** the two protected items (final project, course feedback) still open in the form and the save refuses them with its own message; the outline does not hide Edit for them. A text over 1 MiB (counted in bytes)
is not sent. An activity with no text file shows no box. The idnumber is percent-encoded in addresses and requests.
**Not built:** autosave (design item 17 is a proposal). The validation result of a package is shown on the package page
(#539); build and download have their own screen, below. **The builds screen** (`#/packages/<id>/builds`, opened from the package page)
asks for a `full` build (`POST /api/packages/{id}/builds`), lists every build newest first with its state and restore
result (`GET`, older ones a page at a time), reads again every 3 seconds while one is queued or running, and links to
the download only when the service says `downloadable`. It has no `sections-only` choice (the service refuses that
mode) and no last-good-version mark. **The save route is `narenccode/learnops#462`** (merged); if the service refuses a save, the form shows the service's
message.

**Uploading a package** (FR-S-02): under the package list, a form takes a name and a zip file, sends the zip as the
body of `POST /api/packages?slug=<name>` with the CSRF token, and opens the new package. A refusal shows the
service's message and keeps the form. Moodle backups (`.mbz`) cannot be uploaded from the page yet.

```powershell
cd modules/studio/frontend
npm ci --ignore-scripts      # exactly what package-lock.json says, no install scripts
npm run dev                  # local page with reload
npm run lint; npm run typecheck; npm run format:check; npm test; npm run build
```

- **Headers (SEC-05):** everything under `/app/` is sent through `libs/page_server`, with `nosniff`, `no-referrer`
  and a content security policy for the service's own scripts and styles only. A preview frame takes the policy
  over, so it also allows the frame's one style block (by its hash), `style` attributes (a table cell's alignment)
  and images written as data. An image from another site is not loaded in a preview.
- **Serving:** `studio-web` serves the built files at `/app/` when `STUDIO_STATIC_DIR` names the folder (the
  Docker image sets it). All links are relative, so a path prefix in front of the service works. The launch
  address should end in `/app/`; `/app` without the slash is answered with a relative redirect (308 to `app/`), so
  a prefix and https set by the proxy in front are kept.
- **Session:** the pages read `lti/session` of the gateway for the CSRF token and send it as `X-LearnOps-CSRF`
  on every change (SEC-09). Reads need no token.
- **Docker:** a Node stage builds the pages from the lock file; the final image holds only the built files.
- **Strings** are all in `src/strings.ts` (UI-07), including the page title and the message for a browser
  without JavaScript.
- **Packages** are pinned exactly; the licence check of #366 runs on this lock file. **CI:** the `checks` job runs
  `npm ci`, the vulnerability scan, format check, lint, type check, tests and build for these pages, as it does for
  Video's.
- **Checked by hand on the lab, 21 and 22 December (single runs, not accepted by the guide):** the Docker build, the pages against a running service,
  and a real launch from Moodle. The package list loaded in 244 and 264 ms (UI-06).
- **NOT VERIFIED:** a browser at the UI-02 sizes (375x812; 1366x768 at 100, 125 and 150 %; 683x768), keyboard use and a screen
  reader (UI-03), and the load time of the pages other than the package list.

## The practice tasks (FR-S-12, slice 2, Release 5 stretch)

Part of FR-S-12, not all of it. `studio/practice/tasks.py` registers three model tasks through the
model interface, one per kind of practice item: `studio_practice_question_set`,
`studio_practice_drag_and_drop` and `studio_practice_branching`. Their prompts are
`libs/model_interface/prompts/studio_practice_<kind>/v1.md`. `studio/practice/checks.py` refuses an answer
a schema cannot catch: repeated answers, items, targets or steps, and a branching scenario that cannot be
played (a missing start or target, an ending with choices, a node nobody can reach, no reachable ending).
A refusal names the item by its number and never repeats the model's text.

`max_items` is the most questions, exercises or scenes (nodes) a draft may hold. A schema cannot know the
request, so `checks.check(kind, output, max_items)` refuses a longer answer first, saying how many came
back and how many were asked for. A scenario needs three scenes at least, so a request for one or two
is refused before the model is called; the other kinds accept 1 to 10.

**What is not built yet:** nothing calls these tasks, nothing is stored, and there is no route, page or
setting. So there is nothing to switch on: `STUDIO_PRACTICE_ENABLED` and the other variables of design
15.7 arrive with the slice that first needs them (3b). AI output is a draft: a mentor approves each
item before anything reaches learners (C-09). No `.h5p` file is written here (slice 5).

**Try it** (no model is called; the fake provider answers):

```
pytest modules/studio/tests/practice
```

The Studio image now copies `libs/model_interface` (which holds the prompts). That is the only change
to the image. Undo: revert the pull request; no data, table or setting was added.

## The practice drafts (FR-S-12, slice 3, Release 5 stretch)

Part of FR-S-12, not all of it. Migration `0006_practice_draft` adds the table `studio.practice_draft` (design 15.4):
one row is one set of practice items of one kind (`question_set`, `drag_and_drop` or `branching`) for one week of a
package. `studio/practice/card.py` turns a model answer into the review card, a list of items a mentor keeps or drops
(a branching scenario is one item, kept or dropped whole). `studio/practice/store.py` creates a draft, moves it from
`queued` to `drafting` to `ready` (or `failed`), records a mentor's choice on one item, and deletes dropped and failed
drafts after a number of days. A step works only from the state before it, and the answer is checked against the draft's
own kind and `max_items` before it is saved.

**What is not built yet:** a page for the cards, the review routes (edit, keep, drop, regenerate), approving a set into a package version, the preview, and the writers for
drag-and-drop and branching scenarios. The worker step that makes a draft and the routes that ask for and read drafts are below.

**Try it** (the card tests need no database; the SQL tests need an empty PostgreSQL 16 database):

```
pytest modules/studio/tests/practice/test_practice_card.py
TEST_DATABASE_URL=postgresql://... pytest modules/studio/tests/practice/test_practice_draft_sql.py
```

**Undo.** `down studio` drops the table and nothing else (see Database below). Revert the pull request for the code.

## The practice queue (FR-S-12, slice 3b-i, Release 5 stretch)

Part of FR-S-12, not all of it. Everything here is off unless `STUDIO_PRACTICE_ENABLED=true` (the default is `false`): with
it off the worker takes no draft and a site behaves as in Release 2. The routes that queue a draft are in the next section.

**The worker.** `studio.practice.queue` is polled after the other queues. It takes the oldest `queued` draft with a lease
that a long step keeps renewing, so one that stopped is taken again after the lease runs out and failed after 3 takes (as
imports are). It reads the **text of that one week** from the stored version (below), asks the model through
`libs/model_interface` with the task of the draft's kind (slice 2), checks the answer (`checks.py`) and saves it as the
card, or fails the draft with a sentence. A fault in the step itself is not caught: it is logged by its class, the row
keeps its lease and a later poll takes it again.

- **The claim:** a worker holds a draft by its name and the take it was given (`attempts`). Saving the card and failing
  the draft both check that claim in the same statement, so a worker whose lease ran out, and whose draft another
  worker (or it, later) took again, writes nothing: it records `lost` in the log, and the draft stays with its new
  holder. A failure is never written over another worker's claim.
- **What is sent to the model:** the week's title and the page and label text of that section (found by its `idnumber`,
  the week slug), as plain text with control characters removed, at most 30,000 characters (cut at a line end). Not another
  week, not an assignment, nothing about learners. The package text is data, not instructions: the prompt says so.
- **Lab model only.** Practice drafts never add hosted-model spending: if the worker is set to a hosted provider the draft
  is failed with a sentence before any call. Set `MODEL_PROVIDER=local` (and `MODEL_LOCAL_URL`, `MODEL_NAME`) on the
  worker, as for Video. `compose.yaml` passes the four `MODEL_*` variables to the worker only; the web service calls no model.
- **Call log.** Every model call is logged to `shared.model_calls` (provider, model, time, tokens, cost; never the prompt or
  the answer), on a connection of its own, as Video does. Nothing a model wrote goes into any other log.
- **Retention.** Drafts that were dropped, or failed, are deleted `STUDIO_PRACTICE_RETENTION_DAYS` days after they were
  made (checked once an hour).

**Settings.** `STUDIO_PRACTICE_QUESTIONS` (default 3, 1 to 10): items a draft asks for when the request gives no `count`.
`STUDIO_PRACTICE_RETENTION_DAYS` (default 30, 1 to 365). A value outside its range stops the service and the sentence names
the variable. Both are in `.env.example` and `compose.yaml`.

**The database.** Migration `0007_practice_draft_queue` adds `claimed_by`, `attempts`, `lease_expires_at` and `failure` to
the table. The web account asks and reads; the worker's account takes, saves, deletes old drafts and logs the model call.
This is the least each needs;
`test_every_documented_practice_grant_is_needed` takes each line away in turn and checks that the flow then fails. These
lines are in addition to the two lists above:

```sql
-- Run once, as the database owner, after the lists above.
GRANT SELECT ON studio.practice_draft TO studio_app;
GRANT INSERT (package_id, package_version_id, week_slug, kind, max_items, requested_by_iss, requested_by_sub)
    ON studio.practice_draft TO studio_app;
GRANT UPDATE (card, state, reviewed_by_iss, reviewed_by_sub, reviewed_at)
    ON studio.practice_draft TO studio_app;
GRANT SELECT ON studio.practice_draft TO studio_worker;
GRANT DELETE ON studio.practice_draft TO studio_worker;
GRANT UPDATE (state, card, prompt_version, provider, model, claimed_by, attempts, lease_expires_at, failure)
    ON studio.practice_draft TO studio_worker;
GRANT USAGE ON SCHEMA shared TO studio_worker;
GRANT INSERT, SELECT (id) ON shared.model_calls TO studio_worker;
```

The worker's account gets `shared.model_calls` only for the call log; it still has no other access to `shared`. The web
account's three lines are for the routes below: the `INSERT` asks for a draft, the `UPDATE` (five columns, none of the queue's
or the model's) is the mentor's review. With it the web account can change a draft's card and state; it still cannot
touch who asked, what was asked, or where the draft came from.

**Try it** (the settings and week tests need no database; the queue and grant tests need an empty PostgreSQL 16 database):

```
pytest modules/studio/tests/practice/test_practice_settings.py modules/studio/tests/practice/test_practice_week.py modules/studio/tests/practice/test_practice_worker.py
TEST_DATABASE_URL=postgresql://... pytest modules/studio/tests/practice/test_practice_queue_sql.py modules/studio/tests/practice/test_practice_grants_sql.py
```

**Not done on a lab.** Migration `0007` (and `0006`) is not applied to any lab database, and no real model has drafted a
set: every test uses the fake model. Applying a migration to a lab database needs the guide's yes first.

**Undo.** `down studio` removes the queue columns first (the drafts stay), then the table (see Database below). Take the
grant lines above back with `REVOKE`. Revert the pull request for the code, or leave `STUDIO_PRACTICE_ENABLED` unset.

## The practice routes (FR-S-12, slice 3b-i, Release 5 stretch)

Part of FR-S-12, not all of it. Off unless `STUDIO_PRACTICE_ENABLED=true`: with it off every route here answers 404, as if
the feature did not exist (EXT-05). The worker step that makes the draft is in the section above.

**Asking.** `POST /api/packages/{id}/practice-drafts` with a JSON body `{"week": "wk-01", "kind": "question_set"}` (and
optionally `"count": 3`) queues a draft of the package's **current** version and answers 202 with `{"id": ..., "state":
"queued"}`. `week` is the `idnumber` of a section of the package (the week slug, EXT-06); `kind` is `question_set`,
`drag_and_drop` or `branching`; `count` is 1 to 10, and 3 to 10 for `branching`. It needs a session, the mentor or
administrator role, the CSRF token and the Origin of the page (a learner is refused, EXT-07), and a package of the
launch course. The request is recorded in the audit log in the same transaction (`practice.request`, OPS-06), and if that
entry cannot be written nothing is queued. The week is not looked up in the request: if the package has no such week, the
draft is `failed` with a sentence that names it.

**Reading.** `GET /api/packages/{id}/practice-drafts` lists a package's drafts (id, week, kind, state, count, number of
items, failure, time); `GET .../{draft_id}` adds the card (one entry per question, exercise or scenario, exactly as
`studio/practice/card.py` makes them, for a mentor to read as text) and which prompt, provider and model made it. A
failed draft carries `failure`: what happened and what to do, never model text. A draft of another package is a 404.

**Reviewing** (slice 3b-ii). A mentor goes through a `ready`, `kept` or `dropped` draft one item at a time, and may change her
mind. The body names the item by the id in the card (`i1` and so on), never by position:

| Route | Body | What it does |
|---|---|---|
| `POST .../practice-drafts/{draft_id}/keep` | `{"item_id": "i1"}` | Marks the item `kept` |
| `POST .../practice-drafts/{draft_id}/drop` | `{"item_id": "i1"}` | Marks the item `dropped` |
| `PATCH .../practice-drafts/{draft_id}` | `{"item_id": "i1", "content": {...}}` | Replaces the item with the whole new `content`; the item goes back to `pending`, so she must keep it again |

Each answers 200 with the draft as `GET` gives it. The set's own state follows from its items (`kept` when one is kept, `dropped`
when all are, else `ready`), and the mentor and the time are recorded. An edit is checked exactly as a model answer is: the
schema of the kind, then the checks for repeated answers and (for a scenario) reachable scenes, and no more items than were asked
for. One that does not fit is refused with 400, saves nothing, and names the **field** that does not fit, never its text. A draft
or item that is not there is 404; a draft that is queued, drafting, failed or approved is 409, with a sentence that says which
state it needs. The body is at most 4,096 bytes for `keep` and `drop`, and 32,768 for an edit (413 above that).

The same checks as the other write routes apply: practice on, a session, the mentor or administrator role, the CSRF token and
the Origin, a package of the launch course, and a draft of that package (another package's draft is a 404). **The reviewer is the
session's user, never a name in the body.** Each choice is recorded in the audit log in the same transaction (`practice.keep`,
`practice.drop`, `practice.edit`, OPS-06) with the package, draft, item id, kind and week; never any text of the item. If the entry
cannot be written, the choice is not saved (503).

**Not done.** Regenerate and approve are later slices; nothing here packs an item into a course. No page shows these routes
yet (the review cards come in a later slice), and nothing has been tried on a lab.

**Try it** (no database needed; the request and review tests need an empty PostgreSQL 16 database):

```
pytest modules/studio/tests/practice/test_practice_web.py modules/studio/tests/practice/test_practice_card.py
TEST_DATABASE_URL=postgresql://... pytest modules/studio/tests/practice/test_practice_requests_sql.py modules/studio/tests/practice/test_practice_review_sql.py modules/studio/tests/practice/test_practice_draft_sql.py modules/studio/tests/practice/test_practice_grants_sql.py
```

**Undo.** Revert the pull request, or leave `STUDIO_PRACTICE_ENABLED` unset; no draft is made and nothing else changes. Take the
web account's `UPDATE` line back with `REVOKE UPDATE (card, state, reviewed_by_iss, reviewed_by_sub, reviewed_at) ON
studio.practice_draft FROM studio_app;`. No migration changes, so there is nothing to run down.

## Run

```bash
docker compose up --build
```

Compose has no database and no gateway: run the migrations (Database below), then set in `.env`:

- `STUDIO_DATABASE_URL`: an address the containers can reach (`localhost` there is the container itself);
- `STUDIO_LTI_GATEWAY_URL` and `GATEWAY_BASE_URL`: without them every request that needs a session, and every
  save, is refused.

The web service and the worker share the volume `studio-packages` at `/srv/learnops-studio`; Compose sets the two
`STUDIO_STORAGE_` variables itself. `docker compose down` keeps the volume, `down -v` deletes every package file.
Back it up together with the database. To copy it out: `docker compose cp studio-web:/srv/learnops-studio ./backup`.

From source (run from `modules/studio`, two terminals):

```bash
PYTHONPATH=../../libs uvicorn studio.web:create_app --factory --no-access-log --port 8000
python -m studio.worker
```

## Check

```bash
curl http://127.0.0.1:8000/health
```

Expected: `{"status":"ok","service":"studio-web","version":"0.1.0"}`. The worker answers the same route,
with `"service":"studio-worker"`, inside its own container; Compose uses it as the container health check
(`docker compose ps` shows `healthy`). To check the code, run from the repository root:

```bash
pytest modules/studio/tests
```

Logs are one JSON object per line on standard output, with `request_id`, `user`, `course` and `action`.
`user` and `course` are set from the gateway session, and are empty on `/health` and when there is no session. Query strings, headers, file contents and
exception text are never logged.

## Database

Studio's tables are `studio.package`, `studio.package_version`, `studio.build`, `studio.import_job` and
`studio.practice_draft` (`modules/studio/migrations/`). The shared runner applies them, after the shared tables, with the account in
`DATABASE_URL` ([libs/db_migrate](../../libs/db_migrate/README.md)):

```bash
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate up --check
```

The SQL tests run only when `TEST_DATABASE_URL` names an empty PostgreSQL 16 database. They are skipped
otherwise. CI's `database` job runs them against PostgreSQL 16 and fails if one is skipped, so a change to a
migration is proved there; run them yourself against a throwaway database before you push.

**Undo.** Each `down studio` undoes the newest Studio migration. The first one undoes `0006_practice_draft`: it drops the
table of practice drafts and nothing else (the drafts in it are lost; the `.h5p` files of approved items live in the package
versions' storage and stay). The next one undoes `0005_import_queue`: it drops the
import jobs and `studio.complete_import`; packages that imports made stay, and a waiting upload stays under `imports/` in
the storage folder. The next one undoes `0004_cli_build_access`: it removes the
view and function `studio build` uses. The next one undoes `0003_version_validation`: it removes the
validation columns and keeps every row. The one after undoes `0002_build_lease`: it removes the
queue's columns and keeps every row (put the workers away first). Going up again (`up studio`) works with builds in the
table: the two checks that a running build has an owner and a lease and that a generated one has its hash are added
`NOT VALID`, so rows from before the rollback, which lost those columns, are kept as they are and only new or changed rows
are checked. What to do with those rows: a `running` row has no lease any more, so no worker takes it again; set it to `failed`
(`UPDATE studio.build SET state = 'failed' WHERE id = ...`). A `generated` row cannot be changed, and that includes the
restore result that a later pull request records, until its hash is back: set `mbz_sha256` to the SHA-256 of the file
named by its `mbz_path`, in the same update as the change. `test_after_a_rollback_an_old_running_row_is_failed_by_hand_and_a_generated_one_needs_its_hash`
runs both.
The fifth one undoes `0001`, which **deletes every
package, version and build row**. Back the database up first (the whole of it, so that the dump can be restored, as above):

```bash
pg_dump --file=learnops-backup.sql "$DATABASE_URL"
PYTHONPATH=libs python -m db_migrate down studio --dry-run
PYTHONPATH=libs python -m db_migrate down studio   # 0004: the command's view and function
PYTHONPATH=libs python -m db_migrate down studio   # 0003: the validation columns
PYTHONPATH=libs python -m db_migrate down studio   # 0002: the queue's columns
PYTHONPATH=libs python -m db_migrate down studio   # 0001: every Studio table
```

## Undo

Stopping Studio keeps its data: the packages are rows in the database and zips in `STUDIO_STORAGE_ROOT` (with
Compose, the volume `studio-packages`). To stop it:

```bash
docker compose down
```

To remove the images too: `docker compose down --rmi local`. Nothing outside the containers is changed.
The database undo is under Database above, and deleting a package or its files is under "Undo" of the stored
packages, of the route that creates one and of the route that saves an activity. Later pull requests add more routes; their undo steps are added with them.
