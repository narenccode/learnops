# learnops

Open-source AI tools for course authoring, quality checks, grading and video, built beside an unmodified Moodle and BigBlueButton.

- Specification: [docs/PRD.md](docs/PRD.md)
- New here: [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)
- How pull requests are reviewed: [docs/REVIEW-PROCESS.md](docs/REVIEW-PROCESS.md)
- How a release is frozen: [docs/RELEASING.md](docs/RELEASING.md); Release 0 notes: [docs/releases/r0.md](docs/releases/r0.md)
- Rules for every contributor: [CLAUDE.md](CLAUDE.md). LearnOps never modifies Moodle or BigBlueButton.

## What Release 0 is

Release 0 is the **foundation** (PRD §D1): the shared contracts (`contracts/`), the shared libraries
`libs/contracts` and `libs/media_paths`, the test data sets (`testdata/`, B8), and the repository, CI and
coding standards. **There is no running service in Release 0**: no web application, no database and no
`docker compose` file yet, so there is nothing to start. The modules arrive in later releases (PRD §D1).
Some later-release libraries are already on `main` (`libs/moodle_ws`, `libs/model_interface`,
`libs/speech_eval`) and one limited demo (`modules/video/demo`); they are not part of the Release 0 freeze.
Release 0 is **not frozen until the guide tags it** (`r0-v1.0`).

## Requirements

- Python **3.12** (`.python-version`). Use Linux, macOS or WSL: the CI runs on Ubuntu, and a few path tests
  cannot pass on Windows (see `libs/contracts/README.md`).
- `git`. `ffmpeg` and `ffprobe` only for the video demo tests (`requirements-video-demo.txt`).
- Node is not needed in Release 0 (`.nvmrc` is for the later front end).

## Install

```bash
git clone https://github.com/narenccode/learnops.git
cd learnops
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
```

Runtime packages are in `requirements.txt`, development and CI packages in `requirements-dev.txt`, and
the video demo's in `requirements-video-demo.txt`; each is pinned with its licence as a comment.

## Configure

Nothing needs configuring to run the commands below. When code reads configuration, it reads only
environment variables, never a file in Git:

```bash
cp .env.example .env     # then edit .env; it is ignored by Git and must never be committed
```

`.env.example` lists every variable with a placeholder (`CHANGE_ME`) or a safe default. Two things to know:

- `SITE_TIMEZONE` has no default in code. A course model built from a course package needs it (an IANA name
  such as `Asia/Kolkata`, not an offset).
- The Moodle sites, tokens and LTI values are for the lab. Never put a real token or password in a file, a
  test, a log or a commit message. Moodle 4.5 is not tested (decision 0017: Moodle 5.3 only), but
  `libs/moodle_ws` still has a `moodle45` site name, so its variables stay in `.env.example`.

## Run

Run from the repository root. Every command below only reads files (or writes into a folder you name) and
supports `--dry-run` or `--check` where it has options.

```bash
# Validate every contract example against its schema (read-only; --check and --dry-run do the same)
python libs/contracts/validate_examples.py

# Demo: the B1 course package validator on the B8.2 sample course
python scripts/demos/demo_d5_course_input.py --check

# Demo: the same validator as `checker check` (--json, --dry-run, --check, --config; decision 0020)
python scripts/demos/demo_d2_course_package_checker.py check testdata/b8-2-sample-course/package --check

# Demo: media paths and the lesson manifest (no media, no network)
PYTHONPATH=libs python -B modules/video/demo/paths_demo.py

# Fetch the B8.1 template course backup from its GitHub release and check its SHA-256
python testdata/b8-1-template-course/download.py --dry-run     # shows what it would do, writes nothing
python testdata/b8-1-template-course/download.py               # downloads it (the .mbz is not committed)
python testdata/b8-1-template-course/download.py --check       # verifies a file that is already there: run the plain download first, or it exits 2 ("does not exist")
```

Using the libraries from Python (the B1 package validator, the B2 model checks, `media_paths`) is described in
`libs/contracts/README.md` and `libs/media_paths/README.md`. The Course Checker, Course Studio, grading
assistant and video pipeline are **not** part of Release 0.

## Check

The main checks the CI runs on every pull request (`.github/workflows/ci.yml`; the CI also runs the `video-demo` job with ffmpeg, see `requirements-video-demo.txt`):

```bash
pip install pre-commit mypy                                    # CI installs these two outside requirements-dev.txt
SKIP=no-commit-to-branch,gitleaks pre-commit run --all-files   # format, lint, secret check (gitleaks runs in CI)
python -m mypy libs                                            # types for the shared libraries
python libs/contracts/validate_examples.py                     # contract examples
python -m pytest -q                                            # unit, contract and data-set tests
python -m pytest -q .github/scripts/tests                     # the CI's own script tests
pip-audit -r requirements.txt -r requirements-dev.txt -r requirements-video-demo.txt   # known vulnerabilities
```

Everything above must pass. A test that is skipped is reported with its reason (`-rs`); a skip is not a pass.
The Release 0 security and dependency record is [docs/release-0/security-review.md](docs/release-0/security-review.md).

## Undo

Release 0 installs nothing outside the repository folder (apart from `pre-commit`'s own cache of hook environments in your home folder, normally `~/.cache/pre-commit`, which you can delete) and changes no database, service, Moodle or
BigBlueButton.

- Remove the Python environment: `deactivate; rm -rf .venv`.
- Remove what you generated: the downloaded `testdata/b8-1-template-course/*.mbz`, a `processed-lessons/`
  folder (video demo output), `__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`. They are all
  ignored by Git.
- Remove your configuration: delete `.env`.
- To undo a change you made in Git, revert your own commit on your own branch; never rewrite `main`.

## Where things are

| What | Where |
|---|---|
| Specification | `docs/PRD.md` |
| Design documents | `docs/design/<module>.md` |
| Decisions | `docs/decisions/` |
| Traceability | `docs/traceability.md` |
| Contracts | `contracts/*.schema.json`, `contracts/*.md`, `contracts/examples/` |
| Test data | `testdata/README.md` (large files by download script) |
| Release 0 notes and records | `docs/releases/r0.md`, `docs/release-0/` |
