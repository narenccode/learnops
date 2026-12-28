# G-4 timed grading study (pilot): ten submissions, a student acting as mentor, a self-recorded start

**Status:** decided by owner and peer, with the guide's answer of 2026-12-23 on issue #112
([comment](https://github.com/narenccode/learnops/issues/112#issuecomment-7990318362)). The guide decides at the Release 4 gate whether G-4 is met.
**Number:** 0034, the next free number when this was written (2026-12-28: `main` has 0001 to 0033). It is taken again at merge if another record has
merged first.

## Decision

For the pilot of the timed grading study (PRD G-4, acceptance A2; protocol: `docs/grading-timing-protocol.md`):

1. **How many.** Ten B8.4 submissions, spread over the four kinds (strong, partial, weak, incorrect). The PRD gives no number. The report states
   the number and the spread; the gate judges whether the evidence is enough. A larger number is the owner's choice if time allows.
2. **Who times it.** A student may act as the mentor, as for the B8.4 reference grades. Decision 0016 covers the Release 0 grades only, so this is
   a new entry. The label travels with the figure: the report says **"student acting as mentor, not a mentor"**, and that a mentor's time may differ.
3. **Start of the assisted time.** The mentor's own recorded start is accepted for the pilot, checked against the approve and edit times in the audit
   record. There is no "opened" event, no migration and no data-map entry now. The report says the start is self-recorded.

## Scope

- The pilot timing only. Nothing here changes who may approve a draft grade in the product (PRD A7: AI output is a draft; a mentor approves).
- The "opened" event stays a possible later change; it would need the guide's agreement, a migration and a data-map entry.

## Where it was decided and done

- Guide's answer, issue #112, 2026-12-23: [comment](https://github.com/narenccode/learnops/issues/112#issuecomment-7990318362).
- Protocol updated in the same pull request as this record (`docs/grading-timing-protocol.md`, sections 2 to 6 and 8; the rules for invalid attempts, reruns and order in sections 3, 4 and 6 are the owner and peer's, not the guide's).
- Related: [0016](0016-b8-4-reference-grades-student-acting-as-mentor.md) (Release 0 reference grades).
