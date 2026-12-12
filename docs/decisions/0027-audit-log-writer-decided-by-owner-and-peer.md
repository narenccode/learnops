# 0027. The audit-log writer (OPS-06): who builds it and how

**Status:** decided by owner and peer, as the guide asked on 8 December 2026. Not a guide decision.
**Number:** 0027 (`main` has up to 0026; 0025 is in pull request #308).

## Context

Decision 0024 item 6 created `shared.audit_log` (pull request #303, "audit table only"). No function wrote to it. PRD OPS-06 needs every
state-changing operation to record who, what, when and which course. The shared schema belongs to Module 2 (decision 0024
item 1), so its owner decides who builds the writer.

## Decision

1. Shraddha, as owner of the shared schema, let the Video owner (Nagashree) build the writer
   ([issue #112, comment 7540364436](https://github.com/narenccode/learnops/issues/112#issuecomment-7540364436)).
   Akshita confirmed as peer
   ([comment 7549934206](https://github.com/narenccode/learnops/issues/112#issuecomment-7549934206)).
   The guide's answer of 8 December
   ([comment 7520074149](https://github.com/narenccode/learnops/issues/112#issuecomment-7520074149)) says this is
   decided by owner and peer, and names the conditions below.
2. The writer is a small function in a new shared library, `libs/audit_log`. It only inserts rows, with the columns of decision 0024
   item 6. It is additive and changes no contract (no `/contract-change`).
3. `libs/audit_log` has no `CODEOWNERS` line, so the default owners (Shraddha and Akshita) own it. The folder name follows the table.
   Writing a `CODEOWNERS` line is the guide's (the file is guide-only).
4. Tests that need PostgreSQL use the CI service approved on 5 December (item 5). The `.github/` change is a separate pull request for the guide.
5. This record does **not** decide retention for other modules' entries (only Video's 90 days is set) or the database roles and grants.
   Those stay open in decision 0024; Shraddha puts the roles in the weekly check-in for the guide.
6. Until a command calls the writer, that command keeps the audit step **NOT VERIFIED** and is listed for the Release 3 waiver. The summary
   command keeps its output in its preview only.

## How the writer behaves (proposed; the reviewers may relax any limit)

- `record(connection, entry)` inserts on the caller's connection, so the entry joins the caller's transaction. It commits nothing.
- It reads no environment and opens no connection; each module uses its own restricted `*_DATABASE_URL` (decision 0024 item 4).
- A person's entry needs the issuer of their `sub`; a course needs its issuer; only `system:<worker>` may omit it.
- `object_ids` hold at most 20 identifiers: integers, or short strings of letters, digits and `. _ : / -`. Names, titles and text are refused, so
  the metadata-only rule of `docs/data-map.md` is enforced by the code and not by habit.
- A failure raises `AuditError` with only the error type. For a command that changes files, the order in a later pull request is: record the
  entry, make the change, commit; roll back if anything fails.

## Not verified

- No command calls the writer yet.
- The PostgreSQL tests ran on PostgreSQL 16.16 on the author's machine and skip in CI until the CI service is added.
- The `tools` host's roles and grants: the account that writes needs `INSERT` on `shared.audit_log` and nothing else on it.
