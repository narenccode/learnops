# Grading assistant (`modules/grading`)

Module 3, PRD C3, Release 4. Design: `docs/design/grading.md` (Approved).

**Status: one piece each of FR-G-01 and FR-G-02.** The submission-content reader and the `http_ok` check exist. There is no command,
web page, worker or database yet, and nothing here contacts Moodle.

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
  also in their IPv4-mapped and NAT64 IPv6 forms and numeric forms such as `0x7f.1`. One non-public
  answer refuses the name. `blocked=` adds the lab's own ranges.
- The connection goes to the checked address, with the real host name for `Host` and the certificate.
- At most 3 redirects, each checked again; one 10 s deadline for the whole check; no proxy; no body read.
- `fail`: a status other than 2xx, a timeout, a refused connection, a name that does not resolve.
  `error`: not http(s), a credential in the address, a non-public address, too many redirects. An
  `error` never counts as a pass.

**Not yet:** the http_check worker and job queue (they need the shared migration tool, #303), and the
settings `GRADING_HTTP_OK_*` (the defaults are in the code until then). **Known limitation:** the
operating system's name lookup has no timeout of its own. Nothing here has been run against a real
demo site.

## Tests

```text
pytest -q modules/grading/tests
```

## Configuration and undo

No settings, and nothing is stored or sent, so there is nothing to undo.
