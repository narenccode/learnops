# Grading assistant (`modules/grading`)

Module 3, PRD C3, Release 4. Design: `docs/design/grading.md` (Approved).

**Status: fetch, draft and approved grade-write code is implemented; live integration still needs verification.**
The Moodle client, typed assignment and submission reads, report-file download, `grading fetch` command,
fetch worker, job storage and `http_ok` check are implemented. Moodle 5.3 lab checks covered the read
functions (7 Dec 2026) and a report-file download (8 Dec 2026; see decision 0019), but the complete
`grading fetch` flow has not yet been run against the lab. Draft schemas, the one-call model task, draft
persistence and the draft worker are implemented; the model transport to the lab is not. The grade-write
worker is implemented and sends only approved grades after checking its preconditions. The review UI and
sandbox checks are not built. This PR adds Docker and Compose services for the existing web and worker
code; it does not verify deployment behind the gateway or fetch/write workers against Moodle. Current unit
tests use fictional response shapes rather than captured lab responses; do not treat them as recorded
fixtures.

## Draft task schemas (FR-G-03 groundwork)

`grading.draft_schemas` defines the module-private `GradeDraftInputV1` and `GradeDraftV1` Pydantic
models. Their generated JSON Schemas are passed to the B5 task registry. Extra fields are rejected;
the schemas contain no learner identity or Moodle IDs, and model output has no total-grade field.

`grading.draft_task.task_spec()` registers the module-private schemas and versioned `grade_draft/v1`
prompt with B5. `run_grade_draft()` makes one `model.run` call per supplied version input; B5 handles
its one retry for structurally invalid output. `grading.draft_validation.validate_grade_draft` then
checks criterion matching, score bounds and evidence references/quotes. Failed and errored checks
become mentor-attention flags. A full score on a criterion with a failed check is unavailable.
Q25's whole-number and score-cap proposals remain provisional for the pilot and are not enforced in
this validator.

This remains groundwork: it does not build task inputs from stored excerpts and check results, persist
drafts, or start a draft worker. Those steps depend on the retention configuration for excerpts and
the sandbox checks; learner content must not be kept in a job payload as a substitute.
## Submission content (PRD B1.5)

```python
from grading.submission_content import NotDefinedInV1, read_submission_content

content = read_submission_content(onlinetext, "html", {"report.md": text})
content.repository.value   # or content.repository.error: "field_missing" / "field_repeated"
content.report.words       # the report's word count (B1.3 word_count)
```

It passes every case of `contracts/test-vectors/submission.v1.json`. Online text from Moodle 5.3 is
editor HTML: each `<p>` and `<br>` ends a line, and a no-break space counts as a space.

**Refused, not guessed.** B1.5 leaves some input "not defined in v1". The reader raises
`NotDefinedInV1` with a `reason` for any HTML element other than `<p>` and `<br>`, any character
reference (such as `&amp;`, which the Moodle editor writes for `&`), and a no-break space in a report
file. The caller shows "grade this submission in Moodle". **Known limitation:** a report that
contains `&`, `<` or `>` is refused until B1.5 defines character references.

Labels are matched in ASCII only, ignoring case: a look-alike letter (such as the long s in
`Repoſitory:`) is not a label. A raw newline inside an HTML paragraph ends a line here, although the
editor would show it inside one; B1.5 leaves line endings open.

## `grading fetch` (FR-G-01)

```text
cd modules/grading
PYTHONPATH=../../libs python -m grading fetch --site moodle53 --course-shortname <name> --dry-run
PYTHONPATH=../../libs python -m grading fetch --site moodle53 --course-shortname <name> --check
```

Settings come from the environment (`MOODLE53_URL`, `MOODLE53_WS_TOKEN`; see `libs/moodle_ws`). `--config
<file.yaml>` takes the keys `site`, `course-shortname`, `dry-run` and `check`; the command line wins
(decision 0020).

- `--dry-run` reads Moodle (the course, its assignments, the submissions of the assignments to grade) and
  lists, per assignment, whether it would be graded and why not, and its marking table's criteria and
  points (or why the table could not be used); per submission, whether it was submitted
  and which of the repository, demo and report were found, or the reason code. Exit 0, or 2 on an error.
- `--check` tests that Moodle answers: exit 0 if OK, 1 if the course is not found, 2 on an error.
- **A normal run queues a fetch job** for the fetch worker (below) and stores nothing itself. It needs
  `GRADING_DATABASE_URL` (without it: exit 2, before Moodle is contacted). The job's idempotency key is
  `fetch:<site>:<course id>:all:<run>`, and a fetch of the course that is still `queued` or `running` is
  returned instead of a second one; once it has finished, the next run queues a new job. **Undo** before
  it runs:
  `UPDATE grading.job SET status = 'cancelled', finished_at = now() WHERE id = '<job id>' AND status = 'queued';`
- The output holds counts, ids, statuses and reason codes only: never submission text, links, names or
  the token. Control characters in Moodle's names are replaced, and so is any character the output
  cannot encode (for example an arrow on Windows when the output is redirected to a file).

