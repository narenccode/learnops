# learnops

Open-source AI tools for course authoring, quality checks, grading and video, built beside an unmodified Moodle and BigBlueButton.

- Specification: [docs/PRD.md](docs/PRD.md)
- New here: [docs/GETTING-STARTED.md](docs/GETTING-STARTED.md)
- How pull requests are reviewed: [docs/REVIEW-PROCESS.md](docs/REVIEW-PROCESS.md)
- How a release is frozen: [docs/RELEASING.md](docs/RELEASING.md); notes: [Release 3](docs/releases/r3.md), [Release 2](docs/releases/r2.md), [Release 1](docs/releases/r1.md), [Release 0](docs/releases/r0.md)
- Rules for every contributor: [CLAUDE.md](CLAUDE.md). LearnOps never modifies Moodle or BigBlueButton.

## What Release 3 is

Release 3 is the **video** release, the Video service (PRD §C4). A mentor uploads a lecture recording, or a
BigBlueButton recording is taken in, and the service makes a 720p video, captions, chapters and a slide index on the
college's own computers. The mentor checks the draft, approves it and pastes a video snippet into a Moodle Page.

| Part | What it does |
|---|---|
| Upload | Resumable upload of a recording, up to 4 GB |
| Processing | Transcode, captions from speech, chapters, slide thumbnails, `lesson.json`; a summary if `FEATURE_SUMMARIES` is on |
| Review | Edit chapter titles, approve or discard, process again. AI output stays a draft until a mentor approves it |
| Snippet | A plain player with captions, pasted into a Moodle 5.3 Page |
| BigBlueButton intake | Optional service that takes in published recordings |
| Care of files | Remove and restore a lesson, retention, backup and restore, a smoke test |

Partial: learners get the video and captions only, not the chapters, slides or summary (the learner player is Release
6). Processing is slow without a GPU, and the 90-minute target was met by a small margin, on a looped recording, with a
condensed chapters input. What was run on the lab, what was not, and the other limits are in the
[Release 3 notes](docs/releases/r3.md). The release is **not frozen until the guide tags it** (`r3-v1.0`).

## What Release 2 is

Release 2 is the **course building** release, Module 1, Course Studio (PRD §D1). A mentor writes a course as a folder of text files, or reads one from a Moodle backup, checks it, and gets a Moodle 5.3 backup (`.mbz`) that the administrator restores with Moodle's own Restore:

| Part | What it does | Needs a Moodle site? |
|---|---|---|
| `studio validate` | Checks a course package (folder or zip) against the course-package contract (B1) | No |
| `studio build` | Writes a Moodle 5.3 `.mbz` from a package. `--check` and `--dry-run` write nothing. A real build keeps a record, so it needs Studio's database | Only to restore the result (your own test copy) |
| `studio import-mbz` | Reads a Moodle backup into a course package folder and lists what it left out or changed | No |
| Studio pages | Upload a package or a backup, read the check, edit one activity's text with a week preview, build, download | Yes: a launch from a Moodle course (LTI 1.3), with a database and https |

Partial: Studio cannot yet save a changed order of activities, add or remove an activity, or autosave. `sections-only` is a library only; the pages and the commands do not offer it. What was checked by hand and by whom, and the other limits, are in the [Release 2 notes](docs/releases/r2.md). Nothing in Release 2 is accepted, and the release is **not frozen until the guide tags it** (`r2-v1.0`).

## What Release 1 is

Release 1 is the **course quality** release, Module 2 (PRD §D1), built on the Release 0 foundation:

| Part | What it does | Needs a Moodle site? |
|---|---|---|
| `checker check`, `checker diff` | Finds course errors (rules CK-01 to CK-13) in a course package folder or a `.mbz` backup; compares two course models | No |
| `checker roles` | Opens a course as five roles at five window sizes and checks what each sees | Yes, your own test copy |
| `checker integration` | Checks a backup, restores it, enrols test accounts, runs the role tests, writes one report | Yes, your own test copy |
| Mentor page | A mentor uploads a `.mbz` from Moodle and reads the findings (LTI 1.3) | Yes, with a database and https |

Partial: the mentor page takes `.mbz` backups only and shows no role-test results. The other limitations are in the
[Release 1 notes](docs/releases/r1.md). Libraries and demos of later releases are also on `main`; they are not part
of Release 1. A release is **not frozen until the guide tags it** (`r1-v1.0`).

