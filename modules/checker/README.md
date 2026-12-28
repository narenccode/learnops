# Course Checker (PRD C2, Release 1)

**State:** `checker check` (a Course Studio package folder or a `.mbz` backup) and `checker diff` are
built. The other commands exit with `2`, so one that did nothing is never mistaken for a passed check.
The rules are a shared library, [libs/course_rules](../../libs/course_rules/README.md) (`run_rules`, which takes
a B2 course model read with `parse_model`).
`course_rules.build_package_model` builds that model from a Course Studio package (FR-C-01), and
`checker.builders.build_mbz_model` from a Moodle backup. It holds the backup's XML in memory while it reads, up to the unpacked-size limit (500 MB by default).

## Compare two course models

```bash
PYTHONPATH=modules/checker:libs python -m checker diff before.json after.json [--json]
```

Exit `0` = no difference, `1` = a difference or an item that could not be matched, `2` = a file could not be
read or is not a valid course model. The report also lists what was not compared and why. It changes nothing,
so there is nothing to undo. B2 holds no body text, marking-table rows or submission types, so a change there
is not seen.

`checker.report` turns those results into a text report and JSON (FR-C-04, design §3.6): errors and
`not checked` are both counted, and only an error finding gives exit code `1`. `checker check` prints it;
the mentor page shows the same findings.

## Install

Python 3.12. From the repository root, in a virtual environment:

```
pip install -r requirements.txt -r requirements-dev.txt
```

## Run

There is no installable package yet, so the module folder goes on the Python path (Linux shell):

```
PYTHONPATH=modules/checker python -m checker --help
PYTHONPATH=modules/checker:libs python -m checker check <input> --dry-run
```

| Command | What it will do | Requirement |
|---|---|---|
| `checker check <package-folder or .mbz> [--json] [--as-of <date>] [--target-points <number>]` | Check a course package folder or a Moodle backup; text or JSON report; exit `0` no error finding, `1` an error finding, `2` could not run (including a backup that cannot be read). Needs `SITE_TIMEZONE`; a backup is limited by `CHECKER_MAX_UNPACKED_MB` and `CHECKER_MAX_ARCHIVE_ENTRIES`. A backup holds no target for graded points: give it with `--target-points`, or CK-03 is `not checked` (never a pass). `--reference-model` follows | FR-C-03, FR-C-04 |
| `checker diff <model-a> <model-b>` | Compare two course models | FR-C-05 |
| `checker roles` | Run the role tests | FR-C-06, FR-C-07 |
| `checker integration --backup <file.mbz>` or `--undo <run-id>` | Run the harness, or undo a run | FR-C-08 |
| `checker runs delete <run-id>` | Delete a stored run | FR-C-04, FR-C-06 |

## Configure

`check` needs `SITE_TIMEZONE`; the settings of the other commands are named in their sections and in
`.env.example`. Every command takes (PRD OPS-05):

- `--dry-run`: print what would be done; read no input and change nothing. Exit `0`.
- `--check`: read-only status; exit `0` = OK, `1` = problems found, `2` = error. Until a command is built it exits `2`.
- `--config <file>`: YAML whose keys are option names (`input`, `reference-model`, `as-of`, `model-a`,
  `model-b`, `undo`, `run-id`, `dry-run`, `check`; each command accepts only its own). Command-line values win.
  Unknown or repeated keys, empty values and wrong types are refused with exit `2`. Never put a secret in it
  ([decision 0020](../../docs/decisions/0020-cli-config-file-and-precedence.md)).

`--dry-run` and `--check` together are refused.

## Role expectations (FR-C-07)

One YAML file per course says what each role must see and must not see:
[`expectations/b8-2-sample-course.yaml`](expectations/b8-2-sample-course.yaml), checked against
[`schemas/role-expectations.v1.schema.json`](schemas/role-expectations.v1.schema.json). Every one of the
five roles needs both kinds of check on all three screen profiles (`phone`, `laptop`, `half-screen`); an
entry without `screens` counts for all three. A file with an unknown key, a wrong type, a YAML alias or more
than 64 KiB is refused.

