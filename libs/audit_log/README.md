# Audit-log writer (`libs/audit_log`), OPS-06

One function that writes one row into `shared.audit_log` (PRD OPS-06: who, what, when, course). The table comes from
`libs/db_migrate` (migration `shared/0002`). Who may build the writer, and the rules it follows, are in
[decision 0027](../../docs/decisions/0027-audit-log-writer-decided-by-owner-and-peer.md).

Each command that changes something calls it in its own pull request. Until then that command's audit step is
NOT VERIFIED.

## Install

Python 3.12 and PostgreSQL 16. `pip install -r requirements.txt` (the writer itself needs no package; a real connection
needs `psycopg`, which is already pinned). `libs` must be on the path, as in the tests.

## Configure

Nothing. The writer reads no environment variable and opens no connection. The caller passes its own connection, made
with its own restricted account (for example `VIDEO_DATABASE_URL`). That account needs `INSERT` on `shared.audit_log`.

## Use

```python
from audit_log import AuditEntry, AuditError, record

with connection.transaction():          # the entry joins this transaction
    record(connection, AuditEntry(
        module="video",
        actor=session.sub,                 # a person's LTI sub, or "system:<worker>"
        action="lesson.approve",
        iss=session.iss,                   # needed for a person and for a course
        lti_context_id=session.context_id,
        object_ids={"lesson_id": 7},       # identifiers only
    ))
    approve_the_lesson()                   # roll back and show an error if this fails
```

Rules, checked before the database is used: module and action are lower-case names; a person needs the issuer; a course needs
the issuer; only `system:<worker>` may omit it; `object_ids` hold at most 20 identifiers (an integer, or a short string of letters,
digits and `. _ : / -`). The actor, issuer and course may not hold control, format,
unassigned, private-use or surrogate characters, or line and paragraph separators. Spaces and some
blank-looking letters are accepted.

**The check cannot tell an identifier from a name or a secret.** It refuses spaces and most punctuation, so titles and
sentences do not get in, but one word, a token or a path does. Pass only identifiers your code made or checked, never a
value a person typed. Errors never repeat a value.

`record` commits nothing. With an autocommit connection the row is saved at once; inside a transaction it is saved or discarded
with the caller's change. If it raises `AuditError`, treat the action as not audited.

## Check

```powershell
python -m pytest libs/audit_log
mypy --strict libs/audit_log
```

The PostgreSQL tests run only when `TEST_DATABASE_URL` names an **empty** throwaway PostgreSQL 16 database (they create and drop the
shared tables and refuse any other). Without it they are skipped, and a skipped test shows nothing about the SQL.

## Undo

The writer keeps no state. To stop using it, stop calling it. Entries it wrote stay in the table; removing old ones is retention's job
(not decided for modules other than Video). Entries cannot be updated; the table refuses it.