## Requirements

- Python **3.12** (`.python-version`). Use Linux or WSL (Ubuntu); the commands below are for a Linux shell. The CI
  runs on Ubuntu, and a few path tests cannot pass on Windows (see `libs/contracts/README.md`).
- `git` and `curl`. `ffmpeg` and `ffprobe` only for the video demo tests (`requirements-video-demo.txt`).
- For the role tests and the harness: a Moodle **5.3** test site you may restore courses into (never a site with
  real learners), an administrator login for it, and a desktop that can open a browser window.
- For the mentor page and Studio's pages as well: Docker with Compose, PostgreSQL 16, the LTI gateway (`libs/lti`)
  and a reverse proxy with https, and a Moodle **5.3** test copy to restore a built file into. Node is only needed to
  build the pages outside Docker (`.nvmrc`).
- For the Video service: a Linux host with Docker Compose, PostgreSQL 16, the LTI gateway, one https reverse proxy and
  a Moodle **5.3** test copy. The chapter model alone needs 8 GiB of memory and about 4.4 GiB of downloaded weights,
  besides the speech service.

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

Only `SITE_TIMEZONE` is needed for the commands in **Run** (`export SITE_TIMEZONE=Asia/Kolkata`). When code reads configuration, it reads only
environment variables, never a file in Git. To keep your settings in a file:

```bash
cp .env.example .env     # then edit .env; it is ignored by Git and must never be committed
set -a; . ./.env; set +a # the commands do not read .env by themselves
```

`.env.example` lists every variable with a placeholder (`CHANGE_ME`) or a safe default. Two things to know:

- `SITE_TIMEZONE` has no default in code. A course model built from a course package needs it (an IANA name
  such as `Asia/Kolkata`, not an offset).
- The Moodle sites, tokens and LTI values are for the lab. Never put a real token or password in a file, a
  test, a log or a commit message. Moodle 4.5 is not tested (decision 0017: Moodle 5.3 only), but
  `libs/moodle_ws` still has a `moodle45` site name, so its variables stay in `.env.example`.

## Run

Run from the repository root, in the virtual environment.

### Check a course (no Moodle needed)

```bash
export SITE_TIMEZONE=Asia/Kolkata
export PYTHONPATH=modules/checker:libs

# A course package folder. Expected: "0 errors" and several "not checked" items; exit code 0
python -m checker check testdata/b8-2-sample-course/package

# Two Moodle backups from the test-data release: a clean one and one with a planted error
mkdir -p .r1-demo && cd .r1-demo
B=https://github.com/narenccode/learnops/releases/download/testdata-b8-3-v3
curl -fsSLO $B/SHA256SUMS.txt
curl -fsSLO $B/b8-2-sample-course.temporary.v3.mbz
curl -fsSLO $B/ck-04-unlock-missing-activity.mbz
sha256sum -c --ignore-missing SHA256SUMS.txt     # both files: OK
cd ..

python -m checker check .r1-demo/b8-2-sample-course.temporary.v3.mbz   # 0 errors, 3 not checked; exit 0
python -m checker check .r1-demo/ck-04-unlock-missing-activity.mbz     # 1 error (CK-04); exit 1
```

A "not checked" item says what was missing; it is never a pass. `--json` prints the report as JSON and `--dry-run`
reads nothing. All commands and options are in [modules/checker/README.md](modules/checker/README.md).

### Role tests and integration harness (your own Moodle 5.3 test site)

1. Install the browser: `playwright install --with-deps chromium` (asks for your password to add system libraries).
2. Set `CHECKER_MOODLE53_URL`, `CHECKER_TEST_ACCOUNTS_FILE` and `CHECKER_ARTEFACT_DIR` (both paths outside the
   repository), and `CHECKER_LAB_CA_FILE` if the site uses its own certificate authority.
3. Create the three fictional test accounts, then run the harness on the clean backup downloaded above. A browser
   window opens and you sign in as administrator.

```bash
python -m checker.accounts --dry-run
python -m checker.accounts
python -m checker.accounts --check
python -m checker integration --backup .r1-demo/b8-2-sample-course.temporary.v3.mbz --dry-run
python -m checker integration --backup .r1-demo/b8-2-sample-course.temporary.v3.mbz
```