## Role tests (FR-C-06)

Needs the three [test accounts](#test-accounts-fr-c-06), and `CHECKER_ARTEFACT_DIR` (a folder outside the repository).

```
PYTHONPATH=modules/checker python -m checker roles --expectations modules/checker/expectations/b8-2-sample-course.yaml --dry-run
PYTHONPATH=modules/checker python -m checker roles --expectations <file> --check
PYTHONPATH=modules/checker python -m checker roles --expectations <file> --course <lab course shortname>
PYTHONPATH=modules/checker python -m checker runs delete <run-id>
```

The run signs in as the three test accounts and, in a visible window, as you (the administrator, by hand). Then
it opens the course page as each of the five roles (the visitor without signing in) at five window sizes: 375×812;
1366×768 at 100 %, 125 % and 150 % zoom; 683×768. That is 25 checks. No data is changed on the lab (the sign-in of the
three test accounts is a login form post). A text in `must_see` has to be visible; a text in `must_not_see` must be nowhere in the page, a
collapsed menu included. A check that fails is tried once more, then fails with a screenshot. A `must_not_see`
text that no page of the run showed is reported as "not proven" (a typo would otherwise pass).

`results.json` and the screenshots go to `CHECKER_ARTEFACT_DIR/role-runs/<run-id>/`. They hold neither the lab
address nor a password, but a screenshot can show the test accounts' names: do not share them. `--check` reads the
expectations file and the record file and asks the lab's login page whether it answers; it opens no browser and
signs nothing in (`python -m checker.accounts --check` tests the accounts). Exit codes: `0` all passed, `1`
something failed, was not proven or is missing, `2` error. **Undo:** `checker runs delete <run-id>` removes one run's
folder; with `--check` it exits `1` while the folder exists. The database row of design 5.2 comes with the checker's
database; until then a run is the folder. CI runs imitation pages only. Lab runs on Moodle 5.3+, run and reported by
the module owner, on a course restored from the B8.2 sample backup: 11 December 2026, 25 of 25 (after one expectation
fix); 15 December 2026, over https with the lab's certificate authority, three runs: 24 of 25 twice (one timeout each),
then 25 of 25 once the runner waited up to 60 seconds for a step and read a page once its content was loaded.

## Integration harness (FR-C-08, version 1)

Needs what the role tests need, `SITE_TIMEZONE`, and a `.mbz` backup of the B8.2 sample course.

```
PYTHONPATH=libs:modules/checker python -m checker integration --backup <file.mbz> --dry-run
PYTHONPATH=libs:modules/checker python -m checker integration --check
PYTHONPATH=libs:modules/checker python -m checker integration --backup <file.mbz>
PYTHONPATH=libs:modules/checker python -m checker integration --undo <run-id>
```

**A backup that Course Studio built (FR-C-08, FR-S-06).** Add `--build-id <id>`, the id on the Studio build page
(1 to 64 letters, digits, dots, dashes or underscores). The check stage then reads that backup instead of the sample
package (a backup the checker cannot read fails the check stage; the restore still runs), and the build stage is
`pass` only when the backup restored. The run folder gets `restore-<id>-5.3.json` with four fields: `build_id`,
`moodle_version` (`5.3`), `outcome` (`passed` or `failed`) and `message`. Studio records it with its own command; the
harness never opens Studio's database (design item 40). A result is written only when the backup restored or Moodle itself refused it (its own error notification was on
the page). If the harness itself fails (a timeout, a missing control, no course id), no file is written, the build
stays pending in Studio and the run says so: run it again. The error notification Moodle shows is not yet seen on
the real lab; until a deliberately broken backup is run there, only the known notification styles count as a refusal.
Without `--build-id` the build stage stays "not run".