**Rules:** a team-submission assignment, one that is not graded in points (a Scale assignment is graded
in Moodle; guide, 7 Dec 2026), one whose description Moodle does not show yet, and one with marking
workflow off are skipped, with the reason. Only submitted work is graded, and only in a marking state a
draft can be written over (the guarded write's own states): a submission already ready for release or
released is listed with its state, not graded, and not counted "to grade" (B4 R3). A mentor's own
unreleased grade (B4 R16) is not in Moodle's submissions answer, so only the write can refuse that.

**Marking table (B1.3):** read from the assignment description with the shared reader in
`libs/contracts` (`read_marking_table_html`, the one Course Studio's HTML is read back with; PRD EXT-09).
An assignment is skipped, with the reason, when its description is not HTML, has no marking table, has
one outside the exact form (the reader's reason code and criterion row are printed, never the table's
text), or when the table's total is not the assignment's maximum grade in Moodle: the write would refuse
that one (`grade_scale_mismatch`, design "grade composition"). Fix it in Course Studio or Moodle, then
fetch again.

**Report file (B1.5 rule 4, design SEC-05):** only `--dry-run` downloads, and only when the online text
has no `Report:` section: `report.md`, else `report.txt`, one file per submission and no other. It is
refused before downloading when Moodle lists it as external (`report_file_external`) or larger than
1 MB (`report_file_too_large`; the limit is proposed, the design gives none), and after when it is not
UTF-8 text or holds a NUL byte (`report_file_not_text`). A length other than the size Moodle listed
stops the run (an error answer is never read as the file), and a file of exactly the listed size is
the learner's file even when it holds JSON that looks like Moodle's error (review on #403). It is read
in memory, its words counted, and never saved or printed. A file Moodle cannot find is
`report_file_not_found`; any other Moodle failure stops the run with exit 2, for example when the
service lacks "Can download files" (`libs/moodle_ws`). `--check` downloads nothing.

**Checked on the Moodle 5.3 lab, 17 Dec 2026** (lab run L5, by hand, test data only, over HTTPS with the lab CA):
a marking table pasted into the editor was read (1 criterion, 10 points); the repository, demo and `report.md`
were found; a maximum grade of 20 gave `grade_scale_mismatch`; with the report removed it was `field_missing`; a
suspended learner is left out, because Moodle leaves the row out (lab check 11). The fetch worker, with a
confirmed assignment in a local grading database, finished `done` and stored one version, one marking-table
snapshot and one check run, and queued an `http_check` job; a second fetch stored nothing new. A course
shortname with `&` was refused until the lookup compared the shortname unescaped (`libs/moodle_ws`).
**Not run on the lab by that run:** the `http_check` job itself, and the web routes (no LTI registration for grading yet). The web service has since been started on the tools VM and one launch from Moodle was seen (section "Docker", 21 Dec 2026). **Still not run on the lab:** a fetch through the worker, and the `http_check` job.

**Undo:** nothing is stored or sent, so there is nothing to undo.

## `grading write` (FR-G-06; design §6.2, §10.1)

```
python -m grading write --site moodle53 --course-shortname <name> --approved-only [--dry-run | --check] [--config <file>]
```

- **It never sends a grade itself.** A normal run queues one `write` job per version that passes every
  precondition; the write worker (`python -m grading.worker write`) sends it, checking every precondition again
  just before the Moodle call. Needs `GRADING_DATABASE_URL` (the approvals are there) and Moodle.
- **`--approved-only` is required**, in every mode, on the command line or in the `--config` file (key
  `approved-only: true`). Without it the command stops with exit 2 before reading anything: a command that
  could send an unapproved draft does not exist (design §6.2).
- Each version of the course that is not `stale` and has a usable draft set is assessed with the worker's own
  `check_preconditions`, so the plan and the write never disagree: **ready** (every precondition passes),
  **waiting for review** (`not_approved`, `no_draft`: not a problem), **refused** (a precondition's code, for
  example `submission_changed` or `multiple_marking`), or **already queued or written** (the job key is the
  write attempt's key, the version plus its approval events, so the same approval is never queued twice).
- A normal run moves each queued version to `write_queued` with its job, and writes one `shared.audit_log`
  entry for the run (`system:grading-cli`, `write.queue`: run, site, course and the number of jobs). Jobs carry
  `requested_by = cli:grading-write`.
- **`--dry-run`** lists every version: the grade it would write out of the points, the feedback's length (never
  its text), and the grade and state before. **`--check`** lists only the refused versions: exit 0 if none, 1
  if any, 2 on an error (no database, course not found, Moodle not answering). Both make the database session
  read-only first, and queue, send and mark nothing; a changed submission is reported, not marked `stale` (the
  worker marks it when it writes).
- About six Moodle reads per ready version (assignments, submissions, the write context, the grade before).
- **Undo:** before the worker runs, cancel a queued job (`POST /api/courses/{course}/jobs/{job_id}/cancel`, or
  `UPDATE grading.job SET status = 'cancelled', finished_at = now() WHERE id = '<job id>' AND status = 'queued';`)
  and set its version back with `UPDATE grading.submission_version SET state = 'approved' WHERE id = '<version>'
  AND state = 'write_queued';`. After a write, the mentor changes or clears the grade in Moodle while it is
  unreleased (manual undo, the guide on #186; steps in the write worker section). LearnOps never releases a
  grade and never writes one back.
- The review page queues the same jobs with `POST /api/courses/{course}/write` (section "Web service"),
  through the same functions (`jobs/write_queue.py`).
- **Not yet:** a lab run.

## The `http_ok` check (PRD C3.5, design §9.3)

```python
from grading.http_ok import check_http_ok

result = check_http_ok(content.demo.value)   # result.result: "pass", "fail" or "error"
```

The demo URL must return HTTP 2xx within 10 s. It runs no learner code, uses the standard library
only and keeps only the result, a reason code, the status and the time.

- Only `http` and `https`, with no user or password in the address.
- **Public addresses only.** The name is resolved once and every address must be public: loopback,
  private, link-local, cloud metadata, shared address space, multicast and reserved ranges are refused,
  also in their IPv4-mapped and NAT64 IPv6 forms and numeric forms such as `0x7f.1`. Any other IPv6
  address must be global unicast (`2000::/3`). One non-public answer refuses the name. `blocked=` adds
  the lab's own ranges.
- The connection goes to the checked address, with the real host name for `Host` and the certificate.
- At most 3 redirects, each checked again; no proxy; no body read. **One 10 s deadline for the whole
  check:** a watchdog shuts the connection down when it runs out (for HTTPS, the TLS connection, from
  before the handshake), so a server that answers one byte at a time cannot hold it longer, and an
  answer after the deadline is a timeout, not a pass.
- Every input gives a result, never an exception: a host that is not a valid DNS name, a redirect that
  cannot be read, or an address Python cannot send is an `error`. A non-ASCII path or query (`/café`)
  is percent-encoded, as a browser would send it.
- `fail`: a status other than 2xx, a timeout, a refused connection, a name that does not resolve.
  `error`: not http(s), a credential in the address, a host that is not a DNS name, a non-public
  address, too many redirects. An `error` never counts as a pass.

**Not yet:** the http_check worker and job queue (they need the shared migration tool, #303), and the
settings `GRADING_HTTP_OK_*` (the defaults are in the code until then). **Known limitation:** the
operating system's name lookup has no timeout of its own, so the watchdog covers the connection but
not a slow lookup. Nothing here has been run against a real demo site; HTTPS is tested against a
local server with a certificate authority made for the test.

## The check config (FR-G-02 in part, design §4.3(c), Q33; library only)

`grading.check_config.parse_check_config(text)` turns the text of a course's check config into a `CheckConfig`, or
raises `CheckConfigError` saying which field to fix. The file is `GRADING_CHECKS_DIR/<site>/<course_shortname>.yaml`
on the tools host; the course staff or the operator write it, and it is never read from a learner's repository. The
schema is **private to Grading** (the guide's ruling on #112, 17 December 2026): not a contract, so B1 and
`contracts/` are unchanged. Examples that a reviewer can read are in `tests/check_config_examples/valid/` and
`invalid/` (the invalid ones end in `.txt`, so the YAML check of pre-commit passes over files that are broken on purpose; each names the field of its first problem in its first line).

```yaml
schema: learnops.checks/v1
image: python312                 # a name from the list of check images, never an image address
commands:
  setup:                         # used by `command:setup` in a marking table
    argv: ["python", "-m", "compileall", "-q", "."]
    timeout_s: 120
    requires: ["bin:python"]     # optional
starter_hashes: []               # optional
limits:                          # optional; can only lower the platform limits
  memory_mb: 1024
```

- `schema` is exactly `learnops.checks/v1`. `image` is 1 to 64 lower-case letters, digits and `. _ -`, so an image
  address (`/`, `:` or `@`) is refused. Whether the name is in `GRADING_SANDBOX_IMAGE_DIGESTS` is the loader's check.
- `commands` has at least one entry. A name starts with a lower-case letter, then lower-case letters, digits, `-`
  and `_` (at most 64). `argv` is a list of 1 to 32 non-empty words without a NUL, never a shell string.
  `timeout_s` is a whole number from 1 to 600. `requires` entries are `bin:<program>` or `python:<package>`.
- `starter_hashes` are the SHA-256 of a starter file's **raw bytes** (so a line-ending change gives another hash), each
  64 lower-case hexadecimal characters. `limits` has `cpus` (1 or 2),
  `memory_mb` (1 to 2048) and `total_timeout_s` (1 to 600): the platform's own limits (PRD C3.5) are the ceiling.
- **Nothing is repaired or converted:** `"120"` and `true` are not 120. Fields this version does not know are
  ignored. A YAML anchor or alias, a name written twice, a second document, a file over 64 KiB and more than 500
  `[` or `{` characters are refused (a repeated command name would silently replace the first; deep nesting makes
  the parser take tens of seconds).
- **The message names the field and what is allowed, and never repeats a value from the file**, which may hold a
  secret pasted by mistake. The one exception is a bad command name, which the field path has to show: a
  newline or other control character in it is shown as `?` and a name over 64 characters is cut. At most 10
  problems are shown. With a bad file the `command:` checks of the course
  cannot run and need grading by hand; other checks still run.
- **Not done:** the loader (reading the file, the image list, the `requires` pre-check, `command_not_configured`),
  `GRADING_CHECKS_DIR` and the sandbox. No lab was used. Settled with Student 3 on 17 December: the `requires` pre-check
  tests both `bin:` and `python:` entries (another kind only if B8.4 needs one), and `starter_hashes` hash raw bytes.
  There is nothing to undo: the module only reads text.

## Similarity fingerprints (FR-G-04 groundwork; design §3.1)

`grading/similarity/fingerprint.py` computes report fingerprints and the pair score. The fetch worker stores each
new version's report fingerprint (below), and the similarity worker compares them and writes flags. It imports
only the standard library, so the sandbox can copy it unchanged when code fingerprints are added.

### The similarity worker (FR-G-04; design §3.1, §5.3; Q49 and Q68, decided by the guide on 20 Dec 2026)

```
PYTHONPATH=../../libs python -m grading.worker similarity             # run until stopped
PYTHONPATH=../../libs python -m grading.worker similarity --dry-run   # how many jobs it would claim
PYTHONPATH=../../libs python -m grading.worker similarity --check     # settings and its tables answer
```

- **When:** the fetch worker queues one `similarity` job for each assignment that gained a version, in the same
  transaction (key `similarity:<site>:<course>:<assignment>:<method_version>:<run>`, so once per fetch run).
- **The cohort** (Q68): the current version of each learner of that site, course and assignment; never a `stale`
  version, and never two versions of one learner. Above `GRADING_SIMILARITY_MAX_COHORT` (200 by default, Q49)
  the job fails with `cohort_too_large` and the cohort is "not checked".
- **What it stores:** for each kind (report now; code once the sandbox stores code fingerprints), every pair of
  `ok` fingerprints of the current method is scored: the larger of the two containment ratios. A pair at or above
  that kind's threshold gets one `grading.similarity_flag` row (scores and ids only, the smaller version id first),
  written with the lease checked. A pair already flagged keeps its row and the mentor's acknowledgement. A
  version with no usable fingerprint is left out and shows "not checked", never "no similarity".
- **Wording:** a flag is "similar to", an indicator for the mentor; never a finding (PRD §C3.11).
- **What a mentor can rely on** (guide, #112 8184273991): a flag is a hint, and a missing flag is not proof. A copy of
  only part of a repository can score under the code threshold (0.30) and not be flagged; on the one-time test pairs
  one of ten partial copies scored 0.276. "Not checked" is also never "no similarity".
- **Never:** reaches Moodle, a model or a sandbox; reads learner text (only hashes); logs anything but counts.
- **Undo** (a test or lab database only): flags are only shown to mentors, so stopping the worker is enough; to
  remove one course's flags, `DELETE FROM grading.similarity_flag WHERE version_a IN (SELECT id FROM
  grading.submission_version WHERE site_id = 'moodle53' AND moodle_course_id = <id>);`. The next fetch run that
  adds a version compares again.

- **Reports:** words, case-folded; spacing and punctuation do not count.
- **Code:** not yet; code fingerprints come in the next pull request.
- **Method:** winnowing of k-gram hashes. What it returns holds hashes, file paths and line numbers only, never
  text. The method version (`winnow1-k7-w4` by default) names k and the window, so fingerprints of two methods
  are never compared.
- **Score:** the larger of the two containment ratios. A flag is an indicator for the mentor to look, never proof.

Settings (not secrets; the code threshold is frozen at 0.30 from the development pairs, see `testdata/b8-7-code-similarity/README.md`, the other values are provisional; a wrong value stops at start and names
the setting): `GRADING_SIMILARITY_K` (default 7, 3 to 50), `GRADING_SIMILARITY_WINDOW` (4, 1 to 100),
`GRADING_SIMILARITY_THRESHOLD_CODE` (0.3, frozen) and `GRADING_SIMILARITY_THRESHOLD_REPORT` (0.4), each above 0 and at
most 1. **Undo:** nothing is stored by this code; remove the settings to go back to the defaults.

## Database (design §5)

`migrations/` holds the `grading` schema, `grading.job` (the job queue), `grading.worker_heartbeat`, and the
tables for what a fetch stores (`assignment_key`, `course_assignment`, `marking_table_snapshot`, `submission_version`,
`submission_excerpt`) and for check results (`check_run`, `submission_check`; filled by the fetch and the http_check worker), drafts,
the mentor's approval events and write attempts (`draft_set`, `draft`, `approval` (append-only), `write_attempt`;
nothing fills them yet), applied by the shared runner `libs/db_migrate` (`python -m db_migrate up`, undo `down grading`). See
[migrations/README.md](migrations/README.md).

**Application role** ([db/grading_app_role.sql](db/grading_app_role.sql), design §5.3): one login role,
`grading_app`, for the web service, the workers and the commands, with only the privileges their code uses.
Every Grading table is reached through it, but only `submission_excerpt` and `submission_check` (retention)
and `course_assignment` (each fetch replaces a course's list) can be deleted from; `approval` is insert-only; updates are allowed column by column (a job's status
and lease, a version's `state`, a write attempt's outcome, the heartbeat's `last_seen`, a similarity flag's acknowledgement, a saved
assignment's name, status, maximum grade, criteria and `seen_at`); `assignment_key` is insert-only (a
confirmation is made once; an administrator undoes it); `shared.course_link` is read-only; `shared.audit_log` is insert-only; `shared.model_calls` is
insert-only, plus its `id` (the call logger reads back the id of its own row), and the role may call two functions,
`shared.hosted_spend_usd()` (the spending cap's sum; it cannot read any cost) and `shared.hosted_unreconciled_attempts()` (how many hosted attempts have an unknown cost not yet reconciled). No TRUNCATE, REFERENCES,
TRIGGER, CREATE or ownership: the migrations run as the owner, a separate account. The role cannot read the
model call log or the audit log, so `worker draft --check` asks PostgreSQL whether the account may add to
the log (`has_table_privilege`) instead of reading it. A new table needs its line in the file, or a
"No grant yet" line while no code uses it, as for the two similarity tables (`test_grading_app_role_static.py`
checks every migration's tables are named).

To provision it, as the owner, after `python -m db_migrate up` (nothing is printed or stored by the file):

```sh
psql "<the owner's connection>" -v ON_ERROR_STOP=1 -f modules/grading/db/grading_app_role.sql
psql "<the owner's connection>" -c '\password grading_app'   # type the password at the prompt; never on the command line
```

Then put the role in `GRADING_DATABASE_URL` in your own `.env`, and check: `python -m grading.worker draft --check`
and `python -m grading.worker fetch --check` (exit 0), and `/health` says `"database": "ok"`. The file can be
run again: in one transaction it sets the role's attributes (login only: no superuser, database or role creation,
replication or row-security bypass), takes every grant away and grants exactly its list. If the role already
is a member of another role, has members of its own, or owns a table, schema, function, type, database or tablespace, the file stops with a message saying
what to remove and changes nothing, because any of these could give it rights the file does not list. **Undo:**
stop the web service and the workers, then run
[db/grading_app_role_undo.sql](db/grading_app_role_undo.sql) the same way (it takes the grants away and drops
the role). Tests: `test_grading_app_role_static.py` (the file as text) and
`test_grading_app_role_postgres.py` (applies it to a throwaway database, runs the queue, a fetch, retention,
the call logger and the draft check as the role, and checks what it is refused).

**Job queue** (`grading/jobs/queue.py`, design §5.3): `enqueue` (the same idempotency key returns the existing
job), `claim` (the oldest due job of the types asked for, with `FOR UPDATE SKIP LOCKED` and a lease; an expired
lease returns the job to the pool and counts an attempt; no attempts left is `attempts_exhausted`),
`extend_lease`, `finish` and `fail` (each takes the `Job` that `claim` returned and acts only while that claim
holds the lease: same worker, same attempt, lease not expired, so a stale process with the same name changes
nothing; `fail` queues the job again after a delay while it
has attempts left), and `heartbeat`. **A `write` job runs once:** it is never claimed again after its lease
expires and never queued again after a failure; it waits for the mentor (design §10.1; B4 R8, R11). Settings:
`GRADING_JOB_LEASE_S` (default 120, 10 to 3600) and `GRADING_JOB_MAX_ATTEMPTS` (default 5, 1 to 20).

**Worker loop** (`grading/jobs/runner.py`, design §5.3, §6.4): `Runner(kind, handlers, connect, settings).run()`
claims one due job of its handlers' types at a time and calls its handler.
- A handler that returns finishes the job; `Retry(code)` queues it again after 30 s, doubling to at most 15 min,
  while attempts are left (never a `write` job); `Failed(code)` or any other error fails it. An unexpected
  error is logged by its class name only and stored as `unexpected_error`.
- While a handler runs, a thread on its own connection extends the lease every third of `GRADING_JOB_LEASE_S`
  and writes the heartbeat. A lost lease sets `JobContext.lease_lost`; the job is then left alone (another
  worker may hold it) and `job.lease_lost` is audited.
- The heartbeat (`grading.worker_heartbeat`: the worker's kind and its host name) is written at start, between
  jobs and during long jobs, every 30 s; `/health` counts the workers seen in the last 120 s.
- SIGTERM or SIGINT (`stop_on_signals`): no new claim; the job in hand is finished first. A worker killed
  outright leaves its job to the lease, which runs out and returns it to the queue.
- A database that does not answer is waited for (doubling, at most 60 s) and connected to again.
- A job that ends failed, a lost lease, and a job marked `attempts_exhausted` after its final expired lease
  are written to `shared.audit_log` as `system:grading-<kind>`, with
  the job, site, course, attempt and error code only, never the payload (OPS-06).
- **Time limit:** a handler may hold a job for `max_run_s` (fetch: 600 s, proposed). Past it the lease is no
  longer extended, the job returns to the queue for its next attempt and `job.timed_out` is audited. A
  thread cannot be killed: the handler checks `lease_lost`, and its Moodle calls time out on their own.
- **Not yet:** one job per process; more workers are more containers (`GRADING_WORKER_CONCURRENCY` is not
  built). Two workers of one kind on one host share one heartbeat row (in Compose each container has its
  own host name).

**The fetch job** (`grading/jobs/fetch_job.py`; FR-G-01; design §5.1, §5.2, §5.4; §13 row 15):
`fetch_handler(connect, transport, environ)` is the runner's handler for `fetch` jobs. It reads the job's course
with the rules of `grading fetch` and stores, per assignment, in one transaction:
- **Only assignments a mentor has confirmed** (`grading.assignment_key`: the `cmid` is a B1 assignment; guide,
  #186). Moodle does not give the service account the assignment's idnumber, so an unconfirmed assignment
  is counted and nothing more of it is read. A mentor confirms each assignment once with
  `POST /api/courses/{course}/assignments/{cmid}/confirm` (section "Web service"); the page that calls it
  comes with the review pages.
- **The course's assignment list** (`grading.course_assignment`), first and in its own transaction: every
  assignment the fetch saw, confirmed or not, with its name, the fetch's status for it, its maximum grade and
  its number of criteria. Course structure only. Each fetch replaces the course's list; an assignment gone
  from Moodle leaves it, and its confirmation stays in `assignment_key`. The confirmation page reads this
  list, because the web service never calls Moodle.
- its marking table once per SHA-256 of the parsed table (`marking_table_snapshot`);
- one `submission_version` per submitted, unreleased submission, keyed `<attempt number>:<time modified>`:
  the same version is stored once (a job may run more than once); a resubmission is a new row, and older
  versions are marked stale without deleting their history. An out-of-order older snapshot is stored as stale
  and does not start checks.
  `moodle_snapshot` holds the attempt, time modified, status, marking state, which parts were found and the
  `cmid`: never submission text.

Moodle unreachable, or the database dropping, queues the job again; a refusal by Moodle (token, permission,
an unknown course or site) fails it with a stable code. Each new version also keeps its report excerpt
(below) and its report's similarity fingerprint: word shingles of the full report text, computed in memory, stored
in `grading.similarity_fingerprint` as hashes with line numbers only (`kind` `report`, `method_version` from
`GRADING_SIMILARITY_K` and `_WINDOW`); a report too short for one shingle is stored as `not_checked`, and no
report stores nothing. A new version also queues its cohort's similarity job (above). A wrong similarity
setting stops the worker at the start. Each new version's next job is
queued in the same transaction: an `http_check` job when its marking table has an `http_ok` check and the
submission a demo link (the draft follows it); otherwise the `draft` job itself (a missing demo link is stored as
the check's result first). **Undo** of what a fetch stored, for one course (a test or lab database only):
`DELETE FROM grading.similarity_flag WHERE version_a IN (SELECT id FROM grading.submission_version WHERE
site_id = 'moodle53' AND moodle_course_id = <id>);` then
`DELETE FROM grading.similarity_fingerprint WHERE version_id IN (SELECT id FROM grading.submission_version WHERE
site_id = 'moodle53' AND moodle_course_id = <id>);` then
`DELETE FROM grading.submission_excerpt WHERE version_id IN (SELECT id FROM grading.submission_version WHERE
site_id = 'moodle53' AND moodle_course_id = <id>);` then
`DELETE FROM grading.submission_version WHERE site_id = 'moodle53' AND moodle_course_id = <id>;` then
`DELETE FROM grading.marking_table_snapshot WHERE site_id = 'moodle53' AND moodle_course_id = <id>;`
(a version that a later job names must have that job removed first).

**The fetch worker command** (`grading/worker.py`; design §6.2, §6.4):

```text
cd modules/grading
PYTHONPATH=../../libs python -m grading.worker fetch             # until SIGTERM or Ctrl+C
PYTHONPATH=../../libs python -m grading.worker fetch --dry-run   # the jobs it would claim; claims nothing
PYTHONPATH=../../libs python -m grading.worker fetch --check     # exit 0 OK, 1 problems, 2 error
```

Settings: `GRADING_DATABASE_URL`, `GRADING_JOB_LEASE_S`, `GRADING_JOB_MAX_ATTEMPTS`, `GRADING_LOG_LEVEL` and the
Moodle site's `MOODLE53_URL` and `MOODLE53_WS_TOKEN`. `--config <file.yaml>` takes `dry-run` and `check`.
`--check` tests the settings and the database, and asks Moodle for each course with a queued fetch job.
The worker's database connections (and `grading fetch`'s) cancel a query after 30 s (proposed) and use TCP
keepalives, so a query that hangs or a database host that went away cannot hold the worker: the fetch is
tried again (review on #413). **Undo:** stop the worker (SIGTERM or Ctrl+C); what it stored is removed with
the SQL above.

**The report excerpt** (`grading/excerpts.py`; PRD C3.5 "What is kept"; design §9.4, §9.5; E6, SEC-07). For each
new version whose report was found (the online text's `Report:` part, or `report.md` / `report.txt`), the fetch
worker stores one `grading.submission_excerpt` row in the same transaction as the version:
- the text is **scrubbed on a best-effort basis** first: email addresses, phone numbers (10 to 15 digits) and
  URLs that contain credentials (`user:secret@host`, or a query value named like `token`, `key`, `password`)
  become markers such as `[email removed]`. Names in free text are **not** removed: that cannot be done reliably;
- then it is **cut at `GRADING_EXCERPT_MAX_CHARS_REPORT`** (default 8000 characters) and a cut excerpt is marked
  `truncated`, never silently;
- it **expires after `GRADING_RETENTION_DAYS`** (default 30, decided by the guide, Q34), and the retention
  command (below) deletes it.

The report text itself is held in memory only: it is never printed, logged, or put in `moodle_snapshot`. A
wrong value in either setting stops the worker at the start. README excerpts come from the sandbox (§9.2), which
is not built. **Undo:** the fetch's undo SQL above deletes the excerpts first, then the versions.

**The retention command** (`grading/retention.py`; PRD C3.5 "What is kept"; design §9.4; E6, SEC-07, OPS-06):

```text
PYTHONPATH=../../libs python -m grading.retention             # delete and empty what is due; says how many
PYTHONPATH=../../libs python -m grading.retention --dry-run   # how many rows are due; changes nothing
PYTHONPATH=../../libs python -m grading.retention --check     # settings and database answer
```

- **What it deletes:** report excerpts whose `expires_at` has passed (each keeps the expiry it was stored with,
  so changing the setting later does not shorten or lengthen it), and check results with their evidence
  (`grading.submission_check`) older than `GRADING_RETENTION_DAYS`. The check runs stay: they hold ids only.
  Similarity fingerprints (`grading.similarity_fingerprint`) and flags (`grading.similarity_flag`) older than the
  same period, as the data map says.
- **What it empties (Q72, decided by the guide):** the payload of a job that ended (`done`, `failed`,
  `cancelled`) before the cutoff: the learner's demo link or repository URL. `requested_by` (a mentor's
  pseudonymous id, or a command name) is cleared with it. The job row stays with its ids, type, site and
  course, status, attempts, error code and times, so `check_run.job_id` and the audit trail stay valid. A queued or running job is never touched, and a row a worker holds is left for the
  next run. Audited as `retention.payload_cleared`.
- **What it never touches:** versions, drafts, approvals, write attempts and the job rows themselves. They keep the project
  retention in the data map (the guide, Q34).
- **How:** one cutoff for the whole run, read from the database clock; 1000 rows per transaction, each batch with
  its `shared.audit_log` entry (`system:grading-retention`, `retention.deleted`, the table, the count and the
  cutoff in UTC; never text). A run with nothing due writes no audit entry.
- **When:** on a schedule, once a day (cron, or a Compose service that runs it and exits). Exit codes: 0 OK, 2 an
  error (a wrong option or setting, or no database). `--config <file.yaml>` takes `dry-run` and `check`.
- **Undo: none.** A deleted row or an emptied payload comes back only from a database backup (OPS-08). Run `--dry-run` first to see the
  counts.

**The http_check worker** (`grading/jobs/http_check_job.py`; FR-G-02; design §5.3, §9.3; §13 row 16):

```text
PYTHONPATH=../../libs python -m grading.worker http_check             # until SIGTERM or Ctrl+C
PYTHONPATH=../../libs python -m grading.worker http_check --dry-run   # the jobs it would claim
PYTHONPATH=../../libs python -m grading.worker http_check --check     # settings and database only
```

- **When a fetch stores a new version** whose marking table has an `http_ok` check, it creates one
  `grading.check_run` for it, in the same transaction. With a demo link it queues an `http_check` job
  (`http_check:<version>:<check_run>`, design §5.3); the link is only in that job's payload, never in a table.
  Without one, the check is stored at once: `fail` when the learner gave none or two (`field_missing`,
  `field_repeated`), `error` when the text could not be read. Neither counts as a pass.
- **The worker** runs the merged `check_http_ok` (one 10 s budget, at most 3 redirects, public addresses only,
  no body read) and stores one `grading.submission_check` row per `http_ok` check of the table: the key
  `<criterion>.<check>`, pass, fail or error, the reason code, and evidence the tool writes ("HTTP 200 in 412
  ms"), so `learner_originated` is false. A demo that does not work is a `fail`, not retried; only a database
  that drops is. A job that runs twice keeps the first stored result. Time limit: 60 s (proposed).
- It never reaches Moodle, and runs no learner code. It runs on the tools host; the lab's own addresses are
  private, so `http_ok` already refuses them (design §9.3).
- **Undo:** stop the worker. Stored checks, for one course (a test or lab database only):
  `DELETE FROM grading.submission_check WHERE check_run_id IN (SELECT r.id FROM grading.check_run r JOIN
  grading.submission_version v ON v.id = r.version_id WHERE v.site_id = 'moodle53' AND v.moodle_course_id =
  <id>);` then the same for `grading.check_run`, before the fetch's own undo above.
- **Not yet:** the sandboxed checks (their questions are with the guide), the draft that uses the results, and
  a page that shows them.

**The write worker** (`grading/jobs/write_job.py`; FR-G-06; design §10.1; §13 row 23):

```text
PYTHONPATH=../../libs python -m grading.worker write             # until SIGTERM or Ctrl+C
PYTHONPATH=../../libs python -m grading.worker write --dry-run   # the write jobs it would claim
PYTHONPATH=../../libs python -m grading.worker write --check     # settings, database, Moodle for queued writes
```

- A `write` job writes **one submission version**, and only when every criterion of its marking table is
  resolved: the latest approval event of each (the one no later event is based on) is `approve` or `edit`.
  A version that is `stale`, has no usable draft set, has a criterion not approved (or rejected or revoked),
  or whose table total is not the assignment's maximum grade (`grade_scale_mismatch`) is refused, and the job
  ends failed with that code. Nothing is sent.
- **Moodle-side preconditions, before anything is recorded** (design §10.1; one function,
  `check_preconditions`, so the coming `grading write --dry-run` and `--check` report what the write would do):
  the assignment is graded in points (`not_graded_in_points`, precondition 5), marking workflow is on
  (`marking_workflow_off`, 3), and multiple marking is off: `markingallocation` present and 0
  (`multiple_marking`, 12; absent is refused). **Precondition 2:** the learner's submission is read again, and
  if its attempt, time modified or status differ from the fetch snapshot (or the learner's row is gone), the
  version becomes `stale` and the job fails `submission_changed`: the next fetch makes a new version. A snapshot
  without those fields blocks the write (`snapshot_incomplete`, design §5.4).
- **The grade and state before** are read and kept in `write_attempt.previous_state` (design §10.1 step 1), for
  the mentor's undo by hand: the grade (or none, or not readable) and the marking state. The feedback comment
  is recorded as not readable: no B4 function returns it before release (lab check 6).
- The grade is the sum of the approved scores. The feedback is one block per criterion (name, score out of
  points, the approved feedback), the text the mentor saw.
- Order (design §10.1): a `grading.write_attempt` row with status `intent` first, keyed by the version and the
  approval events, so **the same approval is never written twice**; then one `write_draft_grade` call
  (`libs/moodle_ws`: Moodle's own checks, one send with state `readyforrelease`, the read-back); then the
  attempt ends `written` (read-back verified), `unknown` (the answer was lost: the mentor decides, B4 R11, R14),
  `mismatch` (the read-back differs) or `refused` (the library's outcome as the reason). The version's state
  follows (`written`, `write_unknown`, `conflict`, `refused`), and each end is audited as `system:grading-write`.
  A write job has one attempt (the queue). **Nothing releases a grade.**
- **A library error before the send** (the library returns every failure at or after the send as a result,
  so an error that escapes means nothing reached Moodle) ends the attempt `refused`, with the error's class as
  the code (for example `grade_write_not_allowed`). `unknown` is kept for a send whose answer was lost.
- **An attempt left at `intent`** by a worker that stopped between recording the intent and ending it: when the
  write worker starts, every such attempt older than the recovery wait (below) becomes `unknown` (`worker_lost`; the version `write_unknown`; audited), and its running write job, which the
  queue never reclaims, ends `failed` (`worker_lost`). A later job for the same approval finds the attempt: an
  open old one is ended the same way, a recent one is left alone (`in_progress`), and an ended one is never
  written again (`already_ended`). LearnOps never writes again by itself (B4 R11): the mentor decides.
- **A worker that gave up on a job never sends late.** The runner cannot stop a handler thread past its time
  limit, so the send is gated: right before `mod_assign_save_grade` the transport checks that the job's lease is
  still held, both the keeper's `lease_lost` event and the database row (the same job, still `running`, this
  worker as owner, this claim's attempt count, lease not expired), since the event is set only after a renewal
  fails; and that the attempt is still `intent` and younger than `SEND_WINDOW_S` (120 s, database time);
  otherwise nothing is sent and the attempt ends `refused` (`send_stopped`; the same approval is never written
  twice, so the mentor approves again to write it; `grading write --dry-run` shows the explanation). A lease lost
  before the intent records nothing (`lease_lost`). The recovery wait is the send window plus the longest one
  Moodle call can take (`MOODLE_WS_DEADLINE_S` + `MOODLE_WS_TIMEOUT_S`) plus 60 s: 330 s with the defaults. So no
  send can still be under way when an attempt is marked `unknown`.
- `--dry-run` and `--check` list only queued write jobs: a write job is never reclaimed, so a crashed one is not
  shown as one the worker would claim.
- **Not yet:** the review pages that make the approval events (`grading write` and
  `POST /api/courses/{course}/write` queue the jobs). Tested on fakes only: no lab write through the worker yet.
- **Undo:** a written grade is undone by the mentor in Moodle while it is unreleased (manual undo, the guide on
  #186); LearnOps does not write it back. The library's write and undo steps were checked on the lab in L4.

**The draft worker** (`grading/jobs/draft_job.py`; FR-G-03; design §4.3d, §5.3, §9.5; §13 row 20):

```text
PYTHONPATH=../../libs python -m grading.worker draft             # until SIGTERM or Ctrl+C
PYTHONPATH=../../libs python -m grading.worker draft --dry-run   # the draft jobs it would claim
PYTHONPATH=../../libs python -m grading.worker draft --check     # model settings, database, call log; calls no model
```

- **When a draft is queued:** once a version's checks have their results. That is at once when its table has no
  `http_ok` check or the learner gave no demo link, and otherwise when the `http_check` job stores its result,
  in the same transaction. The key `draft:<version>:<check_run>:<prompt_version>` queues it once.
- **One model call per version** through `libs/model_interface` (`grade_draft`, prompt `grade_draft/v1`), with
  the identity-free `GradeDraftInputV1`: no learner id, name or Moodle id. The library makes its one retry for
  invalid JSON and logs every attempt to `shared.model_calls`; the worker configures the PostgreSQL call logger
  on a connection of its own, and the draft set keeps the id of its call's row (`Result.call_id`, returned
  with the call). When the library gives up after its retry there is no result, so that draft set keeps no
  id; the failed attempts are still logged.
- **Criteria left out of the call,** stored `unavailable` with the reason as their flag, never guessed:
  `checks_not_run` when one of their checks has no result (the sandboxed checks are not built yet; owner's
  decision, 18 Dec), and `no_evidence` for a judgement-only criterion with no excerpt to judge.
- **Each drafted criterion** is checked in code (§4.3d) and stored `ok`, `flagged` (the model asked for the mentor,
  a check failed or errored, the excerpt it was given was cut: `excerpt_truncated`, or it is judgement only:
  `judgement_not_checked`), or `unavailable` with the validation's reason. Excerpts go to judgement-only criteria
  (proposed); a criterion with checks is judged on them.
- **When the model does not help:** a provider that is down tries the job again (`model_unavailable`); the spend guard's refusals have their
  own reasons (`budget_exceeded` fails the job, `spend_unreconciled` is tried again while attempts remain, and each try is refused until an administrator records
  the reconciliation; once the attempts run out the job stays `failed`, and recording the reconciliation does **not** put it back in the queue (see
  "Putting a failed draft job back" below), `cost_ceiling_unknown` fails it: the prices are not set), and `model_log_unavailable` is left
  for a call record or spend figure that cannot be read; invalid
  output after the library's retry stores an `unavailable` draft set (`model_output_invalid`), not retried; a
  stale version is never drafted, and a draft set already made for the same check run and prompt is not made
  again. Nothing from inputs, prompts or model output is logged.
- **Putting a failed draft job back (by hand, owner only).** The queue retries only while attempts remain, and the pages have no Retry for a draft job
  that ended `failed`. There is no command for it. After the cause is fixed (for `spend_unreconciled`: the reconciliation is recorded and
  `SELECT shared.hosted_unreconciled_attempts();` returns 0; see the model interface README), the database owner puts the job back, one job at a time:
  `UPDATE grading.job SET status='queued', attempts=0, error_code=NULL, lease_owner=NULL, lease_expires_at=NULL, started_at=NULL, finished_at=NULL
  WHERE id='<job id>' AND type='draft' AND status='failed';` It should answer `UPDATE 1`; the draft worker then takes it. If a provider error
  happens again, the guard is shut again and the job fails again until a new reconciliation. This was done on the lab on 28 December 2026.
- **Fences** (review on #485): only a `fetched` or `checked` version is drafted (any other state fails the job:
  `version_not_draftable`); a check run must be the version's own (`check_run_mismatch`, `check_run_not_found`).
  The job's lease is checked right before the model call and again, with the job's and the version's rows
  locked, when the draft is stored: a job that lost its lease stores nothing. The runner stops a draft job after
  `DRAFT_MAX_RUN_S` (300 s), which covers the library's two attempts at the transport's 120 s timeout.
- **Settings:** `MODEL_PROVIDER` (`local` or `hosted`), `MODEL_NAME`, `MODEL_LOCAL_URL` and the database. **Not
  yet:** the library has no real transport to the lab model (Q19; decision 0032 is proposed), so outside tests a draft cannot be made yet;
  the worker sets the spending cap's spend source (design §4.2): with `MODEL_PROVIDER=hosted` it needs `MODEL_BUDGET_USD`, prices,
  shared migration `0004` and the role file's `EXECUTE` grant (`--check` asks for the grant), and a hosted call is refused once the
  recorded spend reaches the cap. **NOT VERIFIED:** a real hosted call. The review pages that show drafts are not built.
- **Undo:** stop the worker. A draft set is removed with
  `DELETE FROM grading.draft WHERE draft_set_id = '<id>'; DELETE FROM grading.draft_set WHERE id = '<id>';`
  (a test or lab database only). To draft the version again, set its state back with
  `UPDATE grading.submission_version SET state = 'checked' WHERE id = '<version>' AND state = 'drafted';`
  (`fetched` if it has no check run). Model call records
  stay in `shared.model_calls` (project retention).

## Web service (design §6.1; PRD SEC-01, SEC-02, SEC-09, OPS-02 to OPS-04)

```text
cd modules/grading
PYTHONPATH=../../libs:. python -m grading.web          # serves on GRADING_WEB_PORT (default 8030)
```

- `GET /health`: status, version, whether the database answers, and how many workers sent a heartbeat in
  the last 120 s (proposed: the default job lease). No session needed, no other data. `status` is
  `degraded` when the database is not set or does not answer; the answer is still HTTP 200.
- `GET /api/session`: your role and course from the LTI gateway's session (tool `grading`), never your
  name, email or `sub`. A learner or any other role is refused (EXT-07). It also returns `csrf_token`: the
  pages send it back in `X-LearnOps-CSRF` on every change (SEC-09). It is derived from the session cookie
  (which the page cannot read), is never logged, and the answer is not cached.
- Every refusal is `{code, message, hint}`; the codes and sentences are in `grading/messages.py`
  (`ERRORS`). One JSON log line per request: request id, route template, status, time, and the LTI `sub`
  and course id of a checked session; never the path, query, cookie or a name.
- **Course access (part 2, SEC-02):** every other route is under `/api/courses/{course}`, where `{course}`
  is the Moodle course id (B3 makes it the launch's context id). A mentor and an administrator alike reach
  only the course they launched from (design Q35); another course is 404. The course's site is read from
  `shared.course_link` by issuer plus context id, never the id alone, on a read-only connection; a course
  with no link is 403 `course_not_linked`. Nothing writes that table yet, so every course route refuses
  until it does. Without `GRADING_DATABASE_URL` course routes answer 503.
- **CSRF (part 2, SEC-09):** a route that changes something needs the session's token (the `csrf_token` of
  the gateway's `GET /lti/session`) in `X-LearnOps-CSRF` and an `Origin` equal to `GATEWAY_BASE_URL`, the
  address users open (the shared variable the gateway and Video read). Without it such routes answer 503.
- A test walks the route table, into included routers with their prefix and router-level checks: any route
  other than `/health` and `/api/session` without course access, or a change without the CSRF check, fails it,
  and so does a mounted app or any route type the check does not know. The one mount it lets through is the
  page server at exactly `/app` (below).
- **`/app/`, the review pages** (design §6.1, SEC-05): when `GRADING_STATIC_DIR` names the folder that
  `npm run build` makes in `frontend/` (`frontend/dist`), the service serves it at `/app/` through
  `libs/page_server`: a content security policy (`frame-ancestors 'self'`, so Moodle shows them in a new
  window, not a frame), `nosniff`, no referrer, the page itself never cached and the hashed assets cached
  for good. The pages are static and hold no data; everything they show comes from the routes above, with
  their checks. A folder without `index.html` stops the service at start with the setting's name. Empty:
  nothing is served at `/app/`. The gateway's `GRADING_APP_URL` points at `https://<gateway host>/grading/app/`.
- **`POST /api/courses/{course}/fetch`** (FR-G-01): a mentor or administrator of the launched course asks
  for a fetch, with the CSRF token. It queues a `fetch` job for the course's site and Moodle course id from
  `shared.course_link` (never from the request), using `queue_course_fetch` (shared with `grading fetch`):
  while a fetch of the course is still `queued` or `running`, a double click or concurrent request returns
  that job (`new: false`); once it has finished, the next request queues a new run
  (`fetch:<site>:<course>:all:<run>`). Answer:
  `202 {"job", "status", "new"}`. Each request is audited as `fetch` (who, issuer, course; the job, site,
  course and whether it was new) in the same transaction as the queuing. Failures are logged by exception
  class (`error_type`) only. Without a database: 503. The fetch
  worker (`python -m grading.worker fetch`) runs the job. **Undo:** cancel the job before it runs (the SQL
  under `grading fetch`).
- **`GET /api/courses/{course}/jobs`** (UI-04, design §6.1): the status page's list: the course's jobs,
  newest first, each as below, and `more` (true when older jobs were left out). `?status=` one of queued,
  running, done, failed, cancelled; `?limit=` 1 to 200 (default 50). Anything else is 400 `bad_job_filter`,
  never repeated back. Read-only.
- **`GET /api/courses/{course}/jobs/{job_id}`** (UI-04, design §6.1): returns the course-scoped job id,
  type, status, the submission version it is about (`version`, or null), attempts, schedule and lifecycle
  times, stable error code, and the matching worker's last heartbeat. It never returns the job payload,
  the requester or the lease owner. The response is not cached.
- **`POST /api/courses/{course}/jobs/{job_id}/cancel`** (design §6.1): requires CSRF and cancels a queued
  job, or a running `check` job, recording `job.cancel` in the same transaction. A missing job is 404; any
  other job is 409, because its handler cannot be safely interrupted. A running check job loses its lease, so
  the sandbox worker sees this at its next heartbeat (at most a third of the lease, 40 seconds by default),
  takes no further step, removes the containers and volume and submits nothing. A command already running is
  not interrupted: it ends by itself or at its time limit. No draft follows a cancelled check job.
- **`GET /api/courses/{course}/submissions?page=N`** (FR-G-05, design §6.1; `web/review_route.py`): the
  course's current versions (stale ones are left out), 50 a page, ordered by assignment and learner. Each row:
  version id, assignment idnumber, the learner's Moodle user id (LearnOps stores no names), state, the latest
  draft set's status (a discarded set is never shown), its total (only when every criterion has a score), how many criteria are flagged
  or unavailable, and `similar`: how many similarity flags of the version no mentor has acknowledged yet. A page that is not a whole number from 1 is refused with `bad_page`, without repeating it.
- **`GET /api/courses/{course}/submissions/{version}`**: per criterion, its name, points and full-marks text;
  the draft (score, status, flags, evidence with quotes, feedback); its check results; and the current
  decision (the latest approval event: id, action, score, feedback), whose id a decision sends back as
  `based_on_event_id`. **`preview`**: the total, the points total and the exact feedback text the write
  would send, built by the write worker's own function (`write_job.comment_text`): each criterion's decision,
  or its draft before one. It is null while a criterion has no score, is rejected or is out of range, and for
  a draft set the write would not use (only an `ok` set is written). Opening it is audited as `submission.view` (ids only; an access event, design §6.4).
  Another course's or site's version is 404 `submission_not_found`. Evidence quotes and feedback are
  learner-originated or model-written: they are returned as JSON data and the page escapes them (§9.5).
  **`similarity`**: the version's similarity flags from either side of the pair (FR-G-04, design §3.1): flag
  id, kind, score, threshold, the other version, its learner's Moodle user id and state, and when a mentor
  acknowledged it (never who). A flag is an indicator to look at, never a plagiarism decision (PRD C3.11).
  **`write`**: the version's latest write attempt, or null when none was made: `attempt` id, `status`
  (`intent`, `written`, `unknown`, `conflict`, `refused`, `mismatch`), `error_code`, `at` and `retryable`. It
  is true only while the version is `refused` or `write_unknown`, the attempt ended refused or unknown, and
  Moodle does not already hold the grade (`needs_mentor_confirmation`: the mentor confirms that one in Moodle);
  false once a retry is queued. The page shows it under "Writing to Moodle", with **Send this grade again**
  for a retryable one: it asks first, then posts the retry route above (CSRF) and shows the service's own
  refusal if it says no. The page never calls Moodle.
  Both are read-only (the view writes only its audit entry) and not cached.
- **`POST /api/courses/{course}/submissions/{version}/approve-all?draft_set=<id>`** and
  **`POST /api/courses/{course}/approve-unchanged`** (FR-G-05 bulk approve, FR-G-07; `web/approve_route.py`):
  both need the CSRF check. A version is approved in bulk only when it is clean: not stale, not queued or
  written; its latest draft set that is not discarded (the one the review view shows) is usable with a draft for every criterion; every draft is `ok` (none
  flagged or unavailable: the guide's pilot rule, 26 Nov 2026); no criterion is decided yet; and no similarity
  flag on the version, on either side of the pair, waits for a mentor's acknowledgement (decided by owner and
  peer, 21 Dec 2026: the mentor looks at a flag before anything is approved in bulk). Then one
  `approve` event per criterion keeps the drafted score and feedback (before and after are the same), the
  version becomes `approved`, and one audit entry (`approval.approve_all` or `approval.approve_unchanged`,
  ids and the criteria count) is written, all in one transaction. The version row is locked and the
  approval table's unique index refuses a second first decision, so two mentors at once approve once.
  `approve-all` names the draft set the page showed: after a redraft it is refused with `draft_changed`;
  otherwise `needs_review`, `similarity_not_acknowledged`, `already_decided`, `version_stale`, `not_reviewable` or `no_usable_draft` say
  why. `approve-unchanged` returns how many it approved, their ids, and how many it skipped, by reason
  (`similar` for an unacknowledged similarity flag).
  **Undo:** events are never deleted; a mentor revokes a decision (below).
- **`POST /api/courses/{course}/submissions/{version}/criteria/{key}/approve`**, **`/edit`**, **`/reject`**
  and **`/revoke`** (FR-G-05, FR-G-07; design §5.3, §6.1; `web/decision_route.py`): one criterion, with the
  CSRF check. Body: `based_on_event_id` (the decision's `event` from the detail view, null before the first),
  optionally `draft_set` (the set the page showed), and for `edit` a `score` from 0 to the criterion's points
  and `feedback` (text, at most 10000 characters). Each saves one append-only event with the score and
  feedback before and after; `approve` keeps the current values, `reject` and `revoke` keep none. If
  `based_on_event_id` is not the criterion's latest event, someone else decided meanwhile: 409
  `edit_conflict`, nothing saved, and the page keeps what was typed. The version becomes `approved` when
  every criterion's latest event is an approve or edit, and goes back to `drafted` when one is not. Audited as
  `approval.approve` (`.edit`, `.reject`, `.revoke`) with ids only. Other refusals: `no_score` (approve with
  no drafted score: use edit), `decision_unchanged`, `nothing_to_revoke`, `bad_score`, `bad_feedback`,
  `bad_decision` (a body that cannot be read; never repeated), `criterion_not_found`, `no_usable_draft`
  (only an `ok` draft set can be decided, as only it is written), `draft_changed`, `version_stale`,
  `not_reviewable`. Nothing reaches Moodle here. **Undo:** `revoke` withdraws an approval; events are never
  deleted. **Not yet:** the pages.
- **`POST /api/courses/{course}/write`** (FR-G-06; design §6.1, §10.1; `web/write_route.py`): with the CSRF
  check, queues one `write` job per version of the course that is fully approved and not stale, with
  `requested_by` set to the mentor, and moves it to `write_queued`; the jobs and one `write.queue` audit entry
  (ids and counts) are saved together or not at all. It never calls Moodle and never sends a grade (OPS-10):
  the write worker checks every precondition, Moodle's included, before its one call, and nothing is ever
  released. **The Submissions page calls this route** with its button "Write approved grades to Moodle…" (it asks
  first; every sentence is in `frontend/src/strings.ts`). Each version is locked while it is checked, as the decision routes lock it. Returns 202 with the
  `run`, `queued`, `jobs`, `waiting` (not yet approved), `already_queued` (the same approval was queued before;
  it is never queued twice) and `refused` (counted by reason, e.g. `score_out_of_range`). 503
  `database_not_configured` or `database_unavailable` when nothing could be queued. **Undo:** as for
  `grading write`: cancel the queued job (the cancel route above) and set the version back to `approved`.
- **`POST /api/courses/{course}/write-attempts/{attempt}/retry`** (FR-G-06, PRD C3.8; design §6.1, §10.1;
  `web/retry_route.py`): with the CSRF check, a mentor asks for a write to be sent again. LearnOps never
  resends by itself (B4 R8, R11). Only the version's latest attempt, and only when it ended `refused`, or
  `unknown` with anything but `needs_mentor_confirmation` (Moodle already holds the intended values: the mentor
  confirms that one). It queues one `write` job for a **new attempt** with its own key (the approval's key plus
  `:r<n>`; the job's payload is `{"retry": n}`), and the worker runs every precondition again, so a write that
  did reach Moodle is refused by precondition 13 (`REFUSED_ALREADY_GRADED`), not sent twice. The job, the
  version's `write_queued` state and one `write.retry` audit entry (ids only) are saved together; two clicks
  get the same job. Answers 202 with `attempt`, `job`, `retry`. Refused, with nothing changed: 404
  `write_attempt_not_found` (or another course's), 409 `write_attempt_superseded`, `write_not_retryable`
  (`written`, `mismatch`, `conflict`, or Moodle already holds it), `version_stale`, `write_approvals_changed`
  (send it with the write route instead). **Undo:** cancel the queued job before it runs; a sent grade is
  undone in Moodle by hand. The submission page has the button (below); not run in the lab.
- **`POST /api/courses/{course}/submissions/{version}/redraft`** (FR-G-03, FR-G-05; design §6.1, §6.4;
  `web/redraft_route.py`): with the CSRF check, a mentor asks for a new draft of a version that is `drafted`,
  `in_review` or `approved` (owner's proposal). In one transaction, under the version's row lock: the draft set
  the review view shows is marked `discarded` (reason `redraft`; its drafts and approval events stay, in
  history); a new check run copies that draft's check results with their original times; the version goes back
  to `checked`; one `draft` job is queued for the new run; and one `redraft` audit entry (ids only) is written.
  The demo link is not tested again (only the finished job's payload held it, and retention empties it): a
  new fetch re-tests it. Answers 202 with the version, job and check run. Refused, with nothing changed:
  `submission_not_found` (404) and `redraft_not_allowed` (409: another state, including a second click
  before the new draft is done, or a write queued or done). **Undo:** nothing is deleted, so the history
  needs none; to stop the new draft before it runs, cancel its job (`POST .../jobs/{id}/cancel`); the version
  then waits without a shown draft set until the next redraft or fetch.
- **`GET /api/courses/{course}/assignments`** and **`POST /api/courses/{course}/assignments/{cmid}/confirm`**
  (FR-G-01; design §4.1, §6.1, Q71; `web/assignment_route.py`): the list is the course's assignments as the
  last fetch saw them (`cmid`, name, status, maximum grade, number of criteria, when seen), each with its
  confirmed B1 `idnumber` and when, or `null`; never who confirmed it. The confirmation, with the CSRF check,
  takes `{"b1_idnumber": "..."}` in the B1 form (lower-case letters and digits separated by single hyphens,
  at most 100 characters) and stores the pair and one `assignment.confirm` audit entry (ids only) together.
  Refused, with nothing changed: `assignment_not_found` (404; not in the course's list), `bad_idnumber` (400),
  `assignment_already_confirmed` and `idnumber_already_confirmed` (409; a confirmation is made once, and one
  B1 assignment is never two Moodle assignments). The list of the course's B1 assignments comes to the page
  from Studio's route, not through this service, so only the form of the `idnumber` is checked here.
  **Undo** (an administrator, with the database owner's account; the application role never deletes a pair):
  `DELETE FROM grading.assignment_key WHERE site_id = 'moodle53' AND moodle_course_id = <id> AND cmid = <cmid>;`.
  Versions already fetched keep the `idnumber` they were stored with.
- **`POST /api/courses/{course}/flags/{flag}/acknowledge`** (FR-G-04; design §3.1, §6.1; `web/flag_route.py`):
  with the CSRF check, records that a mentor looked at a similarity flag: who (the LTI `sub`) and when, once,
  with one `flag.acknowledge` audit entry (ids only) in the same transaction. Nothing else changes: the flag
  stays shown, and no draft, decision or grade moves. Bulk approve is not changed by it. Refused, with nothing
  changed: `flag_not_found` (404; not a flag of this course) and `flag_already_acknowledged` (409).
  **Undo** (an administrator, with the database owner's account; the application role cannot clear it):
  `UPDATE grading.similarity_flag SET acknowledged_by = NULL, acknowledged_at = NULL WHERE id = '<flag>';`.
- **`GET /api/courses/{course}/flags/{flag}/matches`** (FR-G-04; design §3.1, §6.1; `web/matches_route.py`):
  for one similarity flag, the files and line ranges of each submission whose stored hashes the other one
  shares: paths and numbers only, never source text or hashes. The mentor asks for it with "Show where" on the
  flag; it is a separate route because a fingerprint can be 262,144 bytes and one version can have many flags.
  It reads only (a read-only connection) and changes nothing, so there is nothing to undo. Cut at 20 files a
  side, 20 ranges a file and 200 characters of a path, with `truncated: true`. If a fingerprint of the pair is
  gone or damaged, the answer is `available: false`: "could not look", never "no match". Refused:
  `flag_not_found` (404; not a flag of this course). A report flag's file is the report, and its lines are lines
  of the report text.
- The pages are in section "Review pages" and are built into the image (section "Docker"). The Compose service is `grading-web`. Settings: the queue's
  `GRADING_JOB_LEASE_S` and `GRADING_JOB_MAX_ATTEMPTS` are read at start; a bad one stops the service with
  its name.

**Check:** `curl http://127.0.0.1:8030/health`; with the pages, `curl -I http://127.0.0.1:8030/app/` shows the
`content-security-policy` header. **Undo:** stop the process; it stores and changes nothing. To stop serving
the pages, empty `GRADING_STATIC_DIR` and restart.

## Smoke test for the harness (FR-C-08; design row 27, T42)

`python -m grading.smoke` acts as a mentor against a running Grading service, on the course the integration
harness restored. The guide decided on 20 Dec 2026 that the harness calls this one command. **NOT VERIFIED:**
it has only run against a fake service; the first real run is on the lab tools host.

```
PYTHONPATH=../../libs python -m grading.smoke             # run the steps
PYTHONPATH=../../libs python -m grading.smoke --check     # settings complete? runs no step
PYTHONPATH=../../libs python -m grading.smoke --dry-run   # what it would do; runs no step
```

- **Steps, in order:** `health` (`/health` answers with its database ok), `session` (the mentor's gateway
  session is accepted), `course_access` (the course's job list opens), `fetch` (one fetch is queued and followed
  until it ends), `submissions` (the review list answers), `draft` (a usable draft appears), `write`.
- **Never writes to Moodle:** `write` is always `not run`, because a mentor approves every grade. The only change
  it asks for is the one fetch.
- **`not run`, not a failure:** `submissions` when the fetch stored nothing (no assignment of the course is
  confirmed for Grading yet, or none was submitted); `draft` unless `GRADING_SMOKE_DRAFTS=true` (it needs the
  model), or with nothing to draft. A refused session (not a mentor, or 401) or the initial course-access check
  (403, 404: not linked, not this mentor's) makes the whole test `not run`. After course access passes, a refusal
  fails the current fetch, submissions or draft step; earlier completed steps keep their result.
- **Result:** the same shape as Video's smoke test, so the harness reads both alike. The last line of stdout is
  one JSON object, `{"status": "pass|fail|not run", "steps": [{"name", "status", "detail"}]}`, with fixed
  phrases and the service's own error codes only: no address, token or path. Exit **0** pass, **1** fail (a step
  failed or the time limit ran out; the steps after it are `not run`), **2** not run (a setting is missing or
  wrong, or the initial session or course access was refused).
- **Settings,** from the environment only, never the command line (in `.env.example`):
  `GRADING_SMOKE_BASE_URL` (https, optionally with the proxy's prefix such as `/grading`; plain http only for
  localhost, 127.0.0.1 and [::1], because the session goes with every request), `GRADING_SMOKE_SESSION` (the
  gateway session of the harness's mentor launch; a secret), `GRADING_SMOKE_COURSE` (the Moodle course id the
  harness restored), `GRADING_SMOKE_TIMEOUT_SECONDS` (300), `GRADING_SMOKE_POLL_SECONDS` (5),
  `GRADING_SMOKE_DRAFTS` (false). Redirects are never followed.
- **Undo:** nothing to undo in Moodle. What the fetch stored for the harness's temporary course is test data;
  the retention command deletes it after `GRADING_RETENTION_DAYS`, or at once with the fetch undo SQL in
  "`grading fetch`" above, using the course id.

## Model comparison study (FR-M-03; design §11.2, §11.4, §12.5)

`python -m grading.bench` is the design's `model-bench`. It drafts every B8.6 grading item with one provider,
scores the drafts against the B8.4 mentor reference grades and writes a report. Run it once per provider, then
put the runs side by side. **PROVISIONAL and NOT RUN on a real model:** only the fake provider has been used.
The local transport is not built yet, and the hosted provider waits for the guide (Q19). The rubric is not
frozen, so every report says PROVISIONAL.

```
MODEL_PROVIDER=local PYTHONPATH=../../libs python -m grading.bench run --set b8.6 --provider local --out ../../out/local
PYTHONPATH=../../libs python -m grading.bench run --set b8.6 --provider local --out DIR --check     # calls nothing
PYTHONPATH=../../libs python -m grading.bench run --set b8.6 --provider local --out DIR --dry-run   # calls nothing
PYTHONPATH=../../libs python -m grading.bench compare ../../out/local/report.json ../../out/hosted/report.json --out comparison.md
```

- **Same inputs and prompt for every provider** (module rule 7). Each item is one B8.4 submission, built by the
  draft job's own `plan_draft` and sent through the draft worker's `run_grade_draft` call (`grade_draft/v1`).
  The check results are the B8.4 author's expected outcomes (`expected.yaml`): no check and no learner code is
  run. The report and README excerpts are scrubbed and capped like the fetch worker's. `compare` refuses runs
  with different prompt versions.
- **Grading drafts only.** Chapters and summaries are reported as not run (design §12.5, option A, proposed and
  waiting for the guide). Practice is reported as not run because it is Release 5 stretch work.
- **Measures (design §11.2, provisional):** within one band, with its 95 % Wilson interval; exact band; mean
  absolute error; the share more than two bands above the reference; criterion scores exact and wrong by score
  (the score part of Q48). Reliability: drafts with an unavailable criterion have no total. Transport failures
  are counted on their own, never as wrong answers. Cost is the sum of `cost_estimate` of the call that gave
  each draft, so retries are not counted twice; calls without a cost are counted separately.
- **Not measured:** mentor review time needs the timed session (Q46). The judged part of the wrong-answer rate
  needs a blinded mentor. The bench sets the same spend source, so a hosted run stops at `MODEL_BUDGET_USD` (PRD A15.5); the cap is the guide's, agree it before a
  hosted run.
- **Provider:** `--provider` must match `MODEL_PROVIDER`. There is no silent switch. Every call is logged to
  `shared.model_calls` through `GRADING_DATABASE_URL`, like a draft worker's call.
- **Report:** `report.json` and `report.md` in a new folder; an existing folder is refused. Numbers and
  submission ids only: no submission text, excerpt or model feedback. Nothing goes into
  `testdata/b8-6-model-comparison/results/` until `rubric.yaml` says `frozen: true`. Exit **0** done, **1**
  `--check` found a problem (or `compare` found different prompts), **2** a setting or the set is wrong.
- **Undo:** delete the report folder. The `shared.model_calls` rows stay: they record what was called.

## Timed grading study (PRD G-4, acceptance A2; design §11.2, Q46)

`python -m grading.timing` reads the recording sheet of the timed study and reports the G-4 figures. **PROVISIONAL and NOT RUN
with mentors:** the definitions are the guide's pilot ones (Q46) and no real session has been timed. The steps for the mentors are in
[docs/grading-timing-protocol.md](../../docs/grading-timing-protocol.md).

```
PYTHONPATH=../../libs python -m grading.timing times.csv --check                      # validates the sheet, prints no figures
PYTHONPATH=../../libs python -m grading.timing times.csv --plan plan.csv --dry-run    # prints the report, writes nothing
PYTHONPATH=../../libs python -m grading.timing times.csv --plan plan.csv --out report.md   # prints and writes a new file
```

- **The sheet (recording sheet v2)** is a CSV with **one row per grading attempt**, valid or not: `mentor`, `submission`, `mode` (`manual` or
  `assisted`), `session` (1 or 2, the sitting), `attempt` (1, 2, ...), `status` (`valid` or `invalid`), `reason` and `authorised_by` (both empty for a
  valid attempt), `start`, `end` (ISO 8601), `idle_gaps`, `idle_seconds`, and optionally `machine_seconds`. An invalid attempt needs one of
  `tool-failed`, `draft-missing`, `saw-draft-first`, `interrupted`, and an `authorised_by` that is not its own mentor. `mentor` and
  `authorised_by` must be labels (`mentor-01`, `peer-01`: lower-case letters, digits and `-`, at most 32), never a name, and `submission` must be a B8.4
  id such as `s001`; anything else is refused, so the sheet cannot hold a name or text from a submission. An unknown column is ignored and reported so
  nobody keeps notes in it. The older nine-column sheet is refused with a message saying what to add.
- **The plan** (`--plan`) is a second small CSV, `submission,first`, written before session 1: the assigned order. Without it the report says the
  assigned order is not known and shows only the actual order.
- **Active time** is `end` minus `start` minus `idle_seconds`. Each idle gap is a pause of more than 3 minutes (Q46), so `idle_seconds` must be at
  least 180 times `idle_gaps`. Machine time (the assisted job's own time) is reported on its own and never counted.
- **Pairing:** only `valid` attempts are timed. An `invalid` attempt never pairs but is kept and listed with its reason and who authorised it. A
  submission with two valid attempts in one mode, with no valid attempt in a mode, with times both with and without a time zone, with the same start
  in both modes, or missing from the plan is left out and named.
- **Order:** the actual order is which valid attempt started first, read from `start`, not from `session`. The assigned order is the plan. The report
  gives the counterbalance and the reduction by assigned order as the main result, and the same by actual order as a check, never mixed. It gives the
  gap between the two assigned-order reductions in percentage points, and names the submissions where the assigned and actual order differ.
- **A wrong row stops the figures:** a row or plan line that is dropped (a malformed invalid attempt, a bad label) would change the exposure and
  invalid-attempt counts, so no figures are printed until it is fixed (`--check` lists them, exit 1). An unknown column is only a warning.
- **Pass rule:** the median assisted time is at least 50 % below the median manual time, on the **same submissions**. The report also shows a 95 %
  interval (the submissions resampled with a fixed seed, so the same sheet gives the same interval) and whether the order was counterbalanced (the
  numbers done manual first and assisted first differ by at most one). It counts the submissions with an earlier
  invalid attempt (an exposure the plan did not count on) and shows the reduction without them, counts the reruns and shows the reduction without the
  pairs that include one, and says how many pairs had the same mentor in both modes. The interval is wide with few submissions, and the report says when it reaches below the target.
- **No contact:** it reads the sheet and the plan and writes at most `--out` (never overwriting). It does not call Moodle, the database or a model, and
  it logs nothing. Exit **0** done, **1** `--check` found a problem or nothing could be paired, **2** a file cannot be used.
- **Not built:** the tool does not record when a mentor opens a submission in the review view; the assisted start comes from the mentor's
  recorded time for the pilot (a view event is a separate change for the guide).
- **Undo:** delete the report file. Nothing else changes.

## Docker (OPS-01, OPS-10)

One image (`modules/grading/Dockerfile`, built from the repository root) runs the web service and each
worker; `compose.yaml` picks the command. From the repository root, with the settings in `.env`:

```text
docker compose build grading-web
docker compose up -d grading-web grading-worker-fetch grading-worker-http-check grading-worker-write grading-worker-similarity
docker compose ps                     # each shows healthy within about a minute
docker compose logs grading-worker-fetch
```

- **The database account** in `GRADING_DATABASE_URL` is the `grading_app` role (`db/grading_app_role.sql`),
  never the owner. The migrations are not in the image: run `python -m db_migrate up` from a checkout first
  (section "Database").
- **`grading-web`** listens on 8030 inside the container, published on `127.0.0.1:${GRADING_WEB_PORT}` only;
  the reverse proxy's `/grading/` route decides what is public. Its health check is `GET /health`.
- **One worker per job kind**: fetch and write call Moodle and get the Moodle settings; http_check calls only
  learners' demo links and gets none; similarity compares fingerprints in the database and gets none, but gets the
  similarity settings (the fetch gets the same `GRADING_SIMILARITY_K` and `GRADING_SIMILARITY_WINDOW`); draft is the only one with the model settings and is **off** unless
  started with `docker compose --profile model up -d grading-worker-draft`, once the model is set up. A worker's
  health check is `python -m grading.worker_health <kind>`: healthy while this container's heartbeat is less than
  120 s old. It reads one row and never calls Moodle or the model (the full `--check` would call Moodle every
  30 s while jobs wait).
- **Number settings** (`GRADING_JOB_LEASE_S`, `GRADING_JOB_MAX_ATTEMPTS`, `GRADING_RETENTION_DAYS`,
  `GRADING_EXCERPT_MAX_CHARS_REPORT`, the `GRADING_SIMILARITY_*` settings) refuse an empty value, so Compose passes the code's defaults when `.env`
  leaves them out.
- **A lab Moodle with a private CA** (the 5.3 lab): set `GRADING_MOODLE_CA_FILE` to the CA certificate on the
  host and add `-f modules/grading/compose.lab-ca.yaml` after `-f compose.yaml`. Only the fetch and write
  workers trust it.
- **The review pages are in the image** (FR-G-05): a Node stage builds `frontend/` from its lock file
  (`npm ci --ignore-scripts`, then `npm run build`), and only the built files are copied into the final image, which
  has no Node. The image sets `GRADING_STATIC_DIR=/srv/grading-pages`, so `grading-web` serves them at `/app/` (behind
  the gateway: `/grading/app/`). Behind nginx's `location /grading/ { proxy_pass ...; }` set
  `GRADING_PUBLIC_PREFIX=/grading` in the lab `.env` (Compose passes it to `grading-web` only; a variable missing from
  `compose.yaml` never reaches the container): nginx removes the prefix, and the redirect from `/app` to `/app/` puts it back
  (empty: no prefix; a `.` or `..` part is refused at start). Check: `/grading/app` answers 308 to `/grading/app/`. **Undo:** to stop serving them, run the container with `GRADING_STATIC_DIR` empty
  (a `docker run -e GRADING_STATIC_DIR=` or an `environment:` line in a Compose override) and restart `grading-web`.
- **Checked on 20 Dec 2026 on a laptop**, not the lab: the image built; it runs as `learnops`; with a throwaway
  PostgreSQL, `/health` answered `ok` with one recent worker, a running http_check worker's health check passed
  and a fetch health check in the same container failed; `docker compose config` accepted both files.
  **NOT VERIFIED:** on the tools host, behind the gateway, and the fetch and write workers against Moodle.
- **Checked on the tools VM, 21 Dec 2026** (the lab, test data only; from its own checkout and Compose project, with the
  `grading_app` login; this replaces "not verified on the tools host" above, but not the Moodle part). Migrations 0010
  and 0011 were applied (0001 to 0009 already were; 11 of 11 now). `grading_app_role.sql` ran as the table owner: the role
  can log in, is not a superuser and cannot create databases or roles, with 38 table grants. The web service and the fetch,
  `http_check`, write and similarity workers started and reported healthy; `/health` said `status: ok`,
  `database: ok` and 4 recent workers; one launch from a Moodle 5.3 course (as a site administrator) reached
  `/api/session` through the gateway and nginx and returned the role and the course from the launch.
  **NOT VERIFIED:** a fetch through the worker against Moodle (the service token is set, no job has run); the
  `http_check` and similarity jobs; the write worker; a learner launch and a mentor-only launch.
- **Review pages seen on the tools VM, 22 Dec 2026** (the lab, test data only). `grading-web` was rebuilt from `main` with
  #581: the build's `npm ci` ran on the VM's network, the container was recreated and all five services were healthy, `/app/`
  answered 200 and `/health` said `status: ok`, `database: ok`. After a launch from the Moodle 5.3 course "B4 test" (as a
  site administrator), `/grading/app/` showed the "Grading assistant" page for that course: the Submissions, Status and
  Assignments links, the "Approve unchanged drafts" panel and, below it, the message "This Moodle course is not linked to
  LearnOps yet." The cause of that message is being confirmed with the LTI owner and is not recorded here.
  Only this landing page was seen, once, as a site administrator; its links were shown, not followed.
  **NOT VERIFIED:** the Submissions list with data (needs a fetch), the Status page and the Assignments page; keyboard
  and phone use; a learner launch and a mentor-only launch.
- **Undo:** `docker compose stop grading-web grading-worker-fetch grading-worker-http-check grading-worker-write grading-worker-similarity`
  (and `grading-worker-draft`), then `docker compose rm` the same names. A job a stopped worker held is taken
  again after its lease; a write job is never taken again (section "The write worker"). What the workers stored
  is removed with the SQL in the sections above.

### Installing on a shared tools VM (what was done on 21 Dec 2026)

For a VM where the database and other modules already run in Docker. Nothing here touches another module's containers,
files or data. **Undo:** the "Undo" bullet above, then `grading_app_role_undo.sql` as the owner (stop the services
first: a role with open connections cannot be dropped).

1. **Your own checkout and Compose project.** Clone the repository into your own folder; the folder name is the project
   name (`learnops-grading`), so its containers and network do not mix with another module's.
2. **A dump first.** `pg_dump -Fc` of the database, run inside the database container and saved in your own folder with
   mode 600; read it back with `pg_restore --list` before going on.
3. **Migrations.** The database container publishes no port, so `db_migrate` runs from a one-off
   `python:3.12-slim-bookworm` container on the database's Docker network, with the checkout mounted read-only,
   `psycopg`, `psycopg-binary` and `PyYAML` installed at the versions in `requirements.txt`, and `DATABASE_URL` passed
   by name (`-e DATABASE_URL`), never written on the command line. **`up` applies every module's pending
   migrations**, not only Grading's: run `up --dry-run` first on a shared database and read the list.
4. **The role.** Run `modules/grading/db/grading_app_role.sql` as the table owner through the database container
   (`psql -v ON_ERROR_STOP=1 < the file`), then set the password in an interactive `psql` with `\password grading_app`.
   The password never goes on a command line, in chat or in a file in the repository.
5. **`.env`** in your checkout, mode 600 and listed in `.git/info/exclude`: `GRADING_DATABASE_URL` (the database
   container's name as host), the Moodle address and service token, `GRADING_MOODLE_CA_FILE`, `GATEWAY_BASE_URL` and
   `GRADING_LTI_GATEWAY_URL` (the gateway container's name and port on the shared network). Write it with silent
   prompts (`read -s`) so no secret is shown. **`GATEWAY_BASE_URL` must start with `https://`** (or `http://`): without
   the scheme `grading-web` logs a configuration error and restarts in a loop while the workers stay healthy.
6. **A Compose override** (not committed) that adds the five Grading services to the database's existing network as an
   external network, next to their own.
7. **Start only Grading's services,** by name, with the lab CA file after the main file:
   `docker compose -f compose.yaml -f modules/grading/compose.lab-ca.yaml -f <override> up -d grading-web
   grading-worker-fetch grading-worker-http-check grading-worker-write grading-worker-similarity`. The draft worker stays
   off until the model is decided (Q19).

## Review pages (`frontend/`; FR-G-05 in part, design §6.1; PRD C3.4, UI-01 to UI-07)

React and TypeScript, built with Vite to static files, the same setup and pinned versions as Video's pages. This first
part is **the submissions list**, read only: learner (Moodle user id; LearnOps stores no names), assignment, draft total,
what needs attention (flagged or unavailable criteria), and state, 50 a page. The course comes from the launch's session
(`/api/session`), never from the address. A learner sees only the service's refusal (EXT-07). Every text is in
`src/strings.ts` (UI-07); a refusal shows the service's message and hint (UI-05). Learner or model text is printed as
text, never as HTML (§9.5). Below 40rem each row is a card, so nothing scrolls sideways at 375 px, 683 px or 1366 px
(UI-02, checked in a browser at the three sizes).

**The submission detail** (`#/submissions/<version>`, opened from the list): per criterion the draft score
and status, its flags in plain words, the draft feedback, the evidence (a quote from the learner's work is set apart and
labelled as such, design §9.5), each check with its result, and the mentor's decision if there is one. At the bottom,
the exact total and feedback text the write would send, and that LearnOps never releases a grade. That preview is a
field the service adds with this page (`preview: {total, points_total, text}`, null until every criterion has a score
and none is rejected; built from the write's own composition, design §9.5); until then the page says when it appears.

**Decisions** (FR-G-05, FR-G-07): per criterion Approve, Edit (score and feedback, checked before sending, feedback at
most 10000 characters), Reject and Withdraw approval (revoke), each sent with the decision it replaces
(`based_on_event_id`) and the draft set shown (`draft_set`, design §6.1), so a decision someone else made meanwhile, or a
newer draft, is refused (409 `edit_conflict`, `draft_changed`) and the typed text stays in the form. The buttons follow
the service's rules: an approved criterion offers Withdraw instead of Approve, a rejected one does not offer Reject
again, and a submission whose draft set is not usable offers no decisions. "Approve all criteria as drafted" appears when every
draft is ready and nothing is decided, and names the draft set shown. On the list, "Approve unchanged drafts" asks first,
then says how many were approved and how many are left. Past review (queued, written, out of date) the buttons are gone.
Every change is a POST with the session's CSRF token in `X-LearnOps-CSRF` (SEC-09): the page reads it from
`/api/session` as `csrf_token`; without it the page says it cannot save and sends nothing.

**Status page** (`#/jobs`; PRD UI-04, design §6.1): "Fetch submissions from Moodle" queues a fetch (or says one is
already waiting); the course's 50 newest jobs with their status, attempts, start time, the worker's last heartbeat, the
reason of a failure and a link to the submission; Cancel for a job that is still waiting or a running check; Refresh. Everything comes from
the service, so the page can be left and opened again.

```
cd modules/grading/frontend
npm ci --ignore-scripts      # from the lock file
npm run dev                  # http://localhost:5173, against a fake service with made-up data (dev/fakeApi.ts)
GRADING_FAKE_ROLE=learner npm run dev   # the refusal a learner sees
npm test; npm run lint; npm run typecheck; npm run build   # what CI runs (with format:check and audit)
```

The build goes to `frontend/dist/`, relative links throughout, meant to be served at `<prefix>/app/` with the service's
routes at `<prefix>/api/`. The routes it calls are in the service on `main` (read, preview, bulk approve, decisions,
`csrf_token`, job list). **Not yet:** serving the build from `grading.web` (after `libs/page_server`). Undo: the pages change nothing; delete `frontend/`.

## Sandbox clone helper (FR-G-02 in part; design 9.2.2 step 3)

`grading/sandbox/clone_helper.py` is the only program meant to run in the sandbox's preparation
container. It clones one `https` repository from a listed host with Dulwich (latest commit only, no
submodules, no user Git settings, no redirects), stops it on time or size, and prints one JSON result:
`ok`, `reason` (`url_not_allowed`, `host_not_allowed`, `clone_failed`, `clone_timeout`,
`repo_too_large`) and `commit`. It runs nothing from the repository.

```
python -m grading.sandbox.clone_helper <url> <new folder> --allow-host <host> [--ca-file <pem>] [--timeout-s 120] [--max-mb 200] [--dry-run | --check] [--config <file>]
```

The config file is YAML with the option names as keys (`allow-host`, comma-separated; `ca-file`;
`timeout-s` and `max-mb`, in quotes; `dry-run`; `check`). The command line wins (decision 0020):
`--dry-run` or `--check` replaces the file's mode, and `--no-dry-run` or `--no-check` switches one off.

`--dry-run` checks the URL, the host and the new folder without using the network. `--check` also asks
the repository to answer over verified HTTPS. Neither creates or fetches anything.

`<new folder>` must not exist. A failed clone leaves nothing there; to undo a successful one, delete
the folder. There is no image or worker yet, so nothing calls it. The size is polled while the clone
runs and can overshoot briefly; the capped work volume (design 9.2.5) is the backstop.

### Its image

`sandbox-images/clone.Dockerfile` holds the helper, Dulwich and urllib3, and nothing else of Grading: no pip,
no apt or dpkg, no setuid or setgid file, user 10001. The base is pinned by the digest in
`sandbox-images/digests.txt`. Build it from the repository root, **not on the sandbox VM**:

```bash
docker build -f modules/grading/sandbox-images/clone.Dockerfile -t learnops-clone-helper .
docker image rm learnops-clone-helper   # undo
```

It must not be loaded on the sandbox VM until the independent review allows it (design 13, row 18).
Its own digest is added to the list, with the guide's approval, before any container test. `--config`
needs PyYAML, which the image does not hold: pass the options on the command line.

## Sandbox file-check helper (FR-G-02 in part; design 9.2.2 step 5)

`grading/sandbox/file_check_helper.py` reads a cloned repository and runs nothing from it. It does
`repo_file:<path>` and `readme_sections:<a,b,c>` (PRD B1.3), returns the start of `README.md` for the
excerpt (not yet scrubbed; the worker must scrub it before storing), and prints one JSON result.
`word_count` is not here: report text never enters the sandbox.

```
python -m grading.sandbox.file_check_helper <cloned folder> [--repo-file <path>] [--readme-sections <a,b>] [--excerpt-chars 4000] [--dry-run | --check] [--config <file>]
```

The config file is YAML with the option names as keys (`repo-file`, one path; `readme-sections`, one
comma-separated list; `excerpt-chars`, in quotes; `dry-run`; `check`). The command line wins (decision 0020).
`--dry-run` or `--check` replaces the file's mode, and `--no-dry-run` or `--no-check` switches one off.

`--dry-run` lists the checks and reads nothing. `--check` only sees that the folder can be read.

A path that could leave the folder, also through a symlink, gives `error` / `path_not_allowed`. A
`README.md` that is not UTF-8, is over 1 MiB or links outside gives `error` / `readme_unreadable`.
The exit status is 0 when every check passes, 1 when any check fails or errors (the JSON says which),
and 2 for a wrong command or config file.
It changes nothing, so there is nothing to undo. There is no image or worker yet, so nothing calls it.

### The course check image

`sandbox-images/check-python312.Dockerfile` is the image for the execution container: Python's standard
library, the file-check and fingerprint helpers, with no pip, apt, dpkg, setuid or setgid file, user 10001. A `command:` check
that needs another package does not work in it; add the package, pinned, in a new image (design 9.2.12).
The helpers are installed as a library, so they are run with `python -I -m grading.sandbox.<helper>`
and a folder named `grading` in a learner's repository cannot replace them. Build it from the repository
root, **not on the sandbox VM**:

```bash
docker build -f modules/grading/sandbox-images/check-python312.Dockerfile -t learnops-check-python312 .
docker image rm learnops-check-python312   # undo
```

It must not be loaded on the sandbox VM until the independent review allows it. Its own digest is added
to `sandbox-images/digests.txt`, with the guide's approval, before any container test.

## Sandbox code fingerprint helper (FR-G-04 in part; design 3.1, 9.2.2)

`grading/sandbox/fingerprint_helper.py` reads a cloned repository and runs nothing from it. It
fingerprints the source and text files (comments dropped; identifiers, strings and numbers
replaced by placeholders; keywords and operators kept) and prints one JSON document whose
`fingerprint` object is what the sandbox submit function takes (`method_version`, `status`
`ok` or `not_checked`, `value`). Only hashes, relative paths and line numbers are printed, never text.

```
python -m grading.sandbox.fingerprint_helper <cloned folder> [--k 7] [--window 4] [--starter-hash <sha256>]... [--dry-run | --check] [--config <file>]
```

The defaults are the similarity settings (7 and 4); the worker passes its own values, because the
helper reads no environment variable. `--starter-hash` is the SHA-256 (64 lower-case hex digits) of
the raw bytes of a starter file, and a file with that hash is left out. The config file is YAML with
the option names as keys (`k` and `window`, in quotes; `starter-hash`, one comma-separated list;
`dry-run`; `check`). The command line wins (decision 0020).

`--dry-run` says what would run and reads no file. `--check` only sees that the folder can be read.

A repository that cannot be fingerprinted is `not_checked` with a `reason`, never an empty
fingerprint: `no_files`, `too_many_files`, `repository_too_large`, or `fingerprint_too_large`
(the value would be over 262,144 bytes of jsonb text, which the submit function refuses; the helper
does not cut it, because that would change its matches). The exit status is 0 when fingerprinted, 1
when not (the JSON says why), and 2 for a wrong command or config file. It writes nothing, so there
is nothing to undo. There is no image or worker yet, so nothing calls it, and it has not been run on
a real repository.

## Sandbox test repositories (SEC-04; design 9.2, T43 to T55)

`tests/sandbox_repos.py` writes fictional malicious repositories, to be pushed to the lab Git server for the
sandbox security tests. It runs nothing from them, and each payload refuses to run outside `/work`.

```bash
python modules/grading/tests/sandbox_repos.py <folder> --dry-run   # list them
python modules/grading/tests/sandbox_repos.py <folder>             # write them
python modules/grading/tests/sandbox_repos.py <folder> --check     # compare with what is expected
rm -rf <folder>                                                    # undo
```

**Do not clone and run them on a laptop or a shared machine.** Not covered by a repository: non-HTTPS URLs
and redirects (URL and server cases), `ptrace` of another user's process (T46), T52, T54 and T57.
## Check job payload and the fixed-helpers step (FR-G-02, FR-G-04 in part; design 5.3, 9.2.2)

Two pieces of the sandbox check job that need no Docker. With check jobs on (below), `fetch_job` plans
the job with the first; the sandbox worker runs the second.

- `grading/jobs/check_job.py` plans the job. `sandbox_checks(table)` lists the checks the sandbox answers
  (`repo_file`, `readme_sections`, `word_count`, `command`, keyed `<criterion>.<check>` like `http_ok`).
  `plan_checks(...)` takes them, the parsed check config, the repository link and the report's word count,
  and returns the payload (`check_run`, `repo_url`, `image`, `checks` with resolved `argv`, `timeout_s` and
  `requires` for each `command`, `limits`, `starter_hashes`, `word_count`) and the checks that cannot run.
  Those are stored at once by `store_not_run` as `fail` (no link, or two) or `error` (an unreadable link,
  a link that is not plain `https`), never as a pass. A `command` is also `error` when the course has no
  usable check config or the config does not name it; the other checks still run. `check_request` makes the queue request with the key `check:<version>:<check_run>`.
- `grading/sandbox/fixed_helpers.py` runs on the sandbox worker. `run_fixed_helpers(run, ...)` asks the
  file-check helper and the fingerprint helper (through the worker's `docker exec`, passed in as `run`) and
  returns what `grading.sandbox_submit` takes: the result of each fixed check, the README excerpt (scrubbed
  and cut again) and the fingerprint. An answer that is not exactly the expected shape is never repaired:
  the fixed checks become `error` / `helper_failed` and the fingerprint `not_checked`. The evidence is fixed
  wording with the check's own argument, never text from a helper. `command` keys come back as `pending`:
  the submit function needs a result for every listed key in one call, so the worker adds them.

The worker must send an absent README as SQL `NULL`; a JSON `null` is refused (`bad_readme`).

## Sandbox worker core (FR-G-02 in part; design 9.2.2)

`grading/sandbox/runner.py` takes one `check` job from claim to submit: clone, removal of the preparation
container, execution container, isolation check, the fixed helpers (`fixed_helpers.py`), then command
checks, and cleanup on every path. It reaches containers only through `sandbox/backend.py` and the database only through the three
functions. **It cannot run yet:** there is no `grading sandbox` command.

If removal of the containers and volume is not confirmed, nothing is submitted and the job is tried
again when its lease runs out.

Not built here: the setup and cleanup time budgets (the runner applies them), a course's CPU and memory
limits, `dependency_missing` and the heartbeat. The course check image must hold `grading.sandbox.file_check_helper`.

### The Docker runner

`grading/sandbox/docker_backend.py` runs the two containers of design 9.2.2 with the settings of 9.2.3.
Nothing starts it yet (there is no `grading sandbox` command), and it must not run learner code before
the independent review allows it.

- Stopping processes kills the execution container and starts it again, then repeats the isolation and
  settings inspection (design 9.2.2 step 6, agreed by the guide on 29 December 2026).
- **It must not be enabled without the size-capped work volume** (Q59). `sandbox/volumes.py` supplies it
  (see "The work volume helper" below); `--run` refuses to start without it.
- The process and memory limits are read from the host's cgroup counters, before any restart. Where they
  cannot be read, a command ends `error` / `limits_unknown` and never passes (`require_counters=False`
  is for a development machine without them). A program that ignores the file-size signal (Python does)
  ends with a normal failure, not `disk_limit`.
- A fixed helper whose run reached a limit is not believed: its checks are errors, and its README excerpt
  or fingerprint is dropped.

### Running jobs

```bash
python -m grading.sandbox --run --dry-run   # the settings only; claims nothing
python -m grading.sandbox --run --check     # the database, the images and the network probes
python -m grading.sandbox --run --once      # at most one job
python -m grading.sandbox --run             # until SIGTERM or Ctrl+C; the current job finishes
```

`--dry-run` and `--check` work with jobs off. It claims nothing unless `GRADING_SANDBOX_ENABLED=true`, **which must stay off until the independent
review and the guide's gate**. It also refuses to start without the volume helper, a listed clone and
check image, fixed git host addresses and a database address with `sslmode=verify-full`. A git server
cloned by its address is listed as the address alone, and then no `--add-host` is used. One process runs
one job at a time. A job that is interrupted runs again when its lease ends; there is no other undo.

For a git server with its own certificate authority, set `GRADING_SANDBOX_CLONE_CA_FILE` to its
certificate (file mode 644): only the preparation container gets it, read-only.

On the sandbox host, `sandbox-host/learnops-sandbox-worker.service` (systemd) runs it; the file's comments give
install and undo. It is not installed until both review sign-offs and the guide's gate.

Not built: the worker heartbeat.

### The work volume helper

`sandbox-host/workvolume.py` is the one part of the sandbox that runs as root. It makes one ext4 image
per job (fixed size, capped file count, `nosuid,nodev`, owner-only) and takes nothing but a job id and a
size. `sandbox/volumes.py` gives that folder to Docker as a volume. `delete` and `prune` keep a volume that
is still mounted anywhere else, as it is while a container uses it.

**Not installed on any host.** Installing it needs the lab administrator, after the independent review:
copy it to `/usr/local/sbin/learnops-workvolume` (root-owned, mode 755), let the worker's account run
exactly that file with `sudo -n`, and with user-namespace remapping write `owner=<host uid of 10001>` to
`/etc/learnops-sandbox/workvolume.conf`. To undo, delete those three.

```bash
sudo learnops-workvolume --check
sudo learnops-workvolume --dry-run prune --older-than 720   # folders no job can still be using
sudo learnops-workvolume delete <job-id>                    # undo of create
```

### The reaper and `--check`

Run on the sandbox host, with the settings in `.env.example`:

```bash
python -m grading.sandbox --dry-run   # list what would be removed
python -m grading.sandbox             # remove expired sandbox containers and volumes, once
python -m grading.sandbox --check     # image digests and network probes; runs no learner code
```

With `GRADING_SANDBOX_VOLUME_HELPER` set, a job volume is deleted through the helper, so its capped
folder goes too, and the helper's `prune` then removes old folders Docker no longer knows (a failed
delete, or a crash). Without the helper setting the reaper still removes containers and volumes, then
says the work folders were not checked and exits 1. There is nothing to undo: only expired sandbox containers and volumes are removed, and an interrupted
check job runs again when its lease ends. Nothing runs the reaper periodically yet.

When `--run` starts, it first removes **every** labelled container and volume, whatever its age (design
9.2.7), and takes no job if one cannot be removed. So that this never hits a live job, only one worker
may run on a host: it holds a lock on `GRADING_SANDBOX_LOCK_FILE` (default
`/run/lock/learnops-sandbox-worker.lock`). A folder younger than 10 minutes that Docker no longer knows
is left for the reaper.

`--check` cannot read the firewall itself. To compare it with the configured git host addresses and to
look for an outbound DNS rule, pass the rules in:

```bash
sudo iptables -S | python -m grading.sandbox --check --firewall-rules -
```

It still cannot see that DNS queries are dropped: check that on the host.

### Check jobs (tools host)

With `GRADING_SANDBOX_CHECKS_ENABLED=true` a fetch gives each new version's check run a `check` job for
`repo_clone`, `repo_file`, `readme_sections`, `command:` and `word_count`, with the commands read from
`GRADING_CHECKS_DIR/<site>/<shortname>.yaml`. The draft worker queues the draft once that job and the
run's `http_check` job have ended. Without a repository link nothing is cloned: the results are stored
at once, and only `word_count` can pass. To undo, set it back to `false`.

The file is read as a plain file only: a link or a folder in its place is refused, a file over 64 KiB is refused
without being opened, and text that is not UTF-8 is refused. No file is normal (a course need not have one); any other
refusal, and a file the parser rejects, is logged as `check_config_unusable` with what to fix (the field and what is
allowed, never a value from the file). In every case the course's `command:` checks are stored as not run, and the
mentor is told the course has no *usable* check configuration and to ask the operator to add or fix the file.

The flag is off by default: no `check` job is queued, as before. **Turn it on only after both independent
review sign-offs and the guide's final gate decision** (design 5.3).

An unavailable sandbox never blocks a draft. A check job that has waited `GRADING_SANDBOX_WAIT_S`
(default one hour) while no sandbox worker held or ended any check job is ended with
`sandbox_unavailable`: its checks are stored as `error`, never a pass, and the draft is queued. A busy
sandbox working through a backlog is not affected. This needs a draft worker to be running. Fetching
again does not rerun the checks of a version already stored.

A command whose `requires` names a package the check image lacks is `error` / `dependency_missing` and
is not run. A course's `limits` can only lower memory, CPUs and the total time. With Compose, set the flag and
`GRADING_SANDBOX_WAIT_S` in `.env`; for `command:` checks also set `GRADING_CHECKS_HOST_DIR` and add
`-f modules/grading/compose.checks.yaml`.

## Sandbox database functions (FR-G-02 in part; design 9.2.6)

The sandbox host's database login has no table access. It may run `grading.sandbox_claim()` (one due
`check` job with a random lease token, or nothing once the cap is reached) and
`grading.sandbox_extend(job, token)`, and `grading.sandbox_submit(job, token, results, clone_outcome,
readme, fingerprint)`, which returns `ok` or why it stored nothing. There is no sandbox worker yet, so
nothing calls them.

The README excerpt limit (4000) and retention (30 days) used by submit are also in
`grading.sandbox_limit`: keep them equal to `GRADING_EXCERPT_MAX_CHARS_README` and
`GRADING_RETENTION_DAYS`. Submit does not scrub text (the worker must) and does not queue a draft.

Set up, as a database superuser after the migrations, then set the password at the prompt:

```
psql "<owner connection>" -v ON_ERROR_STOP=1 -f modules/grading/db/grading_sandbox_role.sql
```

The role file also revokes `TEMPORARY` on the database from `PUBLIC`. The undo file grants it back only if the role
file took it away; a revoke made by hand before the first run stays. A module that later needs temporary tables asks
the guide first: every role that had the right only through `PUBLIC` has lost it (the owner, superusers and roles
granted it directly keep it).

The cap (`GRADING_SANDBOX_MAX_CONCURRENT` in the design, default 2) and the lease length (120 s) are
kept in the database, not in the environment. The owner changes them with
`UPDATE grading.sandbox_limit SET max_concurrent = 2, lease_s = 120;`. A cap of 0 stops all claims.
Undo: `db/grading_sandbox_role_undo.sql`, then `python -m db_migrate down grading`.

## Tests

```text
pytest -q modules/grading/tests
```

## Configuration and undo

The reader has no settings. The fetch path stores submission versions and related check data;
the draft worker stores draft results; the web service stores review decisions; and the write worker can
send an approved grade to Moodle after rechecking its preconditions. The Docker setup in this PR packages
and starts these services, but deployment behind the gateway and fetch/write operation against Moodle
remain unverified. The migrations take `DATABASE_URL` through `libs/db_migrate`; their undo is
`python -m db_migrate down grading` (it deletes the jobs; take a backup first). The application role's
undo is `db/grading_app_role_undo.sql` (see **Application role** above); run it before `down grading`,
or the role keeps grants on nothing.