The report is written to `$CHECKER_ARTEFACT_DIR/integration/<run-id>/`. It restores into a new course whose short
name starts `TMP-R1-h-`. The role tests alone, and what each exit code means, are in the
[checker README](modules/checker/README.md#role-tests-fr-c-06).

### Mentor page

Follow [Mentor page](modules/checker/README.md#mentor-page-fr-c-09) and its **Deploy** steps, with
[libs/db_migrate](libs/db_migrate/README.md) for the database and [libs/lti](libs/lti/README.md) for the LTI
registration in Moodle.

### Course Studio: command line (no database, no Moodle)

Run from the repository root, in the virtual environment, with `SITE_TIMEZONE` set as above:

```bash
python testdata/b8-1-template-course/download.py       # the B8.1 template backup (not committed); skip it if you already have the file
cd modules/studio
export PYTHONPATH=.:../../libs
python -m studio validate ../../testdata/b8-2-sample-course/package --check
python -m studio build ../../testdata/b8-2-sample-course/package --output /tmp/sample.mbz --check
python -m studio import-mbz ../../testdata/b8-1-template-course/b8-1-template-course.v1.mbz --output /tmp/template-package --check
cd ../..
```

Expected: the first prints "no B1 errors found" and some "Not checked" lines (exit 0); the second prints "the package would validate and build. Nothing was written." (exit 0). The third exits `1` on purpose: the template has three problems and the report lists them (the sample task has no marking table, week 1 has no assignment, and week 2 does not unlock after week 1's task); the template does have one task. Exit `1` means "the package has problems", not a crash. A real `studio build` keeps a record of every file it makes, so it needs `STUDIO_DATABASE_URL` and `STUDIO_STORAGE_ROOT`; without them it refuses and tells you to use `--check` or `--dry-run`.

### Course Studio: pages (needs a database, the gateway and a Moodle test copy)

Follow [Course Studio](modules/studio/README.md): **Install**, **Configure**, **Database** and **Run**, with [libs/db_migrate](libs/db_migrate/README.md) for the database and [libs/lti](libs/lti/README.md) for the LTI registration in Moodle (`STUDIO_APP_URL`). A mentor then launches Studio from a Moodle course; a learner launch is refused.

### Video service (needs a Linux host, a database, the gateway and a Moodle test copy)

Follow [Video service](modules/video/README.md#install): **Install** steps 1 to 6 (code, tables, database account,
settings, build and start, proxy), with [libs/lti](libs/lti/README.md) for the LTI registration in Moodle. Then:

1. Launch Video from a Moodle course as a mentor (a learner launch is refused).
2. **Upload a video** with a short recording that has speech (use made-up content only), and wait for **Ready**.
3. Open the lesson, check the captions and chapters, **Approve**, then copy the snippet into a Moodle Page.

For BigBlueButton recordings see [BigBlueButton intake](modules/video/README.md#bigbluebutton-intake-fr-v-09-part).
These install steps have **not been followed on a clean host**: the lab was set up by hand.

### Release 0 foundation

```bash
python libs/contracts/validate_examples.py                  # contract examples against their schemas
# The next two print nothing when they succeed; `echo $?` then shows 0
python scripts/demos/demo_d5_course_input.py --check        # the B1 package validator on the B8.2 sample
python scripts/demos/demo_d2_course_package_checker.py check testdata/b8-2-sample-course/package --check
PYTHONPATH=libs python -B modules/video/demo/paths_demo.py  # media paths and lesson manifest

# The B8.1 template course backup, from its GitHub release
python testdata/b8-1-template-course/download.py --dry-run     # shows what it would do, writes nothing
python testdata/b8-1-template-course/download.py               # downloads it (the .mbz is not committed)
python testdata/b8-1-template-course/download.py --check       # verifies a file that is already there: run the plain download first, or it exits 2 ("does not exist")
```

## Check

The main checks the CI runs on every pull request (`.github/workflows/ci.yml`; the CI also runs the `video-demo` job with ffmpeg, see `requirements-video-demo.txt`):

```bash
pip install pre-commit mypy                                    # CI installs these two outside requirements-dev.txt
SKIP=no-commit-to-branch,gitleaks pre-commit run --all-files   # format, lint, secret check (gitleaks runs in CI)
python -m mypy libs                                            # types for the shared libraries
python libs/contracts/validate_examples.py                     # contract examples
python -m pytest -q -rs                                        # unit, contract and data-set tests; -rs says why a test was skipped
python -m pytest -q .github/scripts/tests                     # the CI's own script tests
pip-audit -r requirements.txt -r requirements-dev.txt -r requirements-video-demo.txt   # known vulnerabilities
```

Everything above must pass. A skip is not a pass.

**Database tests.** They run only when `TEST_DATABASE_URL` names an empty PostgreSQL 16 database; otherwise they
are skipped. With Docker, this runs them as the CI `database` job does, against a throwaway database that accepts
connections without a password, from this computer only:

```bash
docker run -d --rm --name learnops-testdb -e POSTGRES_DB=learnops_test \
  -e POSTGRES_HOST_AUTH_METHOD=trust -p 127.0.0.1:55432:5432 postgres:16
until docker exec learnops-testdb pg_isready -h 127.0.0.1 -U postgres -d learnops_test; do sleep 1; done
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/learnops_test \
  python -m pytest -q -rs $(grep -rlE TEST_DATABASE_URL --include='test_*.py' libs modules)
docker stop learnops-testdb                                    # removes the database and its data
```

Studio's front-end checks and its `/health` check are in the module README under **Check**.

**Video service, once installed:** `curl http://127.0.0.1:8010/health` answers `"status": "ok"`, `docker compose ps`
shows its services healthy, and the [smoke test](modules/video/README.md#smoke-test-ops-01) takes one lesson through.
Security records: [Release 3](docs/release-3/security-review-video.md), [Release 2](docs/release-2/security-review-studio.md), [Release 1](docs/releases/r1-security-review.md), [Release 0](docs/release-0/security-review.md).

## Undo

- **Harness run:** `python -m checker integration --undo <run-id>` deletes the courses it made and its files.
- **Role-test run:** `python -m checker runs delete <run-id>`.
- **Test accounts:** `python -m checker.accounts --remove`.
- **Mentor page:** `docker compose stop checker-web checker-worker`, then
  `PYTHONPATH=libs python -m db_migrate down checker` (removes the checker's tables **and their data**). Remove the
  tool registration on Moodle's own screens.
- **Studio command line:** delete the file or folder you wrote with `--output`. A real `studio build` also has `studio build --undo <build id>`, which deletes the record and the stored file.
- **Studio pages:** `docker compose stop studio-web studio-worker`. `docker compose down` keeps the volume `studio-packages`; `down -v` **deletes every package file**. `PYTHONPATH=libs python -m db_migrate down studio` undoes the newest Studio migration, and the last one **deletes every package, version and build row**: back up the database first (module README, **Database**). Remove the tool registration on Moodle's own screens and delete any test course you restored.
- **Video service:** follow [Undo](modules/video/README.md#undo). Removing the containers keeps the media, database and
  weights; removing the data too **cannot be undone**, so back up first. One lesson: `python -m video.remove`, undone
  within 30 days with `python -m video.retention --restore`.
- **This folder:** the commands below remove the virtual environment, the downloads and the generated files. Delete
  `.env` yourself if you made one.

  ```bash
  deactivate
  rm -rf .venv .r1-demo processed-lessons .pytest_cache .mypy_cache .ruff_cache
  find . -name __pycache__ -type d -prune -exec rm -rf {} +
  rm -f testdata/b8-1-template-course/*.mbz
  ```

- `checker check` and `checker diff` only read files, so they need no undo. Never rewrite `main`.

## Where things are

| What | Where |
|---|---|
| Specification | `docs/PRD.md` |
| Design documents | `docs/design/<module>.md` |
| Decisions | `docs/decisions/` |
| Traceability | `docs/traceability.md` |
| Contracts | `contracts/*.schema.json`, `contracts/*.md`, `contracts/examples/` |
| Test data | `testdata/README.md` (large files by download script) |
| Release 3 notes, security record and demo script | `docs/releases/r3.md`, `docs/release-3/security-review-video.md`, `docs/demos/video-release-3.md` |
| Release 2 notes and security record | `docs/releases/r2.md`, `docs/release-2/security-review-studio.md` |
| Release 1 notes and security record | `docs/releases/r1.md`, `docs/releases/r1-security-review.md` |
| Release 0 notes and records | `docs/releases/r0.md`, `docs/release-0/` |