You sign in as administrator in the window that opens. The run first checks the committed B8.2 sample package, or the
given backup with `--build-id` (`check.json`; an error finding fails the run), then restores the backup into a **new** course
(`TMP-R1-h-…`), enrols the learner account as Student and the mentor account as Teacher, runs the role tests on
it (default: the B8.2 expectations) and writes `report.json` and `report.txt` to
`CHECKER_ARTEFACT_DIR/integration/<run-id>/`. Stages that cannot run are listed as "not run": the Studio
build without `--build-id`, and a smoke test whose command is not set (below). `CHECKER_HARNESS_TIMEOUT_SECONDS` (default
1800) is how long to wait for one restore page. Exit codes: `0` every stage that ran passed, `1` a stage failed,
`2` error. **Undo:** `--undo <run-id>` deletes exactly the courses in that run's record, then the run's files and
role run; with `--check` it exits `1` while the run is there. A course it cannot delete is named, and the run is
kept. CI runs imitation pages only. Lab runs on Moodle 5.3+, run and reported by the module owner, on the branch
before merge: 11 December 2026, before the check stage was added (restore, enrol, 25 of 25 role checks, `--undo`);
15 December 2026, over https with the temporary merged-baseline backup: check, restore, enrol and role tests passed
and the run was undone. Not yet run on the merged code.

