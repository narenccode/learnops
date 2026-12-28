# `libs/moodle_ws`: shared Moodle web-services client (B4)

Every Moodle web-services call in LearnOps goes through this library (PRD B4, C-02). No module calls
Moodle directly.

**Status: guards plus a real transport.** It enforces the allow-list and the draft rule, keeps tokens
out of logs and errors, and can send calls with `HttpTransport`. **Reading was tried once on the
Moodle 5.3 lab** (see [Checked on the lab](#checked-on-the-lab)). Grade writes enforce B4 R1 to R18,
and **one draft grade write was run on the 5.3 lab on 8 Dec 2026** (below). See
[Not implemented](#not-implemented).

Contract: `contracts/moodle-ws.v1.md`, with the allow-list in `contracts/moodle-ws.v1.schema.json` and
`contracts/examples/moodle-ws.v1.functions.json`. The contract's lab checks ran on Moodle 5.3
(decision 0019); this library's own transport was not part of that run.

## Checked on the lab

7 December 2026, Moodle 5.3 lab, fictional data, temporary token, over the lab-only plain-http
setting, run by hand:

- the seven read functions of the allow-list answered through `HttpTransport`;
- `find_course()` found a course by id and by shortname, and gave `None` for a missing id;
- a wrong token raised `TokenInvalid`;
- `mod_assign_get_grades` returned a warning (code 3) for each assignment with no grades.

**NOT VERIFIED:** every other error code, and a shortname containing `<` or `>` (handled the same
way as `&`, not tried on the lab). HTTPS with the lab CA and a shortname with `&` were checked on 17 Dec
2026 (below); the grade write on 8 Dec (L4).

## Calling it

```python
from moodle_ws import HttpTransport, create_client

client = create_client("moodle53", HttpTransport())
answer = client.call("mod_assign_get_assignments", params)
```

`create_client()` raises `NotSupported` without a transport, so nothing opens a connection by
accident. Tests pass their own. `call()` returns the transport's answer unchanged.

## The HTTP transport

`HttpTransport` sends one `POST` per call to `<site>/webservice/rest/server.php`, with the token in the
request body, never in the address. It uses only the standard library.

- No redirect is followed: a 3xx answer is `UnexpectedResponse`.
- No proxy is used, whatever the `*_proxy` environment variables say.
- Certificates are always checked; there is no option to turn that off.
- It never retries.
- Each socket operation has a timeout, and the reading of the answer has an overall deadline.
  **Limitation:** the deadline cannot interrupt connecting or reading the response headers; only the
  per-operation timeout bounds those.
- An answer larger than the size limit is `UnexpectedResponse`.
- A network failure, timeout or other HTTP error status becomes `MoodleUnreachable`.
- Moodle's `errorcode` values are mapped to the classes below. They are read from Moodle's source;
  only `invalidtoken` was observed on a site. An unknown code is `UnexpectedResponse`.

**Undo:** the transport stores nothing and writes no grade, so there is nothing to undo.

## Looking up a course

```python
from moodle_ws import find_course

course = find_course(client, course_id=12)           # or shortname="DEMO-AI-101"
```

Pass exactly one of `course_id` or `shortname`. The result is `Course(id, shortname, fullname)`
(the grading design calls this model `CourseV1`), or `None`: **not found or not visible to the
service account**. A warning, more than one course, a missing or wrongly typed field, or another id
or shortname than asked for raises `UnexpectedResponse`. Nothing is written to `shared.course_link`.

The answer's shape comes from the Moodle 5.3 source and was accepted on the lab site. That
source formats the returned names for display, so treat them as untrusted text. On the lab (17 Dec
2026) the shortname `T&1` came back as `T&amp;1`: the lookup compares the shortname after undoing that
HTML escaping, so such a course is found; `Course.shortname` keeps Moodle's display text.

## Reading assignments and submissions

```python
from moodle_ws import get_assignments, get_submissions

assignments = get_assignments(client, course_id)        # list of Assignment
rows = get_submissions(client, [a.id for a in assignments])  # {assignment id: [Submission]}
```

Typed models (design §4.1; library documentation, not contract text, Q37). `Assignment` has `cmid`,
the description (which holds the marking table), `max_grade`, `grading_type` (points, scale or none,
from the sign of `grade`, decision 0019 check 2), `marking_workflow`, `team_submission`, the
enabled `submission_types` and `marking_allocation` (`markingallocation` as a whole number, or None when
Moodle leaves it out or sends anything else; grading writes only when it is 0). `Submission` has the learner's user id (0 on a group row), attempt,
status, group, last change, grading status, the online text with its format (1 is HTML) and the
submitted files.

- A file keeps only its **path relative to the site address**, never a full URL (PRD C-08). A file
  address on another host, scheme or port, a malformed one, or one with a query, a fragment, or an
  empty, `.` or `..` part, also percent-encoded (`%2e%2e`, `%2f`, `%5c`), is refused, because a later
  download would send the token there. An external file has no path.
- **Warnings.** An assignment with no submission records comes with Moodle's warning code 3 ("No
  submissions found") and an empty list: that is an empty list here. Any other warning refuses the
  whole read, including code 1 for an assignment the service account may not view (fail closed;
  both read from Moodle's 5.3 source, not seen on the lab).
- **A description not shown yet.** Moodle leaves `intro` and `introformat` out while "Always show
  description" is off and submissions have not opened; `description` and `description_format` are then
  `None`, and the fetch command skips that assignment. Only one of the two missing is refused.
- A missing or wrongly typed field, or a course or assignment that was not asked for, or an assignment
  asked for that is missing, raises `UnexpectedResponse`. Unknown extra fields are ignored.
- Grading's own rules (team assignments, points only, graded only when submitted) are not applied
  here; the fetch command applies them.

The field names come from the answers on the Moodle 5.3 lab of 7 December 2026; the tests use
fictional answers in that shape. **Not seen on the lab:** a course with no assignments, a submission
with an external file, and an assignment the account cannot see.

## Downloading a submitted file

```python
data = client.download(file.path, max_bytes=1_000_000, expected_size=file.size)
```

**The external service needs "Can download files"** (Site administration → Server → Web services →
External services → the service → Show more). Without it Moodle answers with an access exception and
nothing is downloaded (seen on the 5.3 lab, 8 Dec 2026).

B4 as written (§2 "Submission files", lab check 10): one GET to `<site>/<path>?token=…`, the token in
the site's own file address. The same protections as calls: no redirect, no proxy, certificates
checked, per-operation timeout, overall deadline, no retry.

- The path must start `webservice/pluginfile.php/` and pass the library's one path rule,
  `is_site_relative_path()`, which the submission read uses too: printable ASCII, no query, fragment,
  backslash or scheme, no empty, `.` or `..` part, also percent-encoded, and no `%2f` or `%5c`. It is
  joined to the site address, so it cannot name another host (PRD C-08). Anything else is
  `InvalidParameters`, before anything is sent.
- **An answer cut off before its `Content-Length`** is a network failure (`MoodleUnreachable`, so it
  can be fetched again), for calls and files alike: a shortened report is never returned as the whole
  one. A cut-off or garbled HTTP answer never leaves the transport as `http.client`'s own error.
- A file larger than `max_bytes` is `UnexpectedResponse`; the call size limit does not apply.
- `expected_size`, the size Moodle listed for the file, is optional; if given, any other length is
  `UnexpectedResponse`.
- **The address is never raised or logged**, because it holds the token. An HTTP status becomes its own
  error: 404 is `FileNotFound` (not retried; fetch the submission again), 401 and 403 `PermissionDenied`,
  another 4xx `UnexpectedResponse`; a server error or network failure is `MoodleUnreachable`. Each has a
  fixed message and no original error attached.
- A JSON answer holding `exception` or `errorcode` is Moodle's error and becomes the typed error, never
  the file. A download Moodle refuses comes back as HTTP 200 with
  `{"error": …, "errorcode": "accessexception", …}` (5.3 lab, 8 Dec 2026). Any other content is the
  file. **With `expected_size`, an answer of exactly that length is the file**, even JSON holding
  `errorcode`: a learner's own file may hold such text, and refusing it stopped a whole course's fetch
  (review on #403). Moodle's error has its own length (125 bytes for a 66-byte file on the lab), so it
  is still caught; only an error answer of exactly the listed size would be taken as the file.
  Without `expected_size`, such JSON is refused (fail closed).

**Checked on the 5.3 lab, 8 Dec 2026** (by hand, fictional data): with "Can download files" on, a
66-byte file came back whole and its size matched. **Not verified:** which HTTP status Moodle gives for
a missing file (a bad path gave a failure the code reported as unreachable, probably 404), and whether
Moodle also takes the token outside the address.

**Checked on the 5.3 lab, 17 Dec 2026** (lab run L5, by hand, test data only): every call went over HTTPS,
with the lab's certificate authority given by `SSL_CERT_FILE`. A submitted `report.md` was downloaded and
read. The course lookup by the shortname `T&1` was refused with "could not be understood, or was not the
course asked for", because Moodle returned `T&amp;1`; the lookup now compares the shortname after undoing
that HTML escaping (tests in `tests/test_courses.py`).

## What it refuses, before anything is sent

- **Any function outside the allow-list.** The list is read from the contract, and matching is exact.
- **A grade write that breaks the draft rule** (B4 §3). `mod_assign_save_grade` must send
  `workflowstate` as `readyforrelease`. Any other value, or none, is refused. On that function, a key
  or value that is exactly `released`, at any depth, is also refused. `mod_assign_set_user_flags` is
  no longer in the B4 allow-list (guide's findings, PR #64), so it is refused as any other unlisted
  function, even if an allow-list file still lists it. A sentence containing the word, such as
  feedback text, is allowed.
- **A grade write without an explicit attempt or a plain grade** (B4 R2, R9). `attemptnumber` must be
  a whole number from 0, never `-1`; `grade` must be a plain non-negative number (`84.5` or
  `"84.5"`; not `True`, `"1e2"` or `"NaN"`). Otherwise `GradeWriteNotAllowed`.
- **A grade write with `applytoall` or `addattempt` other than `0`** (B4 R15, guide on PR #64,
  2026-11-16). Both are always sent as the whole number `0`; any other value, `True`/`False`, text or
  a missing value raises `GradeWriteNotAllowed`.
- **Parameters that are not plain data**, on every function. `params` must be a mapping of text,
  numbers, booleans, `None`, lists, tuples and dicts, with text or integer keys, at most 32 levels
  deep. Sets, frozensets, NaN and infinity are refused too, because they are not valid JSON and a transport could not send them. `bytes`, `bytearray`, generators, subclasses and other objects raise `InvalidParameters`. The
  transport receives a private copy, so it cannot change the caller's data.
- **Every direct grade write.** `call("mod_assign_save_grade", ...)` runs the guards above and then
  raises `GradeWriteNotAllowed`. The client's internal send refuses it too. The only way a grade
  write reaches Moodle is `write_draft_grade()` (below): it runs the checks `call()` cannot run alone
  (maximum grade, locked state, marking workflow), sends once and reads the result back, and the
  sender it uses is created inside that call, so there is nothing to import that skips the checks.
  That sender works once, on its own copy of the checked parameters, and runs the guards above again
  before it sends.
  (The earlier `WriteReceipt` path is removed: the guide on PR #76, 15 Nov, asked for the bypass to
  be closed in code.) A test fails if the transport is called anywhere else in the library, or if a
  module outside it uses the client's internals. Code that calls a transport directly is outside
  what a library can stop; the restricted Moodle service account is the boundary for that (B4 §4).

Apart from `workflowstate`, `attemptnumber` and `grade` on `mod_assign_save_grade`, parameter names are
not checked. An empty `parameters` list in the contract means "not yet determined"
(B4 §2a), not "no parameters".

## Outcomes of a draft-grade write (B4 §3a, §3b)

`moodle_ws.grade_write` holds the outcome values and the pure checks the guarded write helper uses.
Only `VERIFIED` is success (R10). `write_draft_grade()` is the one function in it that contacts
Moodle ([Writing one draft grade](#writing-one-draft-grade-b4-3a-r1-to-r11)).

| Outcome | Meaning |
|---|---|
| `VERIFIED` | Written and read back: state `readyforrelease`, and the stored grade equals the grade sent |
| `NOT_VERIFIED` | Written, or maybe written, and not confirmed (R8, R11) |
| `NEEDS_MENTOR_CONFIRMATION` | The write's answer was lost but the read-back matches: not success until the mentor confirms (R14) |
| `REFUSED_OUT_OF_RANGE` | Grade below 0 or above the maximum; nothing sent (R9) |
| `REFUSED_LOCKED` | State already `readyforrelease` or `released`; nothing sent (R3) |
| `REFUSED_WORKFLOW_OFF` | State `graded` or `notgraded`: marking workflow is off; nothing sent (R13) |
| `REFUSED_STATE_UNKNOWN` | State missing, unreadable or not a known value; nothing sent (R12) |
| `REFUSED_ALREADY_GRADED` | The learner already has a grade of 0 or more at the pre-write read; nothing sent (R16) |
| `REFUSED_COMMENTS_OFF` | A feedback comment is sent but the assignment's comments are off; nothing sent (R17) |
| `REFUSED_GROUP_MODE` | The course or the assignment is in separate-groups mode; nothing sent (R18) |
| `ACCESS_DENIED` | The service account may not see or grade this submission (R10) |
| `NO_SUBMISSION`, `NO_GRADE`, `SKIPPED_SUSPENDED` | Decided by the caller with `result_for()` (R5, R10) |

- `stored_grade_matches()` applies B4 §3b to a `mod_assign_get_grades` answer: exactly one entry for
  the assignment, exactly one row for the learner, the same explicit attempt (R2), and a stored grade
  that parses and equals the grade sent as an exact number (R9). Any warning fails it: stricter than
  §3b, because a warning's link to an assignment is not verified.
- `grading_status()` reads `lastattempt.gradingstatus`; it is `None` when Moodle leaves it out (R6).
- A draft is written only over an unlocked marking-workflow state: `notmarked`, `inmarking`,
  `readyforreview` or `inreview`. Matching is exact. These names come from the Moodle source (B4 §7)
  and are not lab-verified (lab check 4).

### Fail-closed rules the guide decided on PR #72 (B4 R12 to R14), and one stricter choice

The first three were proposals in B4 §6; the guide confirmed them on 15 Nov (PR #72), and they are
B4 rules R12 to R14. The last row is this library's own choice, stricter than the contract:

| Case | Behaviour | Why |
|---|---|---|
| Marking workflow off (`graded` / `notgraded`) | `REFUSED_WORKFLOW_OFF`, nothing sent (R13) | The grade could reach the gradebook and the learner at once, against the PRD B4 draft rule. Lab check 4 is open |
| State missing or unknown before the write | `REFUSED_STATE_UNKNOWN`, nothing sent (R12) | LearnOps cannot show the grade is not locked (R3) |
| Answer lost, read-back matches | `NEEDS_MENTOR_CONFIRMATION`, not success (R14) | R11 says the mentor decides |
| Any warning in the `mod_assign_get_grades` answer | `NOT_VERIFIED` | Stricter than §3b |
| `PermissionDenied` / `TokenInvalid` from the write | `ACCESS_DENIED`, no read-back, not resent | Moodle answered and refused |
| R16: the pre-write grades answer cannot be read (a warning other than "no grades", code 3, for this assignment; a field of the wrong type; a grade that is not a number) | `REFUSED_STATE_UNKNOWN`, nothing sent | No new outcome name; a grade that cannot be read cannot be shown to be absent |
| R18: the course **or** the assignment is in separate groups (mode 1), or a group mode cannot be read | `REFUSED_GROUP_MODE` | Stricter than Moodle's effective mode. Separate groups was never run on the lab (course 6 is mode 0) |
| R17: comments count as on only when `configs` has the comments plugin's `enabled` set to `"1"` | Anything else is off | Fail closed |
| R16: the attempt written is not the learner's latest (`lastattempt.submission.attemptnumber`, or `teamsubmission` for a team assignment), or it cannot be read | `REFUSED_STATE_UNKNOWN`, nothing sent | `mod_assign_get_grades` returns only the latest attempt's row (B4 §6a), so a grade on an earlier attempt is invisible to R16 (review on #344) |
| A parameter name with `[` or `]` (a flat `plugindata[...]` name), or a `plugindata` that is not a mapping | `InvalidParameters`, before any call | The transport sends a flat name as it is, which would pass a comment around R17 (review on #344) |

## Writing one draft grade (B4 §3a, R1 to R18)

```python
from moodle_ws import read_write_context, write_draft_grade

context = read_write_context(client, course_id, assignment_id)   # once per assignment
result = write_draft_grade(client, save_grade_params, max_grade, context)
if not result.succeeded:
    show(result.outcome, result.message)  # never counted as written
```

`read_grade_before(client, assignment_id, user_id)` reads, and never writes, the learner's grade and
marking state before a write (`GradeBefore`: the grade text or None, whether the grades could be read,
the state or None), so the caller can keep them for a mentor's undo by hand. A read that fails leaves its
field unknown; the write's own checks still fail closed. The feedback comment is not read: no B4 function
returns it before release (lab check 6).

`write_draft_grade` is the only way a grade write reaches Moodle. It copies the parameters once, uses
that copy for every check and for the write, and sends `mod_assign_save_grade` **at most once**:

0. Needs the `WriteContext` of the same assignment, from `read_write_context()`. It makes three reads:
   the course's group mode (`core_course_get_courses_by_field`), the assignment's own group mode
   (`core_course_get_contents`) and its feedback-comments setting (`mod_assign_get_assignments`). A
   missing context, or one for another assignment, raises `InvalidParameters` before anything is sent.
1. Refuses a grade below 0 or above `max_grade` (`REFUSED_OUT_OF_RANGE`, R9). Moodle would ignore it
   silently. The caller reads `max_grade` from the assignment (lab check 2). Then, from the context
   and with no call: separate groups (`REFUSED_GROUP_MODE`, R18), and a comment in `plugindata`
   (`assignfeedbackcomments_editor`) while comments are off (`REFUSED_COMMENTS_OFF`, R17). Feedback
   goes only in a `plugindata` mapping: a name with `[` or `]` raises `InvalidParameters`.
2. Reads the learner's state and writes only over an unlocked marking-workflow state (see
   [Outcomes](#outcomes-of-a-draft-grade-write-b4-3a-3b)). A permission error is `ACCESS_DENIED` (R10).
   The attempt written must be the learner's latest from that same answer, else
   `REFUSED_STATE_UNKNOWN`: `mod_assign_get_grades` returns only the latest attempt's row.
   Then reads `mod_assign_get_grades` and refuses a learner who already has a grade of 0 or more
   (`REFUSED_ALREADY_GRADED`, R16). No row, a "no grades" warning (code 3, seen on the lab on
   7 Dec), an empty or null value, or a negative value (`-1.00000`) is no grade. A mentor can still release between this read and the write: an accepted
   risk on 5.3 (B4 R16).
3. Writes once, through a sender that exists only inside this call. If the answer is lost or cannot
   be understood, it does **not** write again (R11). A permission or token error from the write is
   `ACCESS_DENIED`, with no read-back and no resend.
4. Reads back with `mod_assign_get_submission_status` and `mod_assign_get_grades`. Only an exact
   numeric match of the grade, for the same learner and attempt, with the state `readyforrelease`, is
   `VERIFIED`. Anything else, including a failed read-back, is `NOT_VERIFIED` (R8, §3b). If the write's
   answer was lost, the result has `uncertain=True`: a matching read-back is then
   `NEEDS_MENTOR_CONFIRMATION`, and a mismatch is `NOT_VERIFIED`.

Results are values, not exceptions, so a caller's loop continues with the next learner. That loop, the
mentor's approval and the follow-up after `NOT_VERIFIED` belong to the grading module (FR-G-01, FR-G-06,
Release 4).

**Moodle 4.5** is not supported (decision 0017). The two paragraphs below were written before that
decision and are kept as they were; the 4.5 parts are not pursued.

**On 4.5 and 5.3:** the tests use `tests/source_fake.py`, which behaves as the Moodle **source**
says: 5.3 keeps a locked grade while the call looks successful, 4.5 overwrites it, and both ignore an
out-of-range grade. None of this is lab-verified (lab checks 4 and 12 to 16).

**R3 on 4.5 (the guide's decision, PR #80, 15 Nov):** only the pre-write check in step 2 protects a
grade that is locked before the write. A state that ends `released` after the write is `NOT_VERIFIED`
on both versions. A normal write stays `VERIFIED` on 4.5. **Known limitation, accepted by the guide:**
if another grader sets `readyforrelease` between the check and the write, 4.5 overwrites their grade
and the read-back cannot tell this from a normal write, so it is reported as `VERIFIED`. No allowed
function makes the check and the write one step, and no second pre-write read is made.

## Configuration

**Sites.** A site is named by its `site_id`, the value from its platform registration (decision 0015,
item 2). The only site used is `moodle53`, the lab site: LearnOps supports Moodle 5.3 only (decision
0017). The `moodle45` site stays because the frozen B4 contract (section 1) names its token variable,
`MOODLE45_WS_TOKEN`; `MOODLE45_URL` stays because `config.py` gives every site an address variable.
Both can be left unset. If `MOODLE45_WS_TOKEN` is set, it is still compared with the 5.3 token and
refused if they are the same. The library does **not** refuse a `moodle45` site that is configured;
nothing in LearnOps chooses it. The list of sites is fixed in `config.py`, so a further site would
need a library change.

| Variable | Meaning |
|---|---|
| `MOODLE53_URL` | Site address. `MOODLE45_URL` exists but is not used |
| `MOODLE53_WS_TOKEN` | Service-account token for the site. Environment only. `MOODLE45_WS_TOKEN` is for the unused 4.5 site; if it is set, it must differ: the same value for both sites is refused |
| `MOODLE_WS_UNSAFE_ALLOW_PLAIN_HTTP_LAB_ONLY` | Normally unset. Set to `true` only for a lab site that has no https. It exists so the token is not sent unencrypted by mistake; never use it for a real site |
| `MOODLE_WS_TIMEOUT_S` | Optional. Seconds allowed for each socket operation (default 30) |
| `MOODLE_WS_DEADLINE_S` | Optional. Overall deadline in seconds, checked while the answer is read (default 120) |
| `MOODLE_WS_MAX_RESPONSE_BYTES` | Optional. Largest answer accepted, a whole number (default 10485760) |

A missing value, or the `CHANGE_ME` placeholder from `.env.example`, raises `MoodleConfigError`. The
error names the variable, never the value.

`SiteSettings` makes the same checks when built by hand. The version must match the site, and the URL
must be `https` with a host and no credentials, query, fragment or whitespace. A plain `http` address is
refused, because the token would travel unencrypted; it is accepted only when the lab-only setting above
is `true` (`allow_plain_http=True` when built by hand). `repr()` never shows the URL.

`load_site()` also refuses a token that is the same as the other site's token, when that one is set. The
error names the two variables, never the value.

## Tokens and logs

- `Token` shows only `***` in `repr()`, `str()` and format strings. Only a transport calls `reveal()`.
- `redact(text, tokens)` removes token values from text, as written and percent-encoded.
- `sanitize(text, tokens)` also cuts every URL to scheme and host.
- `safe_url(url)` keeps only scheme and host. Log this, never a request URL.
- `sanitize_value(value, tokens)` does the same through dicts, lists, tuples, sets and frozensets.
  Numbers, booleans and `None` pass. Other objects, `bytes`, and anything deeper than 32 levels become
  `***`.
- `RedactingFilter(tokens)` sanitizes the formatted message, its arguments, exception text, stack text
  and `extra` fields. If a record cannot be cleaned, its content is dropped and a fixed message is
  logged, so logging never raises. **It is not attached automatically.** Each service must attach it to
  each log handler, because a filter on a logger does not cover its child loggers.
- `call()` keeps the error class from a transport but replaces its text with a fixed message, and
  raises it outside the `except` block, so the original is not kept as `__cause__` or `__context__`.
  `raise ... from None` would only hide it.
- Only the token as written and percent-encoded is matched. `HttpTransport` sends it form-encoded in
  the request body, which for a Moodle token (letters and digits) is the token as written.

## Errors

All derive from `MoodleError`, with a `code` and a `retryable` flag.

| Class | `code` | Retry helps? |
|---|---|---|
| `MoodleUnreachable` | `moodle_unreachable` | yes |
| `TokenInvalid` | `token_invalid` | no |
| `PermissionDenied` | `permission_denied` | no |
| `UnexpectedResponse` | `unexpected_response` | no |
| `NotSupported` | `not_supported` | no |
| `FunctionNotAllowed` | `function_not_allowed` | no |
| `WorkflowStateNotAllowed` | `workflow_state_not_allowed` | no |
| `GradeWriteNotAllowed` | `grade_write_not_allowed` | no |
| `InvalidParameters` | `invalid_parameters` | no |
| `MoodleConfigError` | `moodle_config_error` | no |
| `FileNotFound` | `file_not_found` | no |

The first five are from `docs/design/grading.md` §4.1. All are library documentation, not contract
text (guide on Q37, PR #27). `call()` turns an `OSError` from a transport into `MoodleUnreachable`, and
any other exception into `UnexpectedResponse`.

## Tests

```text
pytest -q libs/moodle_ws
```

They use a scripted fake transport with no Moodle-shaped data, and opening a socket fails the test.
This shows the guards work. It shows nothing about Moodle.

## Not implemented

- Separate-groups mode (R18) has never been seen on a site.
- A check of Moodle's error codes other than `invalidtoken`, and a run over HTTPS.
- Parameter names, apart from `workflowstate`, `attemptnumber` and `grade`. The parameter for feedback
  comments is unknown.
- The other normalized models of `docs/design/grading.md` §4.1 (submission status, grade state, grade
  write request and result). `call()` still returns data as is.
- The HTTP status Moodle gives for a missing file, and the capability list.
- A Fake Moodle built from recordings (design Q53).

**Checked on the 5.3 lab, 8 Dec 2026** (by hand, fictional data): `write_draft_grade` with R16 to R18
wrote grade 8 with a feedback comment for a submitted learner in state `notmarked` with no grade:
outcome `VERIFIED`; Moodle's grading screen showed 8.00/10.00, "Ready for release" and the comment;
the learner saw no grade and no feedback (assignment page, and the Grades report viewed as the user).

## Undo

This library has no CLI and stores nothing. **A written draft grade is undone by hand in Moodle while it
is unreleased** (checked on the 5.3 lab, 8 Dec 2026): the assignment → View all submissions → the
learner's menu → Grade → clear the grade, delete the feedback comment, set Marking workflow state to
"Not marked" → Save changes. Moodle then reads back state `notmarked` and an empty grade, which R16
treats as no grade.
