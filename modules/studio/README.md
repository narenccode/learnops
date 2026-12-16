# Course Studio (module 1)

Writes a course as text, checks it, and builds a Moodle backup (`.mbz`) that the administrator restores
with Moodle's own Restore. Specification: PRD §C1. Design: [docs/design/studio.md](../../docs/design/studio.md).

**Status: skeleton only (Release 2, work in progress).** Today the module has a web service that answers
`GET /health`, a build worker that starts and waits, JSON logging, configuration, and two libraries: one that reads and
writes course package zips and one that turns a page body into HTML (neither reachable from the service yet). It has **no editor,
no stored packages, no LTI sign-in and no builds yet**. Its database tables exist (see Database), but no service reads or
writes them yet. The worker takes no jobs. Nothing here reads or changes Moodle.

## Course package zips (FR-S-02, library only)

`studio.package_zip` turns a course package folder (B1.1) into a zip and back. No route or command calls it
yet; `studio.package_store` (below) uses it to keep versions.

- `import_zip(archive, target)` unpacks into a new or empty folder and returns the B1 validation report. A
  package with B1 errors is unpacked, so that it can be corrected. `course.yaml` may be at the top of the zip
  or inside its one folder.
- `export_zip(folder, archive)` writes sorted entries with fixed dates, so the same files give the same bytes
  (with the same zlib). It does not validate the package.
- `.git`, `__MACOSX` and `.DS_Store` are left out both ways. Empty folders are not kept.
- A zip is refused, and nothing is left behind, when it is not a zip or is damaged, has a password, holds a
  link or an unsafe or colliding file name, or is over a limit (PRD SEC-05).
- Limits, not yet decided (design section 12 item 30): 50 MB zip, 200 MB unpacked, 5000 files, 1024 bytes and 20 levels in one name.

**Assumption (SEC-05):** uploaded files are not scanned for viruses.

**Undo:** delete the folder or zip that was written. Nothing else is changed.

## Stored packages and versions (FR-S-02, library)

`studio.package_store` keeps a course's packages: rows in `studio.package` and `studio.package_version`, and one
zip per version in the storage folder. Only the three read routes below call it; nothing writes through a route yet. The Studio image now copies `libs/media_storage`
and `libs/media_paths`; **no image was built**, so that is checked only by a test that reads the Dockerfile.

- `create_package(connection, store, course_link_id, slug, folder, author)` stores `folder` as version 1.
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
  `not_found`, `storage_failed`, `database_unavailable`) and a message for the mentor.
- The functions take an open psycopg connection in autocommit mode. Database accounts and grants are still
  undecided (design section 12), so the same `STUDIO_DATABASE_URL` serves reads and writes for now.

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

**Not verified:** the SQL ran on PostgreSQL 16 in a throwaway container on one machine, not in CI; the
Studio image was not built; two Studio services sharing one folder over a network share was not tried.

## Package routes that read (FR-S-02, FR-S-10)

Three routes, for a mentor of the course or an administrator. A learner is refused (403, EXT-07) before
anything is read. They need a gateway session, `STUDIO_DATABASE_URL` and `STUDIO_STORAGE_ROOT`; without the
last two they answer 503 and say which to set. Nothing is written: the database connection is read-only.

| Route | Answer |
|---|---|
| `GET /api/packages` | The packages of the **launch course**, by name, each with its current version (`number`, `content_hash`, `created_at`) or `null` if it has none. An administrator gets the launch course too. A course that is not in `shared.course_link` is 403 `course_not_linked`. |
| `GET /api/packages/{id}` | The same fields for one package. |
| `GET /api/packages/{id}/export` | The current version as the zip that was stored, `attachment; filename="<name>-v<number>.zip"`. The zip is checked against its saved SHA-256 first; a copy that no longer matches is never sent. |

- **Another course's package:** 403 `other_course` for a mentor; an administrator reaches any package. An id
  that does not exist, or is not a lower-case hyphenated UUID, is 404 `not_found`.
- **The answers hold no author, no storage key and no course link.** An author's `sub` means nothing to a mentor.
- **A package with no version** opens with `current: null` and has nothing to export (404).
- **Database or storage down:** 503 "try again in a minute"; a stored zip that no longer matches its hash is 500
  and tells the mentor to ask the LearnOps administrator, who can restore the packages from the backup.
- **The download** is copied to a folder of its own under the tool host's temporary folder and removed when the
  answer has been sent, or at once if the copy fails.
- **Not done:** the routes that write (create, import a zip, save a version), the upload limits that go with
  them, validation on save, and the preview and the editor. No route is run against a live Moodle launch.

**Undo:** nothing is stored by these routes, so there is nothing to undo; unset `STUDIO_STORAGE_ROOT` or
`STUDIO_DATABASE_URL` and they answer 503.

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
- **`--config` is not offered yet.** Design and PRD OPS-05 ask for it, but the reader (decision 0020) lives inside
  `modules/checker` and shared code belongs in `libs/`. **OPS-05 is therefore not met for this command.** It comes when the
  reader is shared.
- Only `validate` exists. `build` and `import-mbz` come with their own pull requests.

**Undo:** nothing to undo; the command only reads.

## Page HTML (FR-S-05, library only)

`studio.page_html.render_page(body)` turns a Page or Assignment body into safe HTML. There is no preview route or
tab yet, and the Docker image does not carry `libs/` yet, so it runs from source only.

- Headings, lists, links, tables, code, images, video and audio are kept. Media addresses stay as written (C-08).
- Scripts, styles, event handlers, frames, forms and addresses other than `http`, `https`, `mailto`, relative ones
  and `data:` images are removed (PRD SEC-05). `removed` lists what was taken out.