**Module smoke tests (FR-C-08).** They do not depend on the earlier stages: they run even when the restore or
the role tests failed (Grading then has no restored course unless `GRADING_SMOKE_COURSE` is set, and is
"not run"). After the role tests the harness runs Grading's and Video's own smoke commands,
taken from `CHECKER_GRADING_SMOKE_COMMAND` and `CHECKER_VIDEO_SMOKE_COMMAND`, for example
`python -m video.smoke`, or a `docker compose exec` line that passes each variable by name (`-e VIDEO_SMOKE_SESSION`,
never `-e VIDEO_SMOKE_SESSION=<value>`). The command is split into words and started without a shell. Each stage is
`pass`, `fail` or `not run` as the command reports it; a command that cannot start, runs longer than
`CHECKER_HARNESS_TIMEOUT_SECONDS` or gives no readable result is `fail`. The result line is saved as
`smoke-<name>.json`; other output is not kept. **For now you sign in for them yourself:** set `VIDEO_SMOKE_SESSION`
and `GRADING_SMOKE_SESSION` from a mentor launch, and for Grading set `GRADING_SMOKE_COURSE` to the course of that
launch (without it the restored course's id is used, which that session cannot open). **Undo:** each module's smoke
test documents its own; `--undo` does not remove what they made. Lab run on the branch, 28 December 2026
(`integration-20261228T094840Z-e7b972`): check, restore, enrol, 25 of 25 role checks and the Video smoke test passed, then the
run was undone; the Grading smoke test was not run (no command set).

## Test accounts (FR-C-06)

The role tests use three fixed accounts (learner, mentor, non-member) with fictional names. A visitor needs no
account; for the administrator, you sign in yourself. Install once (Ubuntu; the second line asks for your
password to add system libraries):

```
pip install -r requirements.txt -r requirements-dev.txt
playwright install --with-deps chromium
```

Set `CHECKER_MOODLE53_URL` and `CHECKER_TEST_ACCOUNTS_FILE` (a path outside the repository). If the lab uses
https with its own certificate authority, also set `CHECKER_LAB_CA_FILE` to the CA file the guide sent you
(outside the repository; never printed). Python then trusts that file only, and Chromium is told to accept
chains that contain that CA's public key. Then from the root:

```
PYTHONPATH=modules/checker python -m checker.accounts --dry-run
PYTHONPATH=modules/checker python -m checker.accounts
PYTHONPATH=modules/checker python -m checker.accounts --check
PYTHONPATH=modules/checker python -m checker.accounts --remove
```

The record file holds the test passwords. On Linux and macOS only your user can read it (mode 600); on
Windows it is not restricted this way, so keep it in a folder only you can open.

Creating and removing open a window where an administrator signs in; `--check` needs no administrator.
**Undo:** `--remove` deletes only accounts whose recorded password still signs in; `--remove --check` exits `1`
while any is recorded. Exit codes: `0` OK, `1` something missing or left, `2` error.
Lab run on Moodle 5.3+ (8 December 2026, run and reported by the module owner): create, a second create,
`--check`, `--remove`, `--remove --check` and create again behaved as described. CI runs imitation pages only.

## Check

```
python -m pytest modules/checker
MYPYPATH=libs:modules/checker mypy --strict modules/checker/checker
```

## Mentor web API (FR-C-09)

```powershell
$env:PYTHONPATH = "modules/checker;libs"; uvicorn checker.web:create_app --factory --no-access-log --port 8020
```

Settings: `CHECKER_DATABASE_URL`, `CHECKER_UPLOAD_DIR`, `CHECKER_LTI_GATEWAY_URL`, `GATEWAY_BASE_URL`,
`SITE_TIMEZONE`, and optionally `CHECKER_MAX_UPLOAD_MB`, `CHECKER_LTI_GATEWAY_TIMEOUT_SECONDS`. The
database account needs the checker's own tables and `INSERT` on `shared.audit_log`.

Routes (a Proposal, following Course Studio's `/api/...` style): `GET /health`, `GET /api/session`,
`GET /api/runs`, `GET /api/runs/{id}`, `POST /api/runs` (multipart field `backup`, a `.mbz`, with the
`X-LearnOps-CSRF` header). Each mentor sees only the runs of the course they launched from. A file that a failed request left in the upload folder is removed at a later upload, once it is
an hour old and no waiting run names it. Nothing limits how many uploads a course may have
waiting, and each can be as large as `CHECKER_MAX_UPLOAD_MB`. Undo: stop
the process. The page is described under [Mentor page](#mentor-page-fr-c-09). Not built: package zip uploads,
role-test results, the reference model for CK-07.

## Stored runs

`checker.runs` keeps check runs in the `checker` schema; the mentor web API and the worker use it (FR-C-09).
Create the table with `PYTHONPATH=libs python -m db_migrate up`
(`libs/db_migrate`). `python -m db_migrate down checker` removes it **and every stored run**.

## Undo

`checker runs delete <run-id>` removes one role run; `checker integration --undo <run-id>` removes what one
harness run made (design §6.3); `python -m checker.accounts --remove` deletes the test accounts. The other
commands change nothing.

Nothing to undo: `checker check` only reads the package and prints.

## Mentor page (FR-C-09)

`modules/checker/frontend` (React) shows the upload form, the report grouped by severity and the
course's earlier checks. Build it with `npm ci && npm run build` in that folder and set
`CHECKER_STATIC_DIR` to its `dist`; the web service then serves it at `/app/`. It accepts a `.mbz`
only. Not yet: a Studio package zip, and the role-test matrix.

### Deploy

`docker compose up checker-web checker-worker` (root `compose.yaml`) builds the page and runs the web
service on `127.0.0.1:8050` and the worker. First apply the `checker` migrations
(`libs/db_migrate`) and give the service its own database account (decision 0024). Put a reverse
proxy with https in front, register the tool in Moodle and set the gateway's `CHECKER_APP_URL`.
Undo: stop the two services; `python -m db_migrate down checker` removes the tables and their data.

## The check worker (FR-C-09, part)

`PYTHONPATH=modules/checker:libs python -m checker.worker` takes the queued runs of `checker.run`
one at a time, checks the uploaded backup, stores the report and deletes the upload. It needs
`CHECKER_DATABASE_URL` and `CHECKER_UPLOAD_DIR`. `--once` stops when the queue is empty, `--check`
tests the settings and the table, `--dry-run` does nothing. It has no undo of its own. Each finished
run is written to the audit log, so the database account also needs `INSERT` on `shared.audit_log`.

Limits today: only `.mbz` uploads (a package zip needs the shared zip reader), and a run whose
worker was killed stays `running`. So does one whose result the database could not take (the worker
exits with 2), and its upload is deleted by then.
