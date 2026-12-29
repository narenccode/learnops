# Module 3 — Grading assistant (owner: Student 3; also owns the model interface)

Adds to the root `CLAUDE.md`; never overrides it. Spec: PRD §C3. Release 0 (model and speech interfaces), Release 4 (grading assistant, comparison report).

## Scope
FR-G-01…08; FR-M-01…03.

## Contracts
- **Owns:** B4 Moodle web-services usage (and `libs/moodle_ws`), B5 model and speech interface (and `libs/model_interface`). Changes only via `/contract-change`.
- **Uses:** B1 marking tables, B3 LTI, B8.4 and B8.6 test sets.

## Module rules
1. **Draft-only.** Write to Moodle only drafts a mentor approved, with marking-workflow state `readyforrelease`. Never `released`. Never write unapproved drafts.
2. **Untrusted code runs only in the sandbox** (PRD §C3.5): one container per submission, no network after clone, non-root, 2 CPU / 2 GB / 10 min, read-only base, destroyed after use, on a host with no other LearnOps service. Never run learner code anywhere else, including your own machine.
3. Only the machine checks listed in PRD §C3.5 exist; unknown check names are errors.
4. Every draft shows its evidence (check results, quoted lines); no score without evidence.
5. Only the web-services functions listed in B4, with the service account's minimum capabilities. The token lives in the environment only.
6. Model interface: validated structured output; one retry on invalid output, then a clear error; log `meta` (tokens, latency, cost, prompt version) but never raw learner content. Prompts are versioned files.
7. The comparison study uses the fixed set B8.6 and the same prompts for every provider.

## Typical commands
`grading fetch --course <id> [--dry-run]` · `grading draft --assignment <id>` · `grading write --approved-only [--dry-run]` · `model-bench run --set b8.6 --provider local|hosted`

## Gotchas found on the lab (21 Dec 2026)
- `GATEWAY_BASE_URL` must start with `https://` (or `http://`). Without the scheme `grading-web` logs a configuration error and restarts in a loop, while the workers stay healthy and look fine.
- `db_migrate up` applies **every** module's pending migrations, not only Grading's. On a shared database run `up --dry-run` first and read the list.
- On the shared tools VM the pages are at `/grading/app/` and the session at `/grading/api/session`. The same address without `/grading` reaches another module's service and answers `{"detail":"Not Found"}`, which looks like a Grading fault and is not one.
- The lab's Grading project is started with **three** Compose files: `compose.yaml`, `modules/grading/compose.lab-ca.yaml` and `compose.tools.yaml`. A plain `docker compose up` recreates the container without the DNS and CA settings, and `/health` then says `database: unreachable` while Docker still shows `healthy`. Pass all three with `-f`, in that order, and add every new setting to the `environment` list of `grading-web` in `compose.yaml`, because Compose passes only the variables listed there.
- The lab's own `compose.tools.yaml` (not in the repository) lists each Grading service that joins the database network. A service started later, such as `grading-worker-draft`, needs its own entry there or it restarts with "the grading database did not answer".
- A hosted model call that fails (for example HTTP 503) leaves an attempt with no cost, and the spending guard then refuses every hosted call until the owner of the shared schema records a reconciliation. `docker logs` of the draft worker does not say why; read `shared.model_calls` (outcome, latency, tokens) first.