- For a graded assignment give `assignment_points`: the marking table is rendered as B1.3 requires. A missing or
  wrong table is listed in `problems`.
- The result is approximate: it is not how Moodle's theme will show the page.

## Building a `.mbz` (FR-S-06, library only)

`studio.backup.build_mbz(folder, now=<unix time>, timezone="UTC")` turns a valid course package folder into the bytes of a
Moodle backup (`.mbz`) in `full` mode. It is a library call: no job, no build record, no route and no command yet.

- **Format.** Moodle 5.3 only (decision 0017). The element names and their order come from decision 0028.
- **Activities.** Page, assignment (points, marking workflow, completion on submit, the submission types) and label. A section
  that waits for the previous task, or for a start date, gets Moodle's availability JSON.
- **Refused, by name, before anything is written:** a package with validation errors or a protected `idnumber`, an `h5p`
  activity (Release 5), a `url` activity (B1 does not say where its address comes from), `sections-only` mode (FR-S-07), a
  marking table that does not add up, assignments whose points do not add up to `total_points` (B1.2 rule 3, below), an
  unknown time zone and a character that XML cannot hold. A refusal names every problem found, not only the first.
- **The points total.** `validate_package` still lists B1.2 rule 3 as not checked, because B8.3's CK-03 variant
  (`total_points: 120`) has to stay a valid B1 package. So the build calls `contracts.course_rules.check_points_total`
  itself and refuses a package whose assignments are worth a different number than `total_points` (100 when it is absent),
  naming both numbers. Only assignments count. Agreed with the peer on #393 (16 December 2026); if the rule moves into
  `libs/course_rules` (design item 10), the call moves with it.
- **Same input, same bytes.** The member order, owners, modes and gzip header carry nothing that changes between runs.
- **Time zone.** A `start_date` is midnight in the zone you give (default `UTC`); the lab's zone is not assumed.
- **No user data and no site address.** Users, enrolments, grades, logs and badges are written empty, and `original_wwwroot`
  is the placeholder `http://localhost`.

**Not verified:** that Moodle restores the file. Only the harness can show that (design row 16). It will also show whether
`.ARCHIVE_INDEX` is required, whether the availability JSON needs a `nodeUID`, and whether the placeholder address is accepted.

**Undo:** the function only returns bytes, so there is nothing to undo. A caller that writes the file undoes it by deleting it.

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
- **Not done:** the gateway must list Studio as a tool (`Tool.STUDIO`, a separate pull request to `libs/lti`),
  and nothing here was run against a launch from a live Moodle.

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
| `STUDIO_WORKER_POLL_SECONDS` | How often the worker wakes up | `5` |
| `STUDIO_WORKER_HEALTH_PORT` | The worker's `/health` port, inside its container only | `8001` |
| `STUDIO_LTI_GATEWAY_URL` | Address of the LTI gateway, `http` or `https`, no user name, query or fragment. Empty: every route that needs a session answers 503 | empty |
| `STUDIO_LTI_GATEWAY_TIMEOUT_SECONDS` | How long Studio waits for the gateway | `5` |
| `STUDIO_STORAGE_ROOT` | Folder where packages are kept (libs/media_storage, prefix `STUDIO_STORAGE`). **No default**, so Studio never shares Video's folder. Unset: packages cannot be stored | none |
| `STUDIO_STORAGE_STORAGE` | `local` only in Release 2; `s3` is refused (design section 12 item 29) | `local` |
| `STUDIO_DATABASE_URL` | PostgreSQL address (`postgresql://`). **It holds a password: set it in your own `.env`, never in the repository.** It is never printed or logged. Empty: routes that need the database answer 503 | empty |
| `STUDIO_DATABASE_TIMEOUT_SECONDS` | How long Studio waits to connect and for one query | `5` |

A wrong value stops the service with exit code 2 and one log line that names the variable and says what
to set instead. The worker takes no command-line arguments and refuses any (exit code 2) without
repeating their text; it has no `--dry-run`, `--check` or `--config` yet. If its health port is already
taken, it stops the same way and says which variable to change. All log lines, uvicorn's included, are
JSON.

## Run

```bash
docker compose up --build
```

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
`user` and `course` stay empty until LTI sign-in exists. Query strings, headers, file contents and
exception text are never logged.

## Database

Studio's tables are `studio.package`, `studio.package_version` and `studio.build`
(`modules/studio/migrations/`). The shared runner applies them, after the shared tables, with the account in
`DATABASE_URL` ([libs/db_migrate](../../libs/db_migrate/README.md)):

```bash
PYTHONPATH=libs python -m db_migrate up --dry-run
PYTHONPATH=libs python -m db_migrate up
PYTHONPATH=libs python -m db_migrate up --check
```

The SQL tests run only when `TEST_DATABASE_URL` names an empty PostgreSQL 16 database. They are skipped
otherwise, and CI has no database yet.

**Undo, which deletes every package, version and build row.** Back the database up first (the whole of it, so
that the dump can be restored, as above):

```bash
pg_dump --file=learnops-backup.sql "$DATABASE_URL"
PYTHONPATH=libs python -m db_migrate down studio --dry-run
PYTHONPATH=libs python -m db_migrate down studio
```

## Undo

The skeleton keeps no data, so undoing it is stopping it:

```bash
docker compose down
```

To remove the images too: `docker compose down --rmi local`. Nothing outside the containers is changed.
The database undo is under Database above. Later pull requests add stored packages; their undo steps are
added here with them.
