# 0023. Release 0: the contract set B1 to B8 v1 is frozen

**Status:** decided by the guide (chat with his assistant, 1 December 2026, posted on issue #112: [comment 7305527849](https://github.com/narenccode/learnops/issues/112#issuecomment-7305527849)). This is the one
review of the whole contract set that the guide described on issue #112 (29 November 2026, item 3).
**Number:** 0023, the next free number (`main` has 0001 to 0022).

## Decision

Contracts **B1, B2, B3, B5, B6 and B7 v1** and the test data sets **B8.1 to B8.6 v1** are frozen when this record
merges. **B4** has been frozen since #251 merged (decision 0018). From now on PRD B.0 rule 2 applies (additive,
optional fields only, EXT-02), and a change goes through `/contract-change` with the guide's approval (PRD B.0
rule 3). Moodle 5.3 only (decision 0017).

## What was reviewed

The guide's assistant prepared a report of every contract: its files, status line, freeze record, open points and
tests. The contract tests pass in CI on `main` (run 46604785060 at `1c35595`). Three B8.3 fixture-maker tests that need the released B8.1 backup are skipped in CI. Each contract's owner puts its status line in freeze form after
this record merges, as #278 did for B4.

## Open points that stay open (none blocks the freeze)

| Contract | Open point | When it is settled |
|---|---|---|
| B2 | CK-12: URI schemes other than http, https and `data:` | **Closed:** every scheme except `data:` is flagged ([guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092); decision 0003 §3) |
| B2 | `grade_item` is null for an assignment whose grade is None, even when Moodle keeps a text-type grade item | a known clarification, written into the B2 description by `/contract-change` with the guide's approval before the Release 1 model builder is written (guide, #283, 30 November) |
| B3 | adding `learner` to the role enum | when Release 6 is planned |
| B8.3 | built, not asserted: the checker that runs on it is Release 1 | Release 1 (guide, #112, 30 November) |
| B8.2, B8.3 | the v2 `.mbz` baselines are temporary | replaced by Course Studio's own `.mbz` in Release 2 |
| B8.4, B8.6 | marked provisional; the sealed split and the second grader (B8.4), `gd-001` (B8.6) | Release 4 |

## Release 0 limits recorded here (guide, #112, 29 November, items 6 and 8)

- **PRD A15 item 1 does not hold for every lab service.** The Moodle 5.3 site is configured and checked (A11
  record). The `bbb` host is not ready and the speech service is unknown; both belong to Release 3. The local LLM
  endpoint (Release 4) and the `tools` host are unknown. The HTTPS certificate and the LTI registration belong to
  Release 1. This is a known limitation in the Release 0 notes.
- **Waiver of PRD D2 item 3 and E2 for Release 0 only.** Restore, role tests and module smoke tests with a harness
  report are not possible before the harness and role tests exist (FR-C-06 to FR-C-08, Release 1). The evidence that
  stands in: B8.1 built and restored on Moodle 5.3 (decision 0009), the A11 record, and the B4 lab results
  (decision 0019). The waiver ends with the Release 1 harness (FR-C-08). The PRD text does not change. It is recorded as a known limitation
  in `docs/releases/r0.md`.

## Where it was decided

- Guide, chat with his assistant, 1 December 2026; posted on issue #112: https://github.com/narenccode/learnops/issues/112#issuecomment-7305527849
- The plan for this record: issue #112, 29 November 2026 (items 3, 6 and 8), https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296.
- The frozen list and the contents: https://github.com/narenccode/learnops/issues/112#issuecomment-7284447125, https://github.com/narenccode/learnops/issues/112#issuecomment-7284724740 and https://github.com/narenccode/learnops/pull/283#issuecomment-7284723958 (30 November 2026).
