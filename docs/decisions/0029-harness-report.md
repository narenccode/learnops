# The harness writes one report with a status for every stage

**Date:** 2026-12-14
**Status:** decided by owner and peer (agreed in review on https://github.com/narenccode/learnops/pull/424); checker design section 7 asks for this record.
**Requirement:** PRD FR-C-08, C2.7
**Numbering:** 0029; taken again at merge if another record has merged first.

## Decision

- `checker integration` writes one report per run, `report.json` and `report.txt`, in
  `CHECKER_ARTEFACT_DIR/integration/<run-id>/`. The check stage also saves `check.json` beside them.
- Every stage of the release plan is listed, with `pass`, `fail` or `not run` and a sentence saying why.
  A stage is never left out.
- The run is `fail`, exit code 1, when any stage failed. A setting that stops the run before it starts
  is exit code 2.
- `not run` does not fail a run only where the PRD gives the stage to a later release (Studio build,
  Release 2; video, Release 3; grading, Release 4) or an earlier failure stopped it (and that failure
  fails the run).

## Alternatives considered

- A separate report for each stage: the acceptance check (C2.7) asks for a single report.
- Leaving out stages that cannot run: a reader could take the report for a complete run.
