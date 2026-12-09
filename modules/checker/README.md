# Course Checker (PRD C2, Release 1)

**State:** the commands and their options exist, and **only `diff` is built**: `checker check` reads no input
and produces no report yet. A run that is not a dry run exits with `2`, so it can never be mistaken for a passed
check. Rules CK-03 to CK-06 and CK-09 to CK-13 exist as a library (`checker.rules.run_rules`, which
takes a B2 course model read with `checker.rules.parse_model`); no command calls them yet.
`checker.builders.build_package_model` builds that model from a Course Studio package (FR-C-01); the
`.mbz` builder is not built yet.

## Compare two course models

```bash
PYTHONPATH=modules/checker:libs python -m checker diff before.json after.json [--json]
```

Exit `0` = no difference, `1` = a difference or an item that could not be matched, `2` = a file could not be
read or is not a valid course model. The report also lists what was not compared and why. It changes nothing,
so there is nothing to undo. B2 holds no body text, marking-table rows or submission types, so a change there
is not seen.

## Install

Python 3.12. From the repository root, in a virtual environment:

```
pip install -r requirements.txt -r requirements-dev.txt
```

## Run

There is no installable package yet, so the module folder goes on the Python path (Linux shell):

```
PYTHONPATH=modules/checker python -m checker --help
PYTHONPATH=modules/checker python -m checker check <input> --dry-run
```

| Command | What it will do | Requirement |
|---|---|---|
| `checker check <input> [--reference-model <path>] [--as-of <date>]` | Check a package or `.mbz` | FR-C-03, FR-C-04 |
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

## Check

```
python -m pytest modules/checker
MYPYPATH=libs:modules/checker mypy --strict modules/checker/checker
```

## Undo

Nothing to undo: the skeleton only reads the `--config` file and prints. The undo commands
(`checker integration --undo`, `checker runs delete`) are parsed but not built (design §6.3).
