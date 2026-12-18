# 0024. Shared migrations: layout, driver and `shared.audit_log`

**Status:** proposed by Student 2. The tool is **decided by the guide**: plain SQL `up` and `down` scripts with a
small runner ([issue #186](https://github.com/narenccode/learnops/issues/186#issuecomment-7088877318),
23 November 2026; video design Q7). Everything else here becomes "decided by owner and peer" when Student 1
approves the pull request that adds this record.
**Number:** 0024, the next free number when this was written (`main` has 0001 to 0023).

## Decision

1. The runner is `libs/db_migrate`, owned by Module 2. Shared migrations are in
   `libs/db_migrate/migrations/shared/`, a module's in `modules/<name>/migrations/`. Shared runs first.
2. Applied migrations are recorded in `shared.schema_migration` with a checksum.
3. The driver is **psycopg 3** (LGPL-3.0-only, used unmodified, which PRD C-11 allows). The alternative was
   asyncpg (Apache-2.0).
4. The runner reads `DATABASE_URL`: the account that may change schemas. A module's service uses its own,
   restricted address (for example `STUDIO_DATABASE_URL`, `CHECKER_DATABASE_URL`).
5. `shared.course_link` follows decision 0015, with the two additions Student 2 asked for on #209 (defaults and
   `last_verified_at >= created_at`).
6. `shared.audit_log` (OPS-06): `occurred_at`, `module`, `actor` (LTI `sub`, or `system:<worker>`), `action`,
   the issuer `iss`, the course `lti_context_id` (optional, and never without its issuer), and `object_ids`
(JSON). A person's `sub` is always stored with its issuer; only `system:` actions may omit it (from Student 1's
review of the pull request). Entries cannot be
   updated; deleting is allowed so that retention can remove old rows.

## Open

- Database roles and grants, and who creates them on the tools host.
- Retention of audit entries: the Video design confirms 90 days for its entries (Q15); no value is set for the others.
- A PostgreSQL 16 service for tests in CI (`.github/` is guide-only) and in `compose.yaml`.
