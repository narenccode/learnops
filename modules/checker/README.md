# Course Checker (PRD C2, Release 1)

**State:** the commands and their options exist, but **no command is built yet**: no input is read and no
report is produced. A run that is not a dry run exits with `2`, so it can never be mistaken for a passed
check. Rules CK-03 to CK-06 and CK-09 to CK-13 exist as a library (`checker.rules.run_rules`, which
takes a B2 course model read with `checker.rules.parse_model`); no command calls them yet.
`checker.builders.build_package_model` builds that model from a Course Studio package (FR-C-01), and
`build_mbz_model` from a Moodle backup. It holds the backup's XML in memory while it reads, up to the unpacked-size limit (500 MB by default).

`checker.report` turns those results into a text report and JSON (FR-C-04, design §3.6): errors and
`not checked` are both counted, and only an error finding gives exit code `1`. No command calls it yet,
and there is no web report yet.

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
| `checker check <package-folder> [--json] [--as-of <date>]` | Check a course package; text or JSON report; exit `0` no error finding, `1` an error finding, `2` could not run. Needs `SITE_TIMEZONE`. `.mbz` input and `--reference-model` follow | FR-C-03, FR-C-04 |
| `checker diff <model-a> <model-b>` | Compare two course models | FR-C-05 |
| `checker roles` | Run the role tests | FR-C-06, FR-C-07 |
| `checker integration [--undo <run-id>]` | Run the harness, or undo a run | FR-C-08 |
| `checker runs delete <run-id>` | Delete a stored run | FR-C-04, FR-C-06 |

## Configure

No environment variable is read yet. Every command takes (PRD OPS-05):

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

Needs the three test accounts above, and `CHECKER_ARTEFACT_DIR` (a folder outside the repository).

```
PYTHONPATH=modules/checker python -m checker roles --expectations modules/checker/expectations/b8-2-sample-course.yaml --dry-run
PYTHONPATH=modules/checker python -m checker roles --expectations <file> --check
PYTHONPATH=modules/checker python -m checker roles --expectations <file> --course <lab course shortname>
PYTHONPATH=modules/checker python -m checker runs delete <run-id>
```

The run signs in as the three test accounts and, in a visible window, as you (the administrator, by hand). Then
it opens the course page as each of the five roles (the visitor without signing in) at five window sizes: 375×812;
1366×768 at 100 %, 125 % and 150 % zoom; 683×768. That is 25 checks. It only reads: nothing is submitted or changed
on the lab. A text in `must_see` has to be visible; a text in `must_not_see` must be nowhere in the page, a
collapsed menu included. A check that fails is tried once more, then fails with a screenshot. A `must_not_see`
text that no page of the run showed is reported as "not proven" (a typo would otherwise pass).

`results.json` and the screenshots go to `CHECKER_ARTEFACT_DIR/role-runs/<run-id>/`. They hold neither the lab
address nor a password, but a screenshot can show the test accounts' names: do not share them. `--check` reads the
expectations file and the record file and asks the lab's login page whether it answers; it opens no browser and
signs nothing in (`python -m checker.accounts --check` tests the accounts). Exit codes: `0` all passed, `1`
something failed, was not proven or is missing, `2` error. **Undo:** `checker runs delete <run-id>` removes one run's
folder; with `--check` it exits `1` while the folder exists. The database row of design 5.2 comes with the checker's
database; until then a run is the folder. CI runs imitation pages only. Lab run on Moodle 5.3+ (11 December 2026,
run and reported by the module owner): all 25 checks passed on a course restored from the B8.2 sample backup.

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

## Undo

Nothing to undo: `checker check` only reads the package and prints. The undo commands
(`checker integration --undo`, `checker runs delete`) are parsed but not built (design §6.3).
