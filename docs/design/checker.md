# Design document: Course checker, role tests, integration harness


**Module:** checker
**Owner:** @shraddha0103 · **Peer reviewer:** @Harshithamanjunatha (independent review; this version was drafted by @Akshita21-09 for the owner, PR #148)
**Release(s):** Release 1 (core); harness extended each later release
**Status:** Approved (the guide, 1 December 2026, [issue #112, comment 7297301741](https://github.com/narenccode/learnops/issues/112#issuecomment-7297301741)). The approval does not confirm any item of section 12 that is still open: items 28 to 32 (see section 14)
**Contract decisions:** B2 decision record `docs/decisions/0003-b2-course-model.md`, item 21 (CK-07 reference model; see risk 11 in section 12). Moodle 5.3 only: [decision 0017](../decisions/0017-moodle-5-3-only.md). Guide answers: [issue #112, 2026-11-23](https://github.com/narenccode/learnops/issues/112#issuecomment-7095842207) and [issue #232, 2026-11-26](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868); B4 lab results: [decision 0019](../decisions/0019-b4-lab-results-moodle-5-3.md); LTI library: [ADR 0001 §0](../decisions/0001-lti-library.md); schema: [`contracts/course-model.v1.schema.json`](../../contracts/course-model.v1.schema.json).

## 1. Purpose and scope

The Course Checker identifies course-design errors before learners encounter them, verifies what different user roles can and cannot access through a real browser, and runs an integration test of the LearnOps toolkit. It checks course structure, activity availability, completion rules, grading totals, and other defined validation rules, then produces reports describing detected problems and suggested fixes. It also runs browser-based role tests across three screen profiles on Moodle 5.3, the only supported Moodle version ([decision 0017](../decisions/0017-moodle-5-3-only.md); PRD C-03). As integration lead, this module provides a single-command harness that builds a sample course, checks it, restores it on Moodle 5.3, runs role tests, and generates a consolidated report.

**PRD chapter and goals served:** Part C, Section C2 — Course Checker. The module supports Release 1 (core), with the integration harness extended in subsequent releases. Its goals include detecting planted course-design errors without false positives, validating role permissions across screen profiles on Moodle 5.3, and verifying end-to-end integration.

**Out of scope:** Automatically fixing course errors, load testing, and checking quiz or workshop settings. The checker reports problems and suggests fixes; it does not automatically modify courses.

## 2. Requirements covered

| Requirement | Release | Approach in one line | Main components |
|---|---|---|---|
| FR-C-01 | R1 | Convert Moodle `.mbz` backups and Course Studio packages into the normalised B2 course model. | Backup parser, package reader, course-model validator |
| FR-C-02 | R1 | Simulate learner progression through sections and activities using availability and completion rules, identifying unreachable items. | Availability evaluator, completion-rule evaluator, path simulator |
| FR-C-03 | R1 | Apply CK-01 through CK-13 validation rules and report severity, explanation and suggested fix for every finding. | Rule catalogue, rule engine, report generator |
| FR-C-04 | R1 | Generate human-readable web and CLI reports plus machine-readable JSON, using the standard CLI exit codes. | Web report, CLI, JSON serializer |
| FR-C-05 | R1 | Compare two normalised course models and report differences in structure, rules and grading points. | Course-model diff engine |
| FR-C-06 | R1 | Run Playwright browser tests for five roles and three screen profiles on Moodle 5.3 (PRD FR-C-06; decision 0017). | Playwright runner, role fixtures, screen profiles |
| FR-C-07 | R1 | Store per-course role expectations in YAML and test both permitted and prohibited access. | YAML expectation loader, assertion engine |
| FR-C-08 | R1; extended each later release | Provide one integration command to build, check, restore, test roles and run available grading/video smoke tests, producing one report. | Integration CLI, M1 build interface, Moodle test environments, Playwright, report aggregator |
| FR-C-09 | R1 | Provide a mentor-facing web interface launched through LTI to check a Course Studio package or mentor-uploaded Moodle backup. | LTI gateway, upload validation, checker service, report view |

All nine functional requirements are included. The implementation must also meet the acceptance criteria in PRD §C2.7.

## 3. Architecture

### 3.1 Component overview

The Course Checker consists of a shared checking library, a CLI, a mentor-facing web interface, a browser-role-test runner and an integration harness.

```mermaid
flowchart TD
    A[Course Studio package] --> B[Course model builder]
    C[Moodle .mbz upload] --> D[Moodle backup parser]
    D --> B
    B --> E[B2 course model]
    E --> F[Availability and completion evaluator]
    F --> G[CK-01 to CK-13 rule engine]
    G --> H[Findings and JSON report]
    H --> I[CLI report]
    H --> J[Mentor web report]

    K[LTI 1.3 launch] --> J
    L[YAML role expectations] --> M[Playwright role-test runner]
    M --> N["Role x screen results (Moodle 5.3)"]

    O[Integration CLI] --> P[M1 sample-course build]
    P --> Q[Course checker]
    Q --> R[Restore on Moodle 5.3]
    R --> M
    R --> S[Grading and video smoke tests when available]
    N --> T[Consolidated integration report]
    S --> T
```

### 3.2 Component responsibilities

- **Course-model builder:** Reads a Course Studio package or parses a Moodle backup and produces the B2 normalised course model. For package models, it copies the package's declared `total_points` into `course.total_points`. For an `.mbz` model, including a merged course, it receives the independently declared target as a separate input and writes that value to `course.total_points`; it never derives the target from the gradebook items. A merged course remains `source.kind = mbz`. It also runs the shared media extractor that fills `media_refs` (CK-12 scope: §3.4a): one implementation, reused by Course Studio, not yet implemented.
- **Rule engine:** Applies the defined validation rules to the course model. Each finding includes a rule ID, severity, message and fix hint.
- **Availability evaluator:** Evaluates Moodle availability and completion rules and simulates whether a learner can reach each section and activity.
- **Course-model diff:** Compares two course models for structural, rule and point differences.
- **CLI:** Supports course checking, model comparison and integration-test execution.
- **Mentor web interface:** Accepts supported course inputs and displays findings grouped by severity, with links to the affected item and suggested fixes.
- **Role-test runner:** Uses Playwright, fixed test accounts and YAML expectations (§6.5) to test permitted and prohibited access. The fixed test accounts are made once by the setup script (§6.3), not by the runner.
- **Integration harness:** Coordinates sample-course generation, checking, restoration, role tests and available module smoke tests.

#### CK-03: independent grading target

CK-03 compares the sum of graded activity points with an independent course target. It must not use the computed gradebook total as its own target.

- **Package model (`source.kind = package`):** use the package's declared `total_points`. If it is absent or null, use the B1 default of 100.
- **Moodle backup model (`source.kind = mbz`):** use `course.total_points` only when the model builder was supplied an independent target. This includes merged courses; the merged target is supplied separately to the builder and written into `course.total_points`. The merged course remains `source.kind = mbz`.
- **No independent target:** if an `.mbz` model has no independently supplied target, `course.total_points` remains absent or null and CK-03 reports `not checked`. Do not apply the package default of 100 and do not infer a target from gradebook items.
- **Calculation:** sum `grade_item.max_grade` across graded activities and exclude ungraded activities. Compare that sum with the independent target. A matching sum is `pass`; a mismatch is `finding`.
- **Report:** include the target, calculated sum, difference and the grade items counted.
- **Decided by the guide on 29 November 2026 (review A1; §12 item 27):** Moodle returns grades with five decimal places (for example `100.00000`), so comparing floating-point numbers would report differences that are not there. Compare `max_grade`, `total_points` and the sum as exact decimal numbers (Python `Decimal`, built from the stored text and never from a float), with **no tolerance**: equal means equal. The guide decided exactly this ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 2); it matches contract B4 rule R9 (exactly equal, no rounding). The rule is built with CK-03 in Release 1. There is one report state, `not checked` (guide, [issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 3; §12 item 20). **How the decimal text survives (peer review of 29 November 2026).** In the course model (B2) `max_grade` and `total_points` are JSON numbers, so a default JSON reader would turn `100.00000` into a float before CK-03 sees it. Two rules keep the text: (1) every code path that reads a course model, the checker's own loader and the comparison in §3.7, parses with `json.loads(text, parse_float=Decimal)`, so a number written with a decimal point is built from its own digits and never passes through a float (integers are exact already; `Decimal` of an `int` is exact); (2) the model builders (package, `.mbz`, Moodle web services) read the points from the source text (YAML, XML, or the web-service JSON read the same way) into `Decimal` and write them to the model as the decimal digits, never `float`. A value that cannot be read this way is reported as `not checked`, not guessed. **Writing it back (serialization).** A `Decimal` must be written into a JSON course model as a **JSON number token with its exact digits** (for example `100.00000`), never as a quoted string and never through a binary float. Python's standard `json.dumps` cannot do this (it refuses `Decimal`, and converting to `float` first loses the digits), so the writer is a deliberate, small piece of code in `libs/contracts` that emits the number token itself, or the model stays in memory as `Decimal` and is never round-tripped through `json.dumps`. The choice is made when CK-03 is built in Release 1; no new dependency is added for it without the licence check of PRD C-11, and a test must show that `100.00000` goes in and comes out unchanged and that a quoted string is rejected by the B2 schema. Two limits, said openly: the B2 schema text for `max_grade` still says the comparison is "undecided" (a description only; changing it is a contract edit for the guide and is not done here), and a test that a five-place value such as `100.00000` is not changed on the way in is a Release 1 test of CK-03, not a Release 0 result. See decision 0003, section 3. The explanation is kept here only; §3.4 and §3.7 point to it.

For a merged course, the final project is part of the course and counts in the graded sum. The intended merged total must be declared independently before the test when the merged package adds graded points. The builder's exact API/input mechanism remains an implementation detail to be specified when FR-C-01 is designed; this document does not invent a CLI flag or another source for the target.

### 3.3 Execution boundaries

The shared checker library performs parsing, validation and model comparison. The web interface handles requests and presents results. The CLI supports local and CI execution. Browser automation runs through Playwright against dedicated lab Moodle instances.

Long-running integration tasks must execute outside web request handlers, in accordance with PRD OPS-10.

The module interacts with Moodle through supported backup files, Moodle's standard web-services API, LTI 1.3 and browser automation for tests. It must not modify Moodle's source code, database directly or install Moodle plugins.

### 3.4 Rule catalogue CK-01 to CK-13 (FR-C-03)

PRD §C2.3 names the thirteen rules and says each has an id, a severity, a message and a fix hint. It gives
**only the rule names**. Everything below that is not the PRD name is a **Proposal** for the guide: the
trigger written in B2 terms, the severity, the message and the fix hint. The rule names are copied from
the PRD unchanged. Every rule reads only the B2 course model (decision 0003); none reads the raw `.mbz`
or package.

**Severity (decided by the guide, §12 item 12).** In v1 every rule is an **error**: each one enforces a PRD rule
(B1.2, B1.3, B1.4, B7, C-08, C-09) whose breach either stops a learner, gives a wrong grade or breaks
a protected item. No rule is a warning in v1. The report still groups by severity (C2.4), so a later
warning-level rule is an additive change. If a mentor finds a rule too strict in use, its severity is
changed through this design, never in code.

**Report state per rule (§3.6).** For each rule and each item it applies to, the result is `pass`,
`finding` or `not checked` (the last when the model lacks the data: a null value, decision 7, or a
package model without completion or badge data). A `not checked` is listed in the report and is never
counted as a pass.

**Messages** follow UI-05: what happened, naming the item, then what to do. `{title}`, `{idnumber}` and
`{section}` are filled from the model; an item without an `idnumber` is named by its title and section
number.

| Rule (PRD name) | Triggers when (B2 terms) | Input it can judge | Message (Proposal) | Fix hint (Proposal) |
|---|---|---|---|---|
| **CK-01** Unreachable section or activity | The path simulation (§3.5) **proves** the section or activity can never open for a learner: its availability, or its section's, evaluates to `false`, and no CK-04, CK-05 or CK-13 finding, nor CK-02 (decided by the guide, §12 item 24), explains why (then the item is listed as unreachable, "explained by CK-0x", and is not a CK-01 finding: "Rules that fire together" below). An item whose availability is `unknown` (an unsupported or grade condition, `visible: null`, unknown completion of the item it waits for) is `not checked`, never CK-01. An item with `visible: false` is hidden on purpose and is not CK-01 | Package and `.mbz` | "{title} ({idnumber}) in section {section} can never be reached by a learner: its access condition can never be met." | "Change the access condition of {title}, or of the item it waits for, so a learner who works through the course in order can reach it." |
| **CK-02** Completion rule that can never be met | An activity's `completion` asks for something the activity cannot give: `use_grade` or `pass_grade` with `grade_item` null; `submit` on a type with no submission (for example `page`, `url`, `label`) | Package and `.mbz` | "{title} ({idnumber}) can never be marked complete: its completion rule asks for {condition}, which this activity does not have." | "Change the completion rule of {title} to one the activity supports, for example 'view' for a page, or add the missing grade item." |
| **CK-03** Graded points ≠ target total | The sum of `grade_item.max_grade` over graded activities differs from the independent target `course.total_points` (rules in §3.2 "CK-03: independent grading target") | Package always; `.mbz` only with an independent target, else `not checked` | "The graded activities add up to {sum} points, but the course target is {target} (difference {difference})." | "Change the points of the graded activities, or the course target, so they are equal. Graded items counted: {list}." |
| **CK-04** Unlock rule refers to a missing activity | An `availability` completion condition names a `cm` that is no activity in the model, or a `cm = -1` (previous activity) that resolves to nothing (decision 5) | Package and `.mbz` | "The access condition of {title} ({idnumber}) waits for an activity that is not in the course." | "Point the condition at an activity that exists in this course, or remove the condition." |
| **CK-05** Circular unlock rules | The availability completion conditions form a cycle: A waits for B and B, directly or through others, waits for A | Package and `.mbz` | "{title list} wait for each other in a circle, so none of them can open." | "Remove one condition from the circle so at least one of these items opens first." |
| **CK-06** Duplicate or invalid idnumber | Two sections or activities share one `idnumber`, or an `idnumber` does not have the B1.2 rule 6 form (lowercase letters and digits joined by single hyphens) | `.mbz`. A package with a duplicate or invalid `idnumber` fails B1 first and is reported as the B1 error, not CK-06 (boundary below). An activity with a null `idnumber` is not a CK-06 finding: CK-06 judges only `idnumber` values that are present (guide point 5 on issue #232, comment 7176861868; §12 item 14) | "The idnumber '{idnumber}' is used by {count} items: {items}." / "'{idnumber}' on {title} is not a valid idnumber." | "Give every item its own idnumber of lowercase letters and digits joined by hyphens, for example wk-02-task." |
| **CK-07** Protected item missing, duplicated or changed | Compared with the per-run reference model of the B8.1 template (decision 0003 #21). **CK-07 judges identity and configuration of protected items.** A protected item is found by its `idnumber` (`final-project`, `course-feedback` or a configured one; decision 0003, decisions 4 and 9 and the implementation clarification; PRD B1.4), never by its `cmid`. It is reported when the protected `idnumber` is absent, appears twice, or differs field by field (as FR-C-05: `type`, title, `visible`, `availability`, `completion`, `grade_item`). **No `cmid` is ever compared between two models** (decision 0003 #4: `cmid` has meaning only inside its own model). A field that holds a `cmid`, such as an availability `cm` condition, is first turned into an `idnumber` inside its own model (the reference value with the reference model's `cmid` values, the current value with the current model's) and the `idnumber`s are compared. **Criteria:** the course-completion and badge criteria are compared by identity, as `{type, idnumber}`: a reference criterion's `cmid` is resolved to an `idnumber` with the reference model's own `cmid` values and a current criterion's with the current model's own; a type-only criterion (null `cmid` and `idnumber`) is compared by its `type`. **A current criterion whose present `cmid` or `idnumber` does not resolve in the current model is left to CK-08**: CK-07 reports no changed-criterion finding for it, so one dangling criterion gives one finding (CK-08), not two. **Deleted protected activity:** this is the design's stated exception (§12 item 25). Deleting `final-project` gives a CK-07 *missing* finding for the item, and any criterion that named it no longer resolves, which gives a separate CK-08 finding. They are two findings with two causes (the item is gone; a criterion points at nothing), not a duplicate. How a reference criterion is paired with a current one is settled when CK-07 and FR-C-05 are built; the rule fixed here is only that an unresolved criterion is never a CK-07 finding (§12 item 25) | `.mbz` with `--reference-model`; without it, `not checked` for the comparison (risk 11). Missing or duplicated is still judged by `idnumber` | "The protected item {idnumber} is {missing / present {count} times / changed: {field} was {old}, now {new}}." | "Restore the protected item from the template course. LearnOps never generates or changes protected items (PRD B1.4)." |
| **CK-08** Course completion or badge criteria refer to missing items | **CK-08 judges unresolved references that are present.** For each entry of `course_completion.criteria` and `badges[].criteria`: a **non-null `cmid`** must be the `cmid` of an activity **in the same model**, and a **non-null `idnumber`** must be the `idnumber` of an activity in the same model; a present reference that fails is a finding. A `cmid` or `idnumber` that is absent or null is **never itself a finding**: it means the criterion carries no activity reference there. In particular a **type-only criterion** (`type` set, `cmid` and `idnumber` null) is valid and gives no CK-08 finding; the badge criteria of the published Moodle 5.3 B8.1 backup are of this kind, because they refer to the course, not to an activity (decision 0003 #18 and §4, item 3; no badge criterion that refers to an activity was verified in that backup). Each criterion is resolved with the checked model's own `cmid` values only; it is never resolved against the reference model and no `cmid` is compared across models (decision 0003 #4). CK-08 does not need the reference model, so it runs without `--reference-model`. An unresolved criterion is reported here and only here: CK-07 leaves it alone (CK-07 row). The B8.3 case (a scripted edit **approved in principle by the guide**, [issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 4; **built on 30 November 2026** by `make_ck08_fixture.py`, labelled synthetic, in the release `testdata-b8-3-v1`; on that v2 file no checker has run, so that CK-07 stays silent was a hand comparison by idnumber, not a result; the file in the release `testdata-b8-3-v3` was rebuilt from the v3 baseline and the checker reports exactly one error on it) changes one criterion's `cmid` to a value absent from the course model and leaves `idnumber` absent; it deletes no activity | `.mbz`; package models have `course_completion` and `badges` null, so `not checked` (B8.2 answer A7) | "The {course completion / badge '{name}'} criteria name {idnumber or cmid}, which is not in the course." (only for a reference that is present) | "Point the criteria at activities that exist, or remove the stale criterion." |
| **CK-09** Assignment without a valid marking table, or marking-table points ≠ assignment points | An `assignment` has `marking_table.present` false, or `marking_table.points_total` differs from `grade_item.max_grade` (decision 15). One shared B1.3 parser serves package and `.mbz` models. `points_total` is null when no table exists or parsing fails; for an `.mbz` the table is the HTML table marked `data-marking-table="v1"` (PRD B1.3). Already settled: #67 point 4 and `contracts/course-model.v1.schema.json`, cited in the guide's comment 7176861868 (§12 item 15). A protected item (B1.4) is `not checked` ([guide, issue #112, 7 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7481049744)) | Package and `.mbz` (the builder fills `marking_table`) | "{title} ({idnumber}) has {no marking table / a marking table worth {table} points but is graded out of {points}}." | "Add a marking table to the task description (PRD B1.3), with rows that add up to the assignment's points." |
| **CK-10** Graded assignment without marking workflow | An `assignment` with a non-null `grade_item` has `marking_workflow` false. An assignment with `grade_item` null (grade None, §12 item 33) is not graded and gets no CK-10 finding. Null `marking_workflow` is `not checked` (decision 7; package models, §12 item 16) | `.mbz`; package models keep `marking_workflow: null` and CK-10 reports `not checked` (guide point 5 on issue #232, comment 7176861868; §12 item 16) | "{title} ({idnumber}) does not use marking workflow, so a saved grade can reach learners before a mentor releases it." | "Turn on 'Use marking workflow' in the assignment's grade settings (PRD B1.2 rule 4, C-09)." |
| **CK-11** Practice (H5P) activity with a grade item | An activity of `type` `h5p` has a non-null `grade_item` | Package and `.mbz` | "The practice activity {title} ({idnumber}) has a grade item; practice must stay ungraded." | "Remove the grade from the H5P activity (set its grade type to none). Practice is never graded (PRD B7)." |
| **CK-12** Media referenced by a full fixed URL instead of a relative path | A listed in-scope embedded-media reference in `media_refs` has any URI scheme except `data:` (for example `http:`, `https:`, `ftp:`, `file:`), or is protocol-relative, beginning `//host/` ([guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092)). Relative paths, `@@PLUGINFILE@@/...` references and `data:` URIs are listed but not flagged. If `media_refs` is absent, `not checked` (decision 16). Scope, extraction and the open point on other URI schemes: §3.4a | Package and `.mbz` when the builder fills `media_refs` | "{title} ({idnumber}) refers to media by a full address: {url}." | "Store the media file with the course and refer to it by a relative path, for example media/week-01/diagram.png (PRD C-08)." |
| **CK-13** Activity used in an unlock rule without completion tracking | An activity is named by an availability completion condition with an explicit `cm`, and its `completion.tracking` is `none`. **Null:** B2 requires `completion.tracking` on every activity (`none`, `manual` or `automatic`), so it is never null in a valid model; a source the builder cannot read gives no model (§10), not a CK-13 result. **Unsupported activity types:** CK-13 reads only `completion.tracking`, which every activity has whatever its type, so it applies to types outside the B1 mapping too (decision 0003: "not checked" covers type-specific rules only). **`cm = -1`:** not CK-13, because it skips untracked activities by definition (decision 5); an unresolved `-1` is CK-04 | Package and `.mbz` (a package cannot plant it, §11.3) | "{title} ({idnumber}) unlocks {dependants} but has no completion tracking, so it can never count as complete." | "Turn on completion tracking for {title} (PRD B1.2 rule 5)." |

#### 3.4a CK-12 scope and decision history (moved from the rule row, review A6)

The CK-12 row above keeps only the rule. Its scope, who decided it and what stays open are here, unchanged in meaning:

**Scope decided by the guide ([issue #232](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 6; B2 `media_refs` description, decision 0003 #16):** the embedded-media scope listed below is the v1 definition; `data:` URIs are not flagged; Moodle `@@PLUGINFILE@@/...` references pass; ordinary links (including PDF links) and `iframe` embeds are not checked in v1; one shared extractor in the FR-C-01 model builder, reused by Course Studio. **Extraction and flagging are two steps.** *Extraction, as confirmed by Akshita as the affected M1 owner ([issue #232 comment](https://github.com/narenccode/learnops/issues/232#issuecomment-7183976351)):* `media_refs` lists every in-scope embedded-media reference as written, including relative paths, `@@PLUGINFILE@@/...` references and `data:` URIs, and each URL of an `srcset` is its own entry. The guide's decision does not state this listing in so many words. *Flagging:* CK-12 flags a listed reference that has any URI scheme except `data:`, or is protocol-relative ([guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092)). The B2 description and the shared vectors still call other schemes open until their `/contract-change` merges. Relative paths, `@@PLUGINFILE@@/...` references and `data:` URIs are listed but not flagged. If `media_refs` is absent, `not checked` (decision 16). The v1 scope covers Markdown images (including reference-style images); HTML `img` (`src`, `srcset`), `video` (`src`, `poster`), `audio` (`src`), `source` (`src`, `srcset`) and `track` (`src`) elements in activity bodies, including raw HTML inside a Markdown body, including HTML bodies from `.mbz` backups. Ordinary links (including PDF links) and `iframe` embeds are not in scope: they are not listed and not checked in v1. The extractor (one implementation in the FR-C-01 model builder, reused by Course Studio) is not implemented. The shared test vectors (24 cases) are in `contracts/test-vectors/media-refs.v1.json`, checked by `libs/contracts/tests/test_media_refs_vectors_v1.py`; the extractor and CK-12 must pass them. They keep the two steps apart: extraction lists every in-scope reference as written (Akshita's listing interpretation), and flagging is limited to the decided forms. Flagging of other URI schemes is decided ([guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092)); decision 0003 and 0023 are updated by that contract change. Akshita's formal approval of the B2 `/contract-change` is given on the pull request.

**Small examples that trigger each rule** (B2 fragments; only the fields that matter; `cm` values are
the `cmid` of another activity in the same model):

| Rule | Example |
|---|---|
| CK-01 | An activity with `availability: {"op": "&", "c": [{"type": "date", "d": "<", "t": 1577836800}]}` (only before 1 January 2020): no learner can reach it now |
| CK-02 | `{"type": "page", "completion": {"tracking": "automatic", "submit": true}}`: a page has no submission |
| CK-03 | `course.total_points: 120` with graded `max_grade` values 25 + 25 + 25 + 25 = 100 |
| CK-04 | A condition `{"type": "completion", "cm": 999, "e": 1}` where no activity has `cmid` 999 |
| CK-05 | Activity A (`cmid` 3) waits for `cm` 7, and activity B (`cmid` 7) waits for `cm` 3 |
| CK-06 | Two activities with `idnumber: "wk-01-task"`, or one with `idnumber: "Week 1 Task"` |
| CK-07 | The reference model has `final-project` with `max_grade` 100; the checked model has it with 80, or has no `final-project`. The `cmid` of `final-project` may differ between the two models and is never compared |
| CK-08 | Three criterion examples are listed below the table: a valid type-only criterion (no finding), a present but unresolved `cmid`, and a present but unresolved `idnumber` |
| CK-09 | `{"type": "assignment", "grade_item": {"max_grade": 25}, "marking_table": {"present": true, "points_total": 20}}` |
| CK-10 | `{"type": "assignment", "grade_item": {"max_grade": 25}, "marking_workflow": false}` (an assignment with `grade_item` null and `marking_workflow` false gives no finding) |
| CK-11 | `{"type": "h5p", "grade_item": {"max_grade": 10}}` |
| CK-12 | `media_refs: ["https://example.invalid/media/diagram.png"]` |
| CK-13 | Activity B waits for `{"type": "completion", "cm": 4}`, and activity 4 has `completion: {"tracking": "none"}` |

**CK-08 criterion examples** (B2 `criterion` fragments, valid against `contracts/course-model.v1.schema.json`; the
model holds the two activities listed in `model_activities`; the `type` labels are the builder's naming, decision 0003
§4, and only illustrate the shape):

```json
{
  "model_activities": [
    {"cmid": 101, "idnumber": "wk-01-task"},
    {"cmid": 102, "idnumber": "wk-02-task"}
  ],
  "examples": [
    {"case": "type-only criterion, as the badge criteria of the 5.3 B8.1 backup",
     "criterion": {"type": "course", "cmid": null, "idnumber": null}, "ck08": false},
    {"case": "present cmid that no activity of this model has",
     "criterion": {"type": "activity", "cmid": 999, "idnumber": null}, "ck08": true},
    {"case": "present idnumber that no activity of this model has",
     "criterion": {"type": "activity", "cmid": null, "idnumber": "old-quiz"}, "ck08": true}
  ]
}
```

**Rules that fire together: the root cause is reported once (decided by the guide, §12 item 13).** A
cycle (CK-05), a missing target (CK-04), an untracked activity (CK-13) or, as the guide decided (§12 item 24), a completion rule that can never be met (CK-02) also leaves the waiting item unreachable. That item is still listed as unreachable, with its cause (FR-C-02), but it is **not** counted
as a separate CK-01 finding: its report line says "explained by CK-0x" (§3.6). The mentor fixes one thing
and sees why. CK-01 is reported as its own finding only when no CK-04, CK-05 or CK-13 finding (nor CK-02, decided in §12 item 24) explains
the item, for example a date window that has already closed. The alternative, reporting CK-01 as well,
was not chosen because it doubles the findings for one cause.

How "explains" is traced (Proposal): an unreachable item is explained by CK-0x when every condition that
makes its availability, or its section's, `false` is `false` only because of that finding: the condition
names a missing activity (CK-04), is part of a cycle (CK-05), names an activity whose
`completion.tracking` is `none` (CK-13), or names an activity whose completion rule can never be met
(CK-02: decided by the guide, §12 item 24; §3.5: such an activity is never completed), directly or through an item that is itself explained. If any
`false` part has another cause, the item is a CK-01 finding. An item explained by more than one finding
lists each of them.

**CK-02 as an explaining rule (decided by the guide on 29 November 2026; extends his item 13, §12 item 24).** The guide's answer
on item 13 names CK-04, CK-05 and CK-13. §3.5 already says that a completion condition the activity can
never meet is CK-02 and makes its completion "never", and a "never" completion makes every condition
that waits for it `false`. Without CK-02 in the list, an item that waits for such an activity would get
CK-01 as well as the CK-02 finding on the activity it waits for: one cause, two findings. Example: B is a
`page` with `completion: {submit: true}` (CK-02), and A's availability waits for B's completion: B has the
CK-02 finding, and A is listed "explained by CK-02", not as a CK-01 finding. This is the same root-cause
rule applied to a fourth cause. It changes no detection: CK-02 and CK-01 still fire on the same inputs,
and only the counting of the waiting item changes. The existing B8.3 data
is unaffected, because no variant plants a waiting item behind a CK-02 activity (§11.3).

**Boundary between B1 validation and CK rules (decided: the guide confirmed this proposal, §12 item 17).**
A package is first checked by the shared B1 validator (`libs/contracts`), as the B.0 rule 4 asks of
every contract document. Then:

- **The package fails B1** (any `report.errors`): the run reports **only** the B1 validator's errors,
  with their own code and rule (for example `duplicate_idnumber`, B1.2 rule 6; `body_file_missing`,
  B1.1), and no B2 model is built. Every CK rule is listed once as `not checked` with the reason "the
  package failed B1 validation". The exit code is `1`. No CK finding is ever reported for a package
  that fails B1, so the same package always gives the same result.
- **The package passes B1:** the builder makes the B2 model and every CK rule runs on it.
- **An `.mbz`** has no B1 step: the builder makes the B2 model directly, and every CK rule runs.

So a duplicate `idnumber` **in a package** is always the B1 error `duplicate_idnumber`, never CK-06,
because B1.2 rule 6 already rejects it. CK-06 is the rule for models built from an **`.mbz`**, where no B1
step ran, and for the "invalid form" half of the rule there. The B8.3 expectations (§11.3) follow this.

### 3.5 Learner-path simulation (FR-C-02) (Proposal)

The simulation answers one question for CK-01: can a learner who works through the course reach each
section and activity? It never guesses. Every answer is one of three values, and only a **proven** "no"
becomes a finding:

| Result for an item | Meaning | Reported as |
|---|---|---|
| **reachable** | A learner can open it, shown step by step | `pass` |
| **unreachable** | Every way to open it was evaluated, and none can ever be met | CK-01 `finding`; or, when a CK-04, CK-05 or CK-13 finding (or CK-02, decided by the guide, §12 item 24) explains it, listed as unreachable "explained by CK-0x" and not counted as a CK-01 finding (§3.4, §12 item 13) |
| **unknown** | Opening it depends on something the simulation cannot evaluate (below) | `not checked`, with the reason; never CK-01 |

**Conditions (three-valued).** Each availability condition evaluates to `true`, `false` or `unknown`:

- **Date: evaluated over time, not only on the run date.** The question is "can this condition ever be
  true on or after the run date?", because a course is used over weeks:
  - `from t` (`d` is `>=`): it becomes true at `t` and stays true, so it can be met: `true` for
    reachability, even when `t` is still in the future. A future start date is never CK-01.
  - `until t` (`d` is `<`): `true` if `t` is after the run date; `false` if `t` has already passed,
    because it can never become true again (the window has closed).
  - Several date conditions joined by `&` are `false` only when their windows cannot overlap at any time
    on or after the run date (for example `from 1 March` and `until 1 February` of the same year, or an
    `until` date already passed); otherwise `true`.
  - Any other combination the simulator cannot settle this way (for example dates inside a negated group,
    or a date window mixed with conditions that can only be met before it closes) is `unknown`, never
    `false`.
  - **Run date (Proposal, review A2; §12 item 28).** A date condition can change from `true` to `false` as time passes, so the date the run used must be known. Every run records it (`run_date`, a calendar date in the site time zone) in the report header and in `input.run_date` of the JSON, and `checker check --as-of <YYYY-MM-DD>` sets it, so a result can be reproduced on another day. Without `--as-of` it is today's date.
- **Activity completion** (including `cm = -1`, decision 5): `true` once the named activity is
  *completed* in the simulation; `false` when it can never be completed (below); `unknown` when its
  completion is unknown. A `cm` that names no activity is `false` (and CK-04).
  - **The `e` value (Proposal, review A3; §12 item 29; to be confirmed on the Moodle 5.3 lab).** Moodle writes `e` as `0` (the activity must be incomplete), `1` (complete), `2` (complete with a pass grade) or `3` (complete with a fail grade). `1` is read as above. `0` is `true` while the named activity has not been completed, and a learner starts with nothing completed. `2` and `3` are `unknown`, because a mentor gives the grade. Any other value is `unknown`, never `false`.
- **Any other condition type** (grade, group, grouping, user profile, a negated group `!&` or `!|`, or a
  type the builder does not recognise): `unknown`. Grade conditions stay `unknown` because the simulated
  learner has no grades (§12 item 18).
- **Operators:** `&` is `false` if any part is `false`, otherwise `unknown` if any part is `unknown`,
  otherwise `true`. `|` is `true` if any part is `true`, otherwise `unknown` if any part is `unknown`,
  otherwise `false`. So an unsupported condition next to a proven-false one still proves the item
  unreachable, and an unsupported condition never makes an item unreachable by itself.
- **`visible`:** `false` keeps the item closed to learners on purpose. That is not CK-01, because the
  author chose it. `null` makes the item `unknown` (decision 7).
  - **Hidden items and what depends on them (Proposal, review A4; §12 item 29).** An item with `visible: false` is never opened by the simulated learner, so its completion is `unknown`, not "never": every condition that waits for it is `unknown`, and an item behind such a condition is `not checked`, never CK-01. An activity inside a hidden section inherits the hidden state of the section. **What this changes:** before this Proposal §3.5 did not say what a hidden item's completion is; read literally (an item that never opens never completes), the conditions that wait for it were `false`, and an item behind such a condition could be reported as CK-01. They are now `unknown`, so that item is `not checked`. **No B8.3 case changes:** none of the B8.2 or B8.3 packages sets `visible`, no expected finding mentions a hidden item, and the `.mbz` variants of §11.3 plant availability, completion, grade or workflow settings, not visibility.

**Completion is simulated only when its conditions can really be met** by a learner with no help from a
mentor:

| `completion.tracking` | Completed in the simulation when the activity is open, and… |
|---|---|
| `none` | never: it can never count as complete (dependants are then `false`; CK-13) |
| `manual` | always: the learner ticks it themselves |
| `automatic` | every condition that is set can be met by the learner alone: `view` yes; `submit` yes for an `assignment`, and `unknown` for a type outside the B1 mapping (decision 6); `use_grade` or `pass_grade` `unknown`, because a mentor gives the grade; no condition set at all `unknown`. One `unknown` condition makes the completion `unknown`. A condition the activity can never meet is CK-02 and makes the completion "never" |

**Loop.** Start with an enrolled learner, nothing completed, no grades, on the run date. Repeatedly mark
items open (all conditions of the section and the activity `true`) and completed (table above) until
nothing changes. An unreachable activity can never be completed, and one whose reachability is unknown has
unknown completion; both feed back into the conditions that name them, so the loop repeats until neither
the open set nor the never-completed set changes. Then every item is **reachable** (it opened),
**unreachable** (its availability, or its section's, is proven `false`) or **unknown** (anything else).

### 3.6 Report states and output (FR-C-04) (Proposal)

**One run, three outputs:** the CLI report, the mentor web report (§6.1) and JSON, all from the same
result. Findings are grouped by severity (C2.4); each shows the rule id, severity, message, fix hint and
the affected item (section number, title, `idnumber`, and a link in the web report).

**Unreachable items explained by another finding (§3.4, §12 item 13).** They are listed under the finding
that explains them, never as a separate CK-01 finding, and are not counted in `summary.errors`. The CLI
and web line reads, for example: "Week 3 (wk-03) cannot be reached: explained by CK-04." In JSON they are
in `unreachable_explained` (field name a Proposal, §12 item 19).

**JSON (Proposal; field names to be fixed before FR-C-04 starts, §12 item 19):**

```json
{
  "checker_version": "0.1.0",
  "input": {"kind": "package", "name": "sample-course", "run_date": "2026-11-29"},
  "summary": {"errors": 1, "warnings": 0, "not_checked": 2},
  "findings": [
    {"rule": "CK-03", "severity": "error",
     "message": "The graded activities add up to 100 points, but the course target is 120 (difference 20).",
     "fix_hint": "Change the points of the graded activities, or the course target, so they are equal.",
     "item": {"section": null, "idnumber": null, "title": null}}
  ],
  "unreachable_explained": [],
  "not_checked": [
    {"rule": "CK-08", "item": {"section": null, "idnumber": null, "title": null},
     "reason_code": "package_model_lacks_data", "reason": "The package model has no course completion or badge data."},
    {"rule": "CK-10", "item": {"section": 2, "idnumber": "wk-02-task", "title": "Week 2 task"},
     "reason_code": "package_model_lacks_data", "reason": "A package model does not say whether the assignment uses marking workflow."}
  ]
}
```

**Reading the example.** `summary.errors` counts the entries of `findings` with severity `error` (here 1),
and `summary.not_checked` counts the entries of `not_checked` (here 2): one entry per rule **and** per
item, so a rule that cannot judge three assignments gives three entries, each naming its own item. An
entry for a rule that applies to the whole model (CK-08 on a package: there is no completion or badge
data at all) has `item` fields set to `null`, as the CK-03 finding does for the course target. A reader
can therefore check `summary` against the lists. There is exactly one not-checked state, named
`not checked` (guide, [issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 3); the report never uses `cannot judge`
or any second state.

The CLI and web summary line always shows both counts, for the example "1 error, 2 not checked", and for
a run with no error finding "0 errors, N not checked". No report describes a result as "clean" (§12 item 20).

With a CK-04 finding on week 3, `unreachable_explained` holds one entry instead of a CK-01 finding:

```json
{"item": {"section": 3, "idnumber": "wk-03", "title": "Week 3"}, "explained_by": ["CK-04"]}
```

**Why items are `not checked` (Proposal, review A5; §12 item 19).** Every `not_checked` entry carries a `reason_code` besides its text reason. The codes are a Proposal: `grade_condition`, `grade_based_completion`, `hidden_item`, `unsupported_condition`, `null_value`, `package_model_lacks_data`, `course_too_large` (CK-01 only), `media_refs_absent`, `ungraded_assignment` and `protected_item`. The CLI and web summary lines show how many items are `not checked` for each code, for example "2 not checked: 1 grade_based_completion, 1 package_model_lacks_data". **Known limitation:** on a real course whose completion is graded (`use_grade`, `pass_grade`), a mentor gives the grade, so the simulation cannot judge it and CK-01 reports less there; the count per code makes that visible instead of hiding it.

**The run date** used by the availability evaluator is in the report header and in `input.run_date` (§3.5, §6.2).

The JSON never contains file contents, tokens or personal data (§9.3).

**Exit codes (OPS-05):** `0` = no error finding; `1` = at least one error finding; `2` = the checker
could not run (for example an unreadable input or bad configuration, §10). `not checked` items
do not affect the exit code: it follows error findings only. `cannot judge` (decision 0003 #25 and #17, and
the guide's words on #67) and `not checked` (C2.8, risk 11) are one state, named `not checked`. Every
report shows both the error count and the not-checked count, and never describes a result as clean (guide,
[issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 3; §12 item 20). No checker code exists yet, so there is no implementation to
compare with this rule; decision 0003 #17 and #25 still say `cannot judge` for CK-03 and are stale against it
(decision 0003 section 3 records the decision), a separate record clean-up this design does not make.

### 3.7 Course-model comparison (FR-C-05) (Proposal, review A9; §12 item 30)

Module 1's reverse-import test builds a course, checks it, imports it back and compares the two models, so the comparison needs a definition. Student 1 confirmed it on 8 December 2026 with the two changes written into it below.

- **Input:** two B2 course models (JSON, validated against the schema first).
- **Matching:** **sections by `number`** and **activities by `idnumber`**, never by `cmid` and never by position inside a section (decision 0003 #4 and #14). A section has no `idnumber` in an `.mbz` model (Moodle's `course_sections` has no such field), so its `number` is its identity, as in a restore and a reverse import; a package model's section `idnumber`, when both sides have one, is compared as an ordinary field. **When a section number differs** between the two models, the section is reported as `removed` at the old number and `added` at the new one: sections are never paired by title, and the activities inside it are reported as `moved` (their `idnumber` is found in the other model under another section number). An activity with no `idnumber` in a model cannot be matched: it is listed under `unmatched` for that model, and the comparison never guesses a match.
- **Compared, for sections:** `title`, `visible`, `availability` (B1 puts a week's unlock rule on its section) and `idnumber` where both models are packages. **Also:** `course.fullname`, `course.completion_enabled`, and `media_refs` when both models come from the same kind of input.
- **Not compared** (listed with a reason, and not a difference): a value one model does not state (`visible`, `completion_enabled`, `marking_workflow`, course completion, badges, an absent optional field), media between different kinds of input, an unlock reference that names no single activity, and database ids inside a condition.
- **Compared, for activities:** type, title, `visible`, the `number` of the section that holds the item, `availability` and `completion` (each `cm` turned into an `idnumber` inside its own model), `grade_item` (`max_grade` and grading type), `marking_workflow`, `marking_table` (`present`, `points_total`), `course.total_points`, the protected-item flag, and the course-completion and badge criteria (by `{type, idnumber}`). The sequence of `idnumber` values in a section is compared too, and a change of order is reported as `moved`.
- **Ignored:** `cmid` and every other database id, and `source` (kind, file name, hash). A date inside an `availability` condition is part of the rule and **is** compared. Points are compared as exact decimals (§3.2, §12 item 27).
- **Output:** a text report and JSON: `{"differences": [{"kind": "added|removed|changed|moved", "item": {"section": 2, "idnumber": "wk-02-task", "title": "Week 2 task"}, "field": "grade_item.max_grade", "a": 25, "b": 20}], "unmatched": {"a": [], "b": []}, "summary": {"differences": 1, "unmatched": 0}}`.
- **Exit code (OPS-05):** `0` when there is no difference and nothing is unmatched, `1` when there is any difference or any unmatched item, `2` when the comparison could not run (an unreadable or invalid model).

## 4. Contracts

| Contract | Provided / used | Fields or functions I rely on | Change needed? |
|---|---|---|---|
| B1 — Course package | Used | Course metadata, sections, activities, IDs, availability, completion, points and activity content references | None planned |
| B2 — Course model | Provided and used | Course metadata, sections, activities, availability, completion, grade items, marking workflow, protected items and badges. The fields each CK rule reads are in §3.4 | None: the schema is merged (`contracts/course-model.v1.schema.json`, #46); its decisions are in `docs/decisions/0003-b2-course-model.md`. The Release 0 freeze conditions (guide, [issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 1) are in the merged B2 freeze change ([PR #247](https://github.com/narenccode/learnops/pull/247)): the `media_refs` description is narrowed to the CK-12 scope (checked in `contracts/course-model.v1.schema.json`, with 24 vectors) and the criterion shape `{type, cmid, idnumber}` is read from the published 5.3 B8.1 backup (decision 0003 §4, item 3). Decision 0003 §6 says that record does not by itself mark B2 as frozen. CK-03 non-integer points is **decided** (the guide, 29 November 2026: exact `Decimal`, no tolerance; §3.2, §12 item 27, decision 0003 §3). The other B2 topics (other completion properties, `course_completion` and `badges` for packages, other URI schemes for CK-12) are deferred to Release 1, before FR-C-01 and FR-C-03, and are not Release 0 blockers (decision 0003 §3 and §6) |
| B3 — LTI 1.3 launch | Provided as integration lead | Subject, role, context, resource link and deployment identity; validated launch and course binding | No change planned |
| B4 — Moodle web services | Used for course lookup only | Course lookup (`core_course_get_courses_by_field`, by course id or shortname; PRD C2.6 "B4 (course lookup)"), for example to bind an LTI context to a Moodle course (PRD B3 course binding; §6.1). **B4 does not supply the section or activity `idnumber` values the checker needs:** the 5.3 lab run found that `core_course_get_contents` returns no `idnumber` for any section or activity to the service account (check 17), and `mod_assign_get_assignments` returns none either (check 18); [decision 0019](../decisions/0019-b4-lab-results-moodle-5-3.md), finding 1, and `contracts/moodle-ws.v1.md` §5 item 17 (the lab result is recorded by PR #251, merged on 28 November 2026; the item's wording in the contract still reads as the question, which is Student 3's to update) say that Module 2 may not rely on an `idnumber` from these calls. The checker's B2 course model therefore comes only from a Course Studio package or a Moodle `.mbz` backup (FR-C-01), which carry the activity `idnumber` values (a section `idnumber` is null in a `.mbz` model: decision 0003 #14); B4 course structure is not an input to any CK rule | None for the checker. The B4 text is Student 3's `/contract-change` (PR #251, merged on 28 November 2026), not changed here |
| B6 — Media paths and lesson manifest | Used | Relative media paths needed to detect CK-12 violations | None planned |
| B7 — H5P practice output | Used | H5P activity type and grading information needed for CK-11 | None planned |
| B8 — Test data sets | Used | B8.1 template (its B2 model is CK-07's reference), B8.2 clean sample (zero findings expected), B8.3 planted errors (the mapping is §11.3) | None to the contract; the B8.3 variants still to build are listed in §11.3 |

B2 and B3 are provided by this module, with B3 owned as part of the integration-lead responsibility. The other listed contracts are dependencies.

Every contract payload must be validated against its authoritative schema. After Release 0, contract changes must be additive and optional unless the approved contract-change process permits otherwise.

## 5. Data model

The PRD specifies two module records: `checker.run` and `checker.role_run`.

### 5.1 `checker.run`

Records an individual course-checking or comparison run.

| Field | Proposed type | Purpose |
|---|---|---|
| id | UUID | Unique run identifier |
| input | JSON | Input type and safe reference to the source package or backup |
| version | String | Checker version used |
| results | JSON | Findings, rule IDs, severity, messages and fix hints |
| lti_iss | String, nullable | The LTI issuer of the Moodle site. Stored with `lti_context`, because a context id means nothing without its issuer (B3 §7); a web request must match both. Null for a CLI run |
| lti_context | String, nullable | The LTI context id (B3) of the course the run belongs to (review A7). Set for a web run, null for a CLI run. A web request may read a run only when this equals the context of its LTI session (SEC-02) |
| started_by_sub | String, nullable | The LTI `sub` of the mentor who started a web run (pseudonymous; no name or email, B3 §10.1); null for a CLI run |
| run_date | Date | The run date the availability evaluator used (`--as-of`, §3.5) |
| status | String | One of `queued`, `running`, `succeeded`, `failed`, `cancelled`. `succeeded` means the checker ran, whatever it found: findings are results, not failures. `failed` means it could not run (exit code `2`) |
| created_at | Timestamp | Run creation time |

### 5.2 `checker.role_run`

Records a role-test run and its results matrix.

| Field | Proposed type | Purpose |
|---|---|---|
| id | UUID | Unique role-run identifier |
| matrix | JSON | Results by role and screen profile; the Moodle site (5.3) is recorded with the run |
| artefacts | JSON | References to failure screenshots and other test artefacts |
| lti_context | String, nullable | The LTI context id (B3) when the role run is shown in the mentor interface for one course (§6.1); null for a CLI or harness run, which is not tied to a course. Same read rule as `checker.run` (SEC-02): a web request may read it only when this equals the context of its LTI session |
| status | String | One of `queued`, `running`, `succeeded`, `failed`, `cancelled`; `succeeded` means the tests ran, whatever they found |
| created_at | Timestamp | Run creation time |

These field definitions are a proposed starting point, not a claim that the database schema already exists. Confirm types and mandatory fields during implementation.

### 5.3 Storage and migrations

- Store structured results as JSON where appropriate, with stable identifiers for each run.
- Store references to source inputs and test artefacts rather than duplicating large files in database records.
- Keep uploaded files and test artefacts outside the public web root.
- Do not store passwords, access tokens or secrets in run records.
- Use versioned, reversible database migrations as required by OPS-07.
- Document backup, restoration and undo procedures in the module README.

**For `docs/data-map.md` (SEC-06; added with the implementing pull request):** uploaded `.mbz` files and
packages (kept in `CHECKER_UPLOAD_DIR` until checked, then deleted); `checker.run` results (findings
name course items, never people); `checker.role_run` results and failure screenshots, which show only
the fixed test accounts; the LTI identity (`iss`, `sub`, context id) of the mentor who started a web run.
No name or email is stored (B3 §10.1), and nothing is sent to an AI provider (SEC-07).

The checker does not need to store media URLs for playback. When it detects fixed media URLs, it reports them as validation findings; the expected course representation uses relative paths.

## 6. Interfaces

### 6.1 Mentor web interface

The mentor interface is opened through an authenticated LTI launch.

It must allow an authorised mentor to check a Course Studio package or upload a Moodle `.mbz` backup created through Moodle's own Backup page.

The interface must:

- Display findings grouped by severity.
- Identify the affected section or activity.
- Show the rule ID, explanation and suggested fix.
- Display role-test results as a matrix of role and screen profile (Moodle 5.3), including screenshots for failures.
- Restrict access to the course context associated with the authenticated LTI session.

**How a Course Studio package reaches the checker (Proposal, review A11; §12 item 32).** The design assumes that the mentor **uploads** the package (a zip of the package folder) through the same path as a `.mbz`: `CHECKER_UPLOAD_DIR`, the size limit, the content checks of §9.2, and deletion after the check (SEC-05). The alternatives are retrieval from shared storage or a call to Course Studio; B1 defines the package but not its transport, so neither is assumed and no contract is invented. CK-07 needs a reference model (`--reference-model`, §6.4); how the web interface obtains one is not decided, so CK-07's comparison is `not checked` there until it is.

Exact HTTP route names and request/response schemas will be recorded after the shared application routing conventions are confirmed. They must not be invented independently of the repository's existing contracts.

### 6.2 CLI

Proposed command structure:

```text
checker check <input> [--reference-model <path>] [--as-of <date>] [--config <file>]
checker diff <model-a> <model-b> [--json] [--config <file>]
checker roles [--config <file>]
checker integration [--config <file>]
checker integration --undo <run-id> [--config <file>]
checker runs delete <run-id> [--config <file>]
```

`checker integration --undo` and `checker runs delete` are the undo commands of §6.3 (Proposal). The test-account setup script (§6.3) is a CLI too: it supports the three common options, and its undo is `--remove` (review A8).

Every command supports the three common options of PRD OPS-05 (they are required of every CLI, not
optional for some commands):

```text
--dry-run
--check
--config <file>
```

Expected behaviour:

- `--dry-run`: Print the intended operations without making changes.
- `--check` (PRD OPS-05: read-only status; exit `0` = OK, `1` = problems found, `2` = error): changes
  nothing. `checker check` and `checker diff` are already read-only, so `--check`
  adds **no separate exit-code contract**: the normal result applies. For `check`, the exit code is `1`
  when at least one **error** finding exists, `0` otherwise, and `2` for an execution error. For
  `diff`, **any difference gives exit `1`** and no difference gives `0` (Proposal, §3.7, review A9): a difference
  is not an error finding, but for a comparison "problems found" means the models are not equal. In a `check` run, a rule reported `not checked` does not change the exit code; the report
  still shows the error count and the not-checked count (§3.6, §12 item 20; OPS-05). For `roles` and
  `integration`, which do act on a lab site, `--check` is the read-only status form: it makes no
  change and uses the same `0` / `1` / `2` codes. **Proposal (review A8):** `checker roles --check` reports whether the lab site answers and every fixed test
  account exists, opens no browser, and exits `0` when all are ready and `1` when something is missing;
  `checker integration --check` reports whether the lab site answers and whether any course recorded by an
  earlier integration run is still present, and exits `1` when one is. With `--undo`, and for
  `checker runs delete`, `--check` exits `1` if anything recorded is still present (§6.3). The pull request
  that implements those commands may refine this.
- `--config` (PRD OPS-05: supported by every CLI, so optional in the synopsis): read configuration
  from the file; environment variables (§6.4) remain the other source.
- `--as-of <YYYY-MM-DD>` (`checker check` only; Proposal, review A2): the calendar date the availability evaluator treats as the run date. Default: today's date in the site time zone (`SITE_TIMEZONE`, B2). The date used is recorded in the report (§3.5, §3.6).
- `--reference-model <path>` (`checker check` only): supplies the B2 course model of the B8.1 template course, built from its `.mbz` backup. CK-07 uses it to compare protected items field by field (decision 0003 #21). If it is absent, CK-07 reports `not checked` for that run, not a fault, and the report says the protected items were not compared (decision 0003 #21; §12 item 11). CK-08 does not use the reference model. Planned, not implemented.
- Normal execution: Perform the requested operation and save the results.

The exact subcommand names are proposed and must be aligned with the repository's existing CLI conventions before implementation.

### 6.3 Undo and recovery

Course checking and model comparison are read-only and need no data rollback. Planned design: `--reference-model` only reads the model file it is given, writes nothing and needs no undo; this is not yet implemented or tested.

Every command records what it creates, so its undo removes exactly that and nothing else (Proposal):

| Command | What it creates | `--dry-run` | Undo |
|---|---|---|---|
| `checker check`, `checker diff` | A `checker.run` row (web and harness runs only); nothing on Moodle | Prints the input and the rules it would run; writes nothing | Nothing to undo for the CLI. A stored run is removed with `checker runs delete <run-id>`, which deletes its row and any upload it kept |
| `checker roles` | A `checker.role_run` row and screenshots in `CHECKER_ARTEFACT_DIR`. The **fixed test accounts** are made once by the setup script (PRD §C2.5), not by this command | Prints the roles, profiles and sites it would test; opens no browser | `checker runs delete <run-id>` removes the row and its screenshots |
| Test-account setup script | The fixed test accounts on each lab Moodle, made through the browser as the lab administrator (B4 has no user-creation function, and Moodle is never changed) | Prints the accounts it would create; creates none | `--remove` deletes only the accounts listed in its own record of created accounts, never any other account. Running it twice creates nothing new |
| `checker integration` | Courses restored on the lab sites, a harness report and artefacts. Each restored course is written to the run record (site, course id, time) when it is created | Prints the stages, sites and courses it would create; restores nothing | `checker integration --undo <run-id>` deletes exactly the courses in that run's record (through the browser, as an administrator), then the artefacts. It never touches the template course or a mentor's course. A course it cannot delete is listed for manual removal |

`checker runs delete` and `checker integration --undo` support `--dry-run` (list what would be removed)
and `--check` (exit `1` if anything recorded is still present). The harness never modifies a mentor's
live course.

### 6.4 Configuration

All configuration must be supplied through environment variables or the supported configuration file. `.env.example` must document every required variable with a safe default or placeholder.

Proposed variables (Proposal; each is added to `.env.example` with a placeholder in the pull request
that first reads it). Names use the `CHECKER_` prefix, so nothing collides with `libs/lti`
(`LTI_*`, `GATEWAY_*`) or `libs/moodle_ws`, which keep their own variables.

| Variable | Purpose | Placeholder in `.env.example` | First used by |
|---|---|---|---|
| `CHECKER_DATABASE_URL` | PostgreSQL connection, schema `checker` (§5) | `postgresql://checker:CHANGE_ME@db:5432/learnops` | FR-C-04, FR-C-09 |
| `CHECKER_UPLOAD_DIR` | Where uploaded `.mbz` files wait until checked; outside any web root (SEC-05) | `/var/lib/learnops/checker/uploads` | FR-C-09 |
| `CHECKER_MAX_UPLOAD_MB` | Size limit of an uploaded `.mbz` or package (SEC-05) | `50` | FR-C-01, FR-C-09 |
| `CHECKER_MAX_UNPACKED_MB`, `CHECKER_MAX_ARCHIVE_ENTRIES` | Zip-bomb limits when a backup is unpacked (§9.2) | `500`, `20000` | FR-C-01 |
| `CHECKER_ARTEFACT_DIR` | Role-test screenshots and harness reports | `/var/lib/learnops/checker/artefacts` | FR-C-06, FR-C-08 |
| `CHECKER_B83_DIR` | Tests only: folder with the `.mbz` files of the `testdata-b8-3-v3` release; unset, those tests are skipped | (unset) | PRD C2.7 |
| `CHECKER_MOODLE53_URL` | The Moodle 5.3 lab site for role tests and the harness. Moodle 5.3 is the only supported version (decision 0017), so there is no second site variable | `https://moodle53.lab.invalid` | FR-C-06, FR-C-08 |
| `CHECKER_TEST_ACCOUNTS_FILE` | Path to the file with the fixed test accounts' usernames and passwords; the file lives outside the repository (C-06) | `/run/secrets/checker_test_accounts.yaml` | FR-C-06 |
| `CHECKER_LAB_CA_FILE` | Only when the lab answers on https with its own certificate authority: the CA file the guide gave out. Outside the repository, never printed (C-06) | (empty) | FR-C-06, FR-C-08 |
| `CHECKER_HARNESS_TIMEOUT_SECONDS` | Limit for one harness stage | `1800` | FR-C-08 |
| `CHECKER_TEMPLATE_MODEL` | **Not used.** The guide decided there is no default (§12 item 21); the checker ignores it | (not listed: there is no default) | — |

**Trust for the lab's CA (FR-C-06).** Python checks the lab's certificate against `CHECKER_LAB_CA_FILE` only. Chromium cannot read a CA
file from a flag, so it is started with `--ignore-certificate-errors-spki-list` for two keys: the CA's and the key of the certificate the
lab sent, which Python has first checked against the file. That accepts any certificate that carries one of those keys, whatever its host
name or dates: a wider trust than Python's, accepted for the lab only, and never set when no file is given. Not for a production site.

**CK-07's reference model is given per run.** As decision 0003 #21 says, a run names it with
`--reference-model <path>`; there is **no default**. Without the option, CK-07's comparison is `not
checked` for that run (risk 11). There is no default through `CHECKER_TEMPLATE_MODEL` (guide, issue #232, §12 item 21; §12 item 21). Secrets stay outside version control: the test-account
passwords are in the file that `CHECKER_TEST_ACCOUNTS_FILE` names, never in `.env.example`.

### 6.5 Role expectations (FR-C-07) (Proposal, review A10; §12 item 31)

Role expectations are data: one YAML file per course says what each role must see and must **not** see (PRD FR-C-07). The file is untrusted input (§9.2): it is read with `safe_load` only, checked against a schema, and an unknown key or a wrong type is refused with the file and the field named (§10).

```yaml
schema: learnops.role-expectations/v1
course: sample-course          # the course shortname the file belongs to
expectations:
  - role: learner              # visitor | non_member | learner | mentor | administrator (PRD A5)
    screens: [phone, laptop, half-screen]   # optional; default: all three profiles (UI-02)
    must_see: ["Week 1 guide", "Week 1 task"]
    must_not_see: ["Grade settings", "Backup"]
  - role: visitor
    must_see: ["Log in"]
    must_not_see: ["Week 1 task"]
```

- Every role has at least one `must_not_see` entry: negative checks are mandatory (PRD FR-C-07, C2.7).
- Every role also has at least one `must_see` entry, and both kinds are needed on all three screen
  profiles: a page that failed to load must not pass because nothing forbidden is on it.
- An entry is the visible text or accessible name of an element; how it is matched is decided with the Playwright runner.
- **Schema location (Proposal):** `modules/checker/schemas/role-expectations.v1.schema.json`, in the module and not in `contracts/`, because only Module 2 reads the file. If another module ever needs it, it becomes a contract through `/contract-change`.

## 7. Key decisions and alternatives

| Decision | Alternatives considered | Why this one | Record |
|---|---|---|---|
| Use B2 as the internal course representation | Validate every input format separately | A shared model allows the same rules to apply to packages and Moodle backups | Create a decision record before implementation |
| Keep validation rules in a catalogue | Embed checks throughout parsing code | A catalogue makes rule IDs, severity, messages and fixes consistent and testable | Create a decision record before implementation |
| Use Playwright for role tests | Manual testing or a different browser automation tool | The PRD explicitly requires Playwright and repeatable browser tests | Create a decision record before implementation |
| Express role expectations as YAML | Hard-code role expectations in test functions | YAML keeps expected permissions separate from test execution and supports per-course configuration | Create a decision record before implementation |
| Produce one consolidated harness report | Separate unrelated reports for each stage | One report supports the required end-to-end acceptance check | Create a decision record before implementation |
| Keep web requests separate from long-running test execution | Run all testing synchronously in the web request | Separating heavy work prevents long-running tests from blocking the web interface | Create a decision record before implementation |

The decision records should be added under `docs/decisions/` using the repository's expected numbering and naming convention. Do not create arbitrary record numbers without checking existing records.

## 8. Libraries and licences

Proposed pins. Versions and licences were read from PyPI on 2026-11-20 and re-read from the PyPI JSON
API on 2026-11-27 (see "Re-check" below). Each line goes into the root
`requirements.txt` (runtime) or `requirements-dev.txt` (tests) in the pull request that first uses it,
with its licence as a comment (root `CLAUDE.md` rule 10). Where the repository already pins a package,
the same pin is used.

| Library | Pinned version | Licence (PyPI) | Why needed | Alternative |
|---|---|---|---|---|
| Python | 3.12 (PRD §A10) | PSF-2.0 | Runtime, `zipfile`, `json`, `argparse` | Not applicable |
| `defusedxml` | 0.7.1 | PSF-2.0 | Parse Moodle backup XML from an **untrusted** `.mbz` without entity-expansion or external-entity attacks (§9.2); wraps the standard library parser | The standard library alone is not safe for untrusted XML |
| `PyYAML` | 6.0.3 (already pinned in `requirements-dev.txt`) | MIT | Read role-expectation YAML (FR-C-07) and course packages (B1) with `safe_load` only | JSON expectations |
| `jsonschema` | 4.26.0 (already pinned) | MIT | Validate the B2 model and B1 packages against their schemas (B.0 rule 4) | None needed |
| `playwright` | 1.65.2 | Apache-2.0 | Browser automation for role tests (FR-C-06, PRD §A10) | None: the PRD fixes Playwright |
| `pytest-playwright` | 0.10.0 | Apache-2.0 | Runs Playwright role tests under pytest with fixtures per screen profile | Plain Playwright API calls from pytest |
| `pytest` | 9.1.1 (already pinned) | MIT | Unit, contract, dataset and harness tests | None needed |
| FastAPI and its server | **Not in the root requirements files; pinned for the video demo only.** Neither `requirements.txt` nor `requirements-dev.txt` lists FastAPI on `main` (checked 2026-11-28), but `requirements-video-demo.txt` pins `fastapi==0.163.2` (MIT; the newest release that accepts the Starlette version chosen there). #136, which proposed `fastapi==0.116.1`, is closed, so that number is stale. The first pull request that imports FastAPI in the root requirements (the LTI gateway or FR-C-09) adds one pin, with its licence as a comment, and follows the `0.163.2` pin unless it says why not (one pinned version per package, root `CLAUDE.md` section 2, rule 10) | MIT (FastAPI, PyPI) | Mentor web interface (FR-C-09) | None: the PRD fixes FastAPI |

**Re-check, 2026-11-27, read again on 2026-11-28 with the same versions (source: `https://pypi.org/pypi/<package>/json`, read once; no vulnerability scan
was run, CI's `pip-audit` does that when a package is added, SEC-08).** `playwright` 1.65.2 is the latest
release (uploaded 2026-11-14, Apache-2.0); `pytest-playwright` 0.10.0 is the latest (2026-10-08,
Apache-2.0); `defusedxml` 0.7.1 is the latest (PSF-2.0); `PyYAML` 6.0.3 stays as pinned (6.0.4 exists
and is not adopted here: the pin follows `docs/design/studio.md`). FastAPI's latest is 0.165.0 (MIT, uploaded 2026-11-18); the demo pin is 0.163.2 (table above) and no new FastAPI pin is proposed here. None of Playwright, pytest-playwright, `defusedxml` or FastAPI is declared in the root requirements files yet. `PyYAML` is only in `requirements-dev.txt`; the role-expectation loader
(FR-C-07) reads YAML at run time, so its pull request must also add it to `requirements.txt`, with the
two pins changed together. No LTI dependency is added or changed by this document.

**The CK-08 fixture maker is not the checker's parser.** `testdata/b8-3-planted-errors/make_ck08_fixture.py`
(PR #262) is a trusted, offline test-data tool: a person runs it once on a copy of the approved B8.1 +
B8.2 backup, and it is never part of the checker or a web request. It uses the standard-library XML
parser and, so that this choice stays safe, refuses any XML that contains a DOCTYPE or ENTITY
declaration, refuses unsafe archive paths, links and duplicate or oversized entries, and refuses to overwrite an existing output or report file and removes a partial output if writing fails (PR #262, merged 28 November 2026). This is **not** a pattern for ingesting an uploaded `.mbz`: the checker reads
untrusted backups with `defusedxml` and the limits of §9.2, as the table above says.

All licences are allowed by PRD C-11 (MIT, BSD, Apache-2.0, PSF-2.0). Playwright downloads browser
binaries at install time; they are not Python packages and are not committed. Re-check each version for
known vulnerabilities when it is added (SEC-08).

## 9. Security and privacy

### 9.1 Applicable security requirements

| Requirement | Application to the Course Checker |
|---|---|
| SEC-01 | Validate LTI launches fully, including signature, issuer, audience, nonce, expiry and deployment ID, and **refuse a Learner launch** (EXT-07; module rule 7). This module owns B3 and `libs/lti` (module `CLAUDE.md`); the checker's web interface uses that shared gateway and never validates a launch itself. The LTI library choice is settled: [ADR 0001 §0](../decisions/0001-lti-library.md) records the guide's outcome on [issue #146](https://github.com/narenccode/learnops/issues/146) (20 November 2026). Stage 1 is approved as option A (PyJWT-based validation in `libs/lti/launch.py`, no LTI-specific library; PyLTI1p3Next stays as the fallback), and Stage 2 is accepted as implemented, subject to an independent review of `launch.py` and the four-role lab check on Moodle 5.3. The implementation is **not** approved until that review and the lab check are recorded. This design does not reopen the library choice (§12 item 23). |
| SEC-02 | Authorise every web request using the authenticated role and course context. Mentors may only access permitted course data; administrator capabilities follow the PRD. |
| SEC-03 | Use only the approved Moodle web-service functions. Store service-account credentials in environment configuration, never in source code or logs. |
| SEC-04 | The checker does not execute learner-submitted code as part of normal course validation. If the integration harness invokes grading tests, the grading module remains responsible for its required isolated sandbox. |
| SEC-05 | Validate uploaded backup size and file content, not only the extension. Reject unsupported or malformed inputs and store uploads outside the public web root until processed. |
| SEC-06 | Use only the approved synthetic test data in the lab. Do not collect unnecessary personal data. |
| SEC-07 | The Course Checker does not require an AI provider for its core validation or role testing. If future functionality sends data to a hosted AI provider, document the provider and data in `docs/data-map.md` first. |
| SEC-08 | Scan dependencies in CI and address known critical vulnerabilities before release. |
| SEC-09 | Protect state-changing web requests against CSRF and use secure, same-site cookies for LTI sessions. |

### 9.2 Untrusted input

Course packages, `.mbz` files, XML elements and YAML role expectations are untrusted inputs.

The checker must:

- Validate required structure and supported activity types.
- Reject malformed or unsupported input with a clear error.
- Avoid extracting archive contents to unsafe paths.
- Apply input-size limits and timeouts where appropriate.
- Avoid executing content embedded in uploaded files.
- Never silently skip an activity type that cannot be checked; report it as not checked.
- Avoid logging credentials, raw file contents or unnecessary personal information.

### 9.3 Logging and audit

Write structured logs to standard output. Include the available request ID, LTI subject, course context and action, without secrets or file contents.

Any state-changing operation must record the appropriate audit entry according to OPS-06. Read-only checking should not create unnecessary audit events beyond the agreed run records and operational logs.

## 10. Error handling

| Scenario | Expected behaviour | Recovery |
|---|---|---|
| Malformed or unparseable `.mbz` | Show a clear error naming the file and element when available | Correct the input and rerun |
| Invalid course package | Report the validation failure and affected field or item | Correct the package and rerun |
| Unknown activity type | Report the activity as not checked; never silently skip it | Add supported parsing or document the limitation |
| Invalid availability or completion rule | Report the relevant rule and affected item | Correct the course configuration |
| Validation finding | Include rule ID, severity, message and suggested fix | Mentor fixes the course manually |
| Moodle 5.3 lab site unavailable | Mark the affected integration stage as failed | Restore service and rerun |
| Browser step fails | Retry once automatically; if it still fails, mark the test failed and capture a screenshot | Inspect the screenshot and rerun |
| Invalid role-expectation YAML | Show a configuration error with the affected file or field | Correct the YAML and rerun |
| CLI configuration missing or invalid | Return exit code `2` and a clear message | Correct the configuration |
| Course findings exist | Complete report generation and return exit code `1` when at least one error finding exists, in every `check` run (§6.2); a rule reported `not checked` alone does not change it | Review findings and fix the course |
| Internal execution error | Return exit code `2`, log diagnostic context without secrets and mark the run failed | Investigate and rerun |

If Moodle is unavailable, the checker may still perform offline parsing and validation when the input is available, but browser-based role tests and restoration checks must be marked as blocked or failed. They must not be reported as successful.

The checker does not automatically repair a course or modify its live configuration.

## 11. Test plan

| Level | What is tested | Test data | Requirement IDs |
|---|---|---|---|
| Unit | Course-model parsing, availability evaluation, completion rules, each CK rule (one test per rule with the §3.4 example, plus a passing case), model comparison and report formatting | Small synthetic B2 fixtures, including valid courses and individual planted errors | FR-C-01–FR-C-05 |
| Unit (rules that fire together) | An item made unreachable by a CK-04, CK-05 or CK-13 finding (or by CK-02, decided by the guide, §12 item 24) is listed "explained by CK-0x" and is not a CK-01 finding; CK-01 still fires when no other rule explains the item (§3.4, §12 item 13). The B8.3 data already holds both cases: `test_ck_01_is_not_a_separate_finding_when_another_rule_explains_the_item` and `test_ck_01_fires_on_its_own_when_nothing_explains_the_item` (#201) | B2 fixtures; B8.3 `expected-findings.yaml` | FR-C-02, FR-C-03 |
| Dataset | The checker finds every planted error of B8.3 with the expected rule (§11.3) and nothing on B8.2 | B8.2, B8.3 | FR-C-03, C2.7 |
| Contract | B1 package parsing, B2 model validation, B3 launch handling, B4 course-lookup usage (no `idnumber` expected from B4) and B6/B7 fields relevant to CK-12/CK-11 | Valid and invalid contract examples from the repository | FR-C-01, FR-C-03, FR-C-05, FR-C-09 |
| Integration (harness) | Sample build, check, restoration on a fresh Moodle 5.3 site, role tests and available module smoke tests | Approved B8 sample courses and lab Moodle environments | FR-C-08 |
| End-to-end | Mentor launches checker, submits a supported input, receives a report and can inspect findings; role matrix is generated | Synthetic course data and fixed lab accounts | FR-C-04, FR-C-06, FR-C-07, FR-C-09 |

### 11.1 Acceptance criteria

The test suite must demonstrate the following PRD §C2.7 criteria:

1. Detect **100% of the planted errors in B8.3**, with no false errors on B8.2.
2. Pass role tests for **5 roles × 3 screen profiles**, with at least one negative check per role, on Moodle 5.3. PRD C2.7 used to word this criterion "5 roles × 3 profiles × 2 Moodle versions", which contradicted PRD C-03, FR-C-06 and [decision 0017](../decisions/0017-moodle-5-3-only.md) (Moodle 5.3 only). The guide ordered the correction ([issue #112, comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371), item 10: "Moodle 5.3 only", and the same change here); it was made in pull request #259, merged on 28 November 2026, and PRD C2.7 now reads "5 roles × 3 profiles on Moodle 5.3". This design states Moodle 5.3 only, follows C-03, FR-C-06 and decision 0017, and does not change the PRD (§12 item 26).
3. Run the integration harness end to end from a clean state with one command and produce one report.

The role-test matrix must cover visitor, signed-in non-member, learner, mentor and administrator on all three screen profiles and Moodle 5.3, the only supported version (decision 0017). The three profiles (PRD UI-02; module rule 3) are: **phone** 375×812; **laptop** 1366×768 at 100 %, 125 % and 150 % zoom; **half-screen** 683×768. Every role has at least one negative check (something it must not see or do).

### 11.2 Metrics

- **Detection rate:** Number of planted errors correctly detected divided by the total number of planted errors in B8.3.
- **False-positive rate:** Number of false findings on B8.2 divided by the total number of checks evaluated on the valid sample.
- **Role-test pass rate:** Passing required role/profile/version checks divided by total required checks.
- **Harness runtime:** Elapsed time from the start of a clean integration run until the consolidated report is produced.

Store test results and reports as CI artefacts where appropriate. Use synthetic data only. Record the environment and tool versions so results can be reproduced.

### 11.3 B8.3 planted-error mapping (design-owner confirmed)

**Status — design-owner confirmed, 26 November 2026.** Shraddha (@shraddha0103), as design owner, reviewed and approved all 14 planted-error variant-to-rule mappings in this section. The approval is recorded in [PR #148](https://github.com/narenccode/learnops/pull/148#issuecomment-7194780768). The expected-findings mapping is therefore confirmed; this does not approve the entire checker design, which is `Approved` by the guide's decision of 1 December 2026, with section 12 items 28 to 32 still open (see section 14), and does not mean the checker is implemented or that the 100 % detection target has been achieved. CK-12 remains unassertable until the shared media extractor is integrated and tested.

PRD C2.7 asks the checker to find 100 % of the planted errors in B8.3 with no false error on B8.2. This
table is the **target mapping** from each CK rule to the planted error that tests it. It is not the
dataset. The dataset is B8.3 (PRD §B8: owner Student 2), started in #118 with four package variants;
the mapping is coordinated with Nagashree, who is preparing the dataset files. Each variant changes one thing from its applicable baseline: B8.2 for all variants except CK-07 and the proposed CK-08 case, which use the merged course with the B8.1 template. **B8.2 itself is never changed:** it stays the clean
baseline with zero findings.

| Rule | Planted error | Where it is planted | Input kind | Expected finding | Severity | Testable on its own? |
|---|---|---|---|---|---|---|
| CK-01 | Week 3 guide Page opens only before 1 January 2020 (a past date condition) | `.mbz`: the activity's availability. A package can only express `unlock.start_date`, which opens a section, never closes it | `.mbz` | CK-01 on the week 3 guide. No other rule explains it, so CK-01 is its own finding (§12 item 13) | error | Yes |
| CK-02 | Week 1 guide Page given the completion rule "submit" | Package: `course.yaml`, the week 1 guide Page gets `completion: submit` (the B1 schema allows `completion` on any activity type and requires it only on assignments) | Package | CK-02 on the week 1 guide | error | Yes, if nothing waits on that Page |
| CK-03 | `total_points` declared as 120; the graded tasks still add up to 100 | Package: `course.yaml` → `course.total_points` | Package | CK-03 (target 120, sum 100) | error | Yes: changing the target, not a task's points, avoids a CK-09 finding |
| CK-04 | Week 3 unlock waits for an activity that is not in the course | `.mbz`: the section's availability names a removed `cm`. In a package, the B1 validator already rejects an unknown `unlock.after` in full mode | `.mbz` | CK-04 on week 3. Week 3 is listed "explained by CK-04", not as a CK-01 finding (§12 item 13) | error | Yes |
| CK-05 | Week 2 waits for the week 3 task, and week 3 waits for the week 2 task | `.mbz`: change only Week 2's section availability from waiting for `wk-01-task` to waiting for `wk-03-task`; Week 3 already waits for `wk-02-task` in the B8.2 baseline. A package rejects a later reference (decision 0003 #23) | `.mbz` | CK-05 on weeks 2 and 3. Both are listed "explained by CK-05", not as CK-01 findings (§12 item 13) | error | Yes |
| CK-06 | Two activities share `wk-01-task`, and one activity has the idnumber `Week 1 Task` | `.mbz`: the activities' ID number fields (two variants, one change each) | `.mbz` (lab) | CK-06 on the two activities; CK-06 on `Week 1 Task` | error | Yes. The package variant `duplicate-id` (#118) is **not** a CK-06 case: it fails B1 and gives `duplicate_idnumber` (B1.2 rule 6) with every CK rule `not checked` (§3.4 boundary) |
| CK-07 | The Final project's points changed from 100 to 80 after the merge | `.mbz` of a merged course, checked with `--reference-model` (B8.1 model) | `.mbz` + reference model (lab) | CK-07: `final-project` changed, `max_grade` 100 → 80 | error | Yes. A package using `final-project` is rejected by B1 (#118 `protected-id`, `schema_not`): that is a B1 error, not CK-07 |
| CK-08 | **Scripted edit approved in principle by the guide (point 4 on issue #232, comment 7176861868); built on 30 November 2026, synthetic, in the release `testdata-b8-3-v3` (rebuilt from the v3 baseline on 18 December 2026; the checker reports exactly one error on it, CK-08):** one course-completion criterion is changed to a `cmid` absent from the merged course model; `idnumber` remains absent and no activity is deleted | A `.mbz`-level XML edit to the completion criterion of the merged course (B8.1 template with B8.2). This is not a normal Moodle setting change; it is an explicit backup-edit exception, made by the scripted, repeatable `make_ck08_fixture.py` (merged in #262), kept in `testdata` with its SHA-256 before and after in a `.report.json` published beside the file, and labelled synthetic. The editor checked by hand, by idnumber, that `final-project` and `course-feedback` are identical to B8.1 apart from the criterion's id, so CK-07 has nothing to report on it. By the §3.4 boundary it does not fire CK-07: the criterion does not resolve in the current model, so it is CK-08's alone and `also_expected` stays `[]` | `.mbz` (lab) | CK-08 on the course completion criteria | error | Built (30 Nov 2026); that CK-07 does not also fire is shown only when the checker runs (Release 1) |
| CK-09 | Week 2 task's marking table rows add up to 20; the task is worth 25 | Package: `weeks/02-task.md`, one marking-table row | Package | CK-09 on `wk-02-task` | error | Yes: the B1 validator lists the marking table as not checked, so only CK-09 fires |
| CK-10 | Week 1 task with marking workflow off | `.mbz`: assignment grade settings | `.mbz` (lab) | CK-10 on `wk-01-task` | error | Yes |
| CK-11 | A week 1 practice H5P activity with a grade of 10 | `.mbz`: the H5P activity's grade. In a package, `graded: true` on an `h5p` item is rejected by the B1 schema (`graded` must be `false`, PRD B7): that is a B1 error, not CK-11 | `.mbz` (lab) | CK-11 on the practice item | error | Yes |
| CK-12 | Week 1 guide refers to an image by `https://example.invalid/diagram.png` | Package: `weeks/01-guide.md` body; the shared extractor in the FR-C-01 builder fills `media_refs` from it (scope decided, §12 item 19; the extractor is not implemented) | Package | CK-12 on the week 1 guide | error | Yes, once the builder's shared extractor exists (§12 item 19) |
| CK-13 | The week 1 task, which unlocks week 2, has completion tracking off | `.mbz`: the task's completion tracking. A package cannot say it: the B1 schema requires `completion: submit` on every assignment | `.mbz` (lab) | CK-13 on `wk-01-task`. Week 2 is listed "explained by CK-13", not as a CK-01 finding (§12 item 13) | error | Yes |

**The four variants already in #118** test the B1 step, not CK rules. Under the §3.4 boundary each gives
exactly one B1 error and every CK rule `not checked`, exit code `1`:

| #118 variant | Expected result (deterministic) |
|---|---|
| `missing-body` | `body_file_missing` (B1.1) |
| `invalid-mode` | `schema_enum` (B1.1) |
| `duplicate-id` | `duplicate_idnumber` (B1.2 rule 6) |
| `protected-id` | `schema_not` (B1.1; the B1.4 protected idnumber) |

They stay useful as checks that an invalid package is refused with a clear message (C2.8), and they are
the expected results of `answer.yaml`. The guide confirmed this boundary (§12 item 17), so the four
variants keep these expected results.

**What can be built without the lab:** the package variants (CK-02, CK-03, CK-09, CK-12). The `.mbz`
variants (CK-01, 04, 05, 06, 07, 08, 10, 11, 13) need a lab session: these are **9 CK rule categories**
represented by **10 separate variants**, because CK-06 has two independent cases (duplicate and invalid
`idnumber`). Each variant is based on a course restored from B8.2 with one setting changed, then backed up with
user data off, except CK-07 and the proposed CK-08 case, which use the merged course with the B8.1
template. CK-08 would require a manual edit to the `.mbz` completion-criterion XML rather than a
Moodle setting; the guide approved a scripted, repeatable edit in principle (issue #232, comment 7176861868, point 4), subject to confirming that the changed criterion does not also fire CK-07. The fixture has not been created or verified. PRD C-03 now requires **Moodle 5.3 only**. [Decision 0017](../decisions/0017-moodle-5-3-only.md)
supersedes earlier references to Moodle 4.5 throughout LearnOps. Decision 0014 records the earlier
B8.3 variant-specific restriction.

## 12. Risks and open questions

**Numbering.** "Point N" (1 to 6) means the numbered decisions in the guide's comment on issue #232 ([comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868)). "Item N" or "§12 item N" means the numbered rows of the table below. The guide's comment also lists some §12 items (15, 18, 21, 23) as already settled, with their sources.

| # | Risk or question | Needs the lab? | Plan or owner |
|---|---|---|---|
| 1 | Moodle backup XML may differ between Moodle 5.3 point releases (Moodle 5.3 is the only supported version, decision 0017; 4.5 is not pursued) | Yes | Test real 5.3 backups, including the published B8.1 backup (decision 0003, section 4); document any format differences |
| 2 | Availability and completion rules may be more complex than the initial evaluator supports | Yes | Build unit fixtures for supported rules and explicitly report unsupported cases |
| 3 | The rule engine may produce false positives on valid courses | Yes | Use B8.2 as the clean baseline and B8.3 as the planted-error test set |
| 4 | Fixed test accounts or lab Moodle services may be unavailable | Yes | Provide a documented setup script and clear failed/blocked test reporting |
| 5 | Browser tests may be flaky across screen profiles | Yes | Use stable selectors, fixed fixtures, one retry and failure screenshots |
| 6 | A role expectation may be incomplete or incorrect | Yes | Review YAML expectations against PRD §A5 and require negative tests |
| 7 | Integration with M1, M3 or M4 may change as later releases arrive | Yes | Keep contract usage explicit and extend the harness as each module becomes available |
| 8 | Uploaded backups may be malformed or contain unsafe archive paths | No for basic unit tests; yes for lab validation | Validate inputs and test archive handling with synthetic malformed fixtures |
| 9 | The exact CLI subcommands, API routes and environment variables have not yet been confirmed against existing repository conventions | No | Inspect repository configuration before implementation and document final interfaces |
| 10 | Exact library versions and licence compatibility remain to be verified | No | Pin dependencies and run the project's dependency and licence checks before release |
| 11 | CK-07 needs a reference for the template course. Decided by the guide (decision 0003 #21), not yet implemented: the reference is the B2 course model of the B8.1 template, built from its `.mbz` backup by the checker's own builder, and it is supplied per run with `--reference-model <path>` on the check command. If it is absent, CK-07 reports `not checked` for that run, not a fault, and says the protected items were not compared. It is compared field by field, the same way as FR-C-05, and cannot show changes to body text or attached files, which B2 does not hold | Yes | Implement the option and the comparison with CK-07; the B8.1 README then names the model file that the lab run uses |
| 12 | **Severity of each rule.** §3.4 proposes `error` for all thirteen, because each enforces a PRD rule. Does the guide want any rule as a warning? | No | **Decided** ([guide, issue #112, 2026-11-23](https://github.com/narenccode/learnops/issues/112#issuecomment-7095842207)): all thirteen rules are `error`; a rule found too strict in use changes through this design, not in code (§3.4) |
| 13 | **Rules that fire together.** When an item is unreachable because of a CK-04, CK-05 or CK-13 finding, is CK-01 also reported for it, or suppressed as already explained? The B8.3 expected findings (§11.3) depend on the answer | No | **Decided** ([guide, issue #112, 2026-11-23](https://github.com/narenccode/learnops/issues/112#issuecomment-7095842207)): report the root cause once. The item is listed as unreachable "explained by CK-0x" and is not a separate CK-01 finding; CK-01 still fires when nothing else explains the item (§3.4, §3.5, §3.6, §11, §11.3; B8.3 data in #201) The guide's answer names CK-04, CK-05 and CK-13; adding CK-02 was decided by the guide on 29 November 2026, see item 24 |
| 14 | **Activities without an `idnumber`** in a hand-made `.mbz` (`idnumber: null`). Is that a CK-06 finding ("invalid"), or allowed for items LearnOps did not generate? PRD A9 identifies activities by `idnumber` | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 5 (§12 item 14)): a null activity `idnumber` is not a CK-06 finding. CK-06 judges only `idnumber` values that are present |
| 15 | **CK-09 "valid marking table".** B2 holds only `present` and `points_total` (decision 15). Are the B1.3 table rules (markers, columns, the C3.5 check names, as in the check-cell vectors of #110) part of CK-09 for a package, and how much of them for an `.mbz`? | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), already settled, listed in that comment under "Already settled": #67 point 4 and `contracts/course-model.v1.schema.json` (§12 item 15)): one shared B1.3 parser serves the package and the `.mbz`. `points_total` is null when no table exists or parsing fails. For `.mbz` the table is the HTML table marked `data-marking-table="v1"` |
| 16 | **CK-10 on package models.** `marking_workflow` is null for a package (decision 0003, unconfirmed item). Should the builder set it from B1.2 rule 4 ("Assignments use marking workflow"), or is CK-10 `not checked` for packages? | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 5 (§12 item 16)): for package models `marking_workflow` stays `null`; CK-10 reports it as `not checked` |
| 17 | **Packages that fail B1.** The design proposes (§3.4 boundary): stop with the B1 validator's errors, build no model, list every CK rule as `not checked`. The alternative is to build a partial model and run the CK rules. The proposal keeps the B8.3 results deterministic (§11.3) | No | **Decided** ([guide, issue #112, 2026-11-23](https://github.com/narenccode/learnops/issues/112#issuecomment-7095842207)): the proposal is confirmed; exit code `1`; the four #118 variants keep their expected results |
| 18 | **Grade conditions in availability.** The path simulation (§3.5) has no grades; items behind a grade condition are `not checked` in this proposal | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), already settled: #67 point 3 together with guide point 3 (§12 item 18)): grade-based availability conditions are reported `not checked` |
| 19 | **JSON report field names** (§3.6) and whether Course Studio (FR-S-03) reads the checker's JSON, which would make it a shared interface. The CK-12 `media_refs` scope part of this item is decided by the guide ([issue #232](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 6): embedded Markdown images and the listed HTML media elements are in scope; `data:` URIs are not flagged; ordinary links, PDF links and `iframe` embeds are not checked in v1; one shared extractor in the FR-C-01 builder is reused by Course Studio rather than a second parser. Akshita confirmed this scope as the affected M1 owner on the same issue. The shared test vectors are in `contracts/test-vectors/media-refs.v1.json` | No | **JSON report field names: decided by the guide on 29 November 2026** ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 2). Studio validates with the shared rule library (PRD FR-S-03), not with the report; the JSON report stays the checker's own output (FR-C-04), not a shared interface, so no new contract is created. The field names are the checker's own and are accepted as written. **CK-12 scope: decided (guide, issue #232 point 6).** The B2 `/contract-change` and the vectors are reviewed on the pull request, where Akshita's formal approval is given. The listing interpretation (relative paths, `@@PLUGINFILE@@` and `data:` references are listed) is Akshita's, as in §3.4a. The extractor is not implemented (FR-C-01, Release 1). Other URI schemes: flag all except `data:` ([guide, issue #112, 5 December 2026](https://github.com/narenccode/learnops/issues/112#issuecomment-7439377092)), contract change still to be made |
| 20 | **`not checked` and the exit code.** Does a `not checked` count against "0 errors" (C2.7, M1's build gate)? Same open question as decision 0003 ("cannot judge" versus "not checked") | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), point 3 (§12 item 20)): one state, named `not checked`. The exit code follows error findings only (OPS-05). Reports always show both the error count and the not-checked count. A run with unchecked rules is never described as clean (also settles decision 0003, "cannot judge" versus "not checked") |
| 21 | **Default reference model.** Should `CHECKER_TEMPLATE_MODEL` (§6.4) supply a default for `--reference-model`, or must every run name it (decision 0003 #21 says "per run")? | No | **Decided** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), already settled: decision 0003 #21 (§12 item 21)): the reference model is given per run with `--reference-model <path>`; there is no environment-variable default |
| 22 | **B8.3 `.mbz` variants on 4.5 and 5.3** (§11.3; historical question, superseded by decision 0017: Moodle 5.3 only). Built on both (C-03), or 5.3 only with a recorded exception like B8.1 and B8.2? | Yes | **Decided** ([guide, issue #112, 2026-11-23](https://github.com/narenccode/learnops/issues/112#issuecomment-7095842207)): 5.3 only for Release 0, a new narrow exception ending at the Release 1 restore and role-test matrix; recorded in [decision 0014](../decisions/0014-b8-3-mbz-variants-moodle-5-3.md) |
| 23 | **`libs/lti` before approval.** The design said decision record 0001 was still Proposed and that `libs/lti` waited for stage 2 | No | **Decided and settled** ([guide, issue #232, comment 7176861868](https://github.com/narenccode/learnops/issues/232#issuecomment-7176861868), "already settled"): [ADR 0001 §0](../decisions/0001-lti-library.md) and [issue #146](https://github.com/narenccode/learnops/issues/146): Stage 1 approved as option A (PyJWT, no LTI-specific library), Stage 2 accepted as implemented subject to review. Shared library work is allowed in Release 0 (CLAUDE.md §6a.2 and §7.7); it ships in the first release that uses it. The independent `launch.py` review gates the merge of the launch-validation pull request, and the four-role 5.3 check comes before the first release that uses `libs/lti`; neither blocks Release 0 (same comment, point 2). This design does not reopen the choice. |
| 24 | **CK-02 as an explaining rule** (review finding 2). An item that waits for an activity whose completion rule can never be met would get both CK-01 and a CK-02 finding on the activity it waits for. The guide's item 13 answer names CK-04, CK-05 and CK-13 only | No | **Decided by the guide on 29 November 2026** ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 2): yes, CK-02 explains a waiting item. It follows his rule for item 13: the cause is reported once, and an item waiting on an activity whose completion can never be met is listed "explained by CK-02". §3.4, §3.5, §3.6, §11 and `expected-findings.yaml` carry it. No detection rule changes and no B8.3 variant is affected |
| 25 | **CK-07 and CK-08 boundary** (review finding 3). CK-07 judges identity and configuration of protected items; CK-08 judges criterion references that are present but unresolved; no `cmid` is compared between two models | No | **Accepted by the guide as the design states it on 29 November 2026** ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 2): an unresolved criterion goes to CK-08 and is never also a CK-07 finding, and deleting a protected activity gives a CK-07 "missing" finding and a separate CK-08 finding (different problems, different fixes). The records it rests on: decision 0003 #4 (a `cmid` has meaning only inside its own model and is never compared between models; `idnumber` is the stable identity), #9 and #21 (CK-07 compares protected items field by field against a reference model of the template, supplied per run, with no fingerprints), and #18 with §4 item 3 (the criterion shape `{type, cmid, idnumber}` for a course-completion criterion that refers to an activity; the badge criteria of the published 5.3 B8.1 backup refer to the course and carry `type` only, with `cmid` and `idnumber` null). The schema's `criterion` description says CK-08 reports a criterion that refers to a missing item. **Not settled by those records alone:** (a) that an unresolved criterion is left to CK-08 and never also reported by CK-07 (the design's reading of #4 and the schema text); (b) that deleting a protected activity gives a CK-07 *missing* finding and a separate CK-08 finding; (c) how a reference criterion is paired with a current one; (d) whether a criterion whose `cmid` and `idnumber` name two different activities is a finding; (e) badge criteria that refer to an activity (none verified). (a) and (b) are accepted by the guide (29 November 2026); (c) to (e) are settled when CK-07, CK-08 and FR-C-05 are built (the guide, same comment) |
| 26 | **PRD C2.7, second bullet** says "5 roles × 3 profiles × 2 Moodle versions", but PRD C-03 and FR-C-06 say Moodle 5.3 only, and decision 0017 supersedes 4.5 | No | **Decided by the guide on 27 November** ([issue #112, comment 7221502371](https://github.com/narenccode/learnops/issues/112#issuecomment-7221502371), item 10: correct the bullet to Moodle 5.3 only, in a small PRD pull request, and make the same change in this design; he approves the PRD text). **The PRD edit was made in pull request #259, merged on 28 November 2026; this design does not change the PRD.** PRD C2.7 now reads: "Role tests: 5 roles × 3 profiles on Moodle 5.3, all passing on the restored sample course; at least one negative check per role." The same discrepancy was raised for the guide on [issue #112, comment 7212885598](https://github.com/narenccode/learnops/issues/112#issuecomment-7212885598) (27 November, item 10, from the review of this design) |
| 27 | **CK-03 with decimals** (review A1). Moodle returns grades with five decimal places | No | **Decided by the guide on 29 November 2026** ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 2): exact decimal comparison (`Decimal`), no tolerance (§3.2); it matches contract B4 rule R9 and Harshitha's recommendation. Recorded in decision 0003 section 3 |
| 28 | **Run date** (review A2). A date condition can change with the day the checker runs | No | **Proposal:** record `run_date` in every report and accept `checker check --as-of <date>` (§3.5, §6.2). Field names follow item 19 |
| 29 | **The `e` value of a completion condition, and hidden items** (review A3, A4) | Yes, for `e` | **Proposal** (§3.5): `e` = 1 as completed, `e` = 0 true until completed, `e` = 2 or 3 `unknown`, any other value `unknown`; dependants of a hidden item `unknown`, an activity in a hidden section inherits its state. The `e` values are checked on the Moodle 5.3 lab before the evaluator is built. **Seen on the Moodle 5.3 lab** ([decision 0022](../decisions/0022-b8-3-lab-results-moodle-5-3.md), 30 November 2026): complete `1`, incomplete `0`, complete and passed `2`, complete and failed `3`. How each is evaluated stays a Proposal |
| 30 | **Model comparison** (review A9, FR-C-05) | No | **Proposal** (§3.7): sections matched by `number` and activities by `idnumber` (decision 0003 #14), ignore ids, timestamps and `source`, JSON output, exit `1` on any difference. Student 1 confirms it serves the reverse-import test |
| 31 | **Role-expectations YAML** (review A10, FR-C-07) | No | **Proposal** (§6.5): the shape and the module-private schema location |
| 32 | **Package handoff and the web reference model** (review A11, FR-C-09) | No | **Proposal** (§6.1): the mentor uploads the package; retrieval from shared storage or a Studio call needs an interface that does not exist. Student 1 and the guide decide; how the web interface gets a reference model for CK-07 is open. **The guide (29 November 2026) keeps both parts open:** the package handoff waits for Akshita's answer on #274; the CK-07 reference model for the web interface is settled with Akshita before FR-C-09 is built, not a Release 0 question |
| 33 | **CK-10 applies only to graded assignments** (guide, issue #256) | No | **Decided** (guide, [issue #256, comment 7283924722](https://github.com/narenccode/learnops/issues/256#issuecomment-7283924722), 30 November 2026): "graded" means the assignment's grade type is Point or Scale (in a backup `grade` above 0 or below 0; a grade item of type value or scale). A text-type grade item, which Moodle creates for an assignment set to None, does not make it graded, so the B8.1 template's `tpl-sample-task` (grade None, read in the merged v2 backup) gets no CK-10 finding. **How CK-03 and CK-11 treat a text-type item:** both read only the model's `grade_item`; CK-03 sums `grade_item.max_grade` over activities whose `grade_item` is not null (§3.2), CK-11 fires on a non-null `grade_item` of an `h5p` activity. So the rule is on the **model builder**: for an assignment whose grade is None (a text-type item) it writes `grade_item: null`, not a `grade_item` with Moodle's default `max_grade` of 100. If a builder wrote the text-type item as a graded item, CK-03 would count its 100 points (the merged B8.2 + B8.1 baseline would sum to 300 against its target of 200) and CK-10 would apply to it; that would be a builder defect, not a reason to change CK-03 (the guide: do not change CK-03 in the same pull request). This reading is written into the B2 `grade_item` description and PRD B2 (decision 0003 #26, a contract change the guide approves). The builder is built in Release 1 with a test on the merged v2 backup |

**Compared with PRD Appendix D (project risks).** "Undocumented Moodle backup format changes between
versions" is item 1 here. "Browser tests brittle across Moodle versions" is item 5, with the App-D
mitigation (expectations as data, FR-C-07; one retry; screenshots). "Contract drift between modules"
applies to B2 and B3, which this module owns: they are frozen at Release 0, change only through
`/contract-change`, and their contract tests run in CI. "Lab downtime" is item 4. The other App-D risks
(sandbox escape, AI drafts, scope pressure) belong to other modules. Appendix C items 2 (sections-only
merge) and 3 (CLI restore route for the harness) affect CK-07 and FR-C-08; item 3 is the harness's own
question and is open until the harness is designed (§13 row 8).

## 13. Work breakdown

Implement one requirement or tightly related group per pull request. The order below is proposed; dependencies and release assignments must be checked against the shared contract plan and the guide's approval process.

| Order | Pull request | Requirements | Depends on | Notes |
|---|---|---|---|---|
| 1 | Release 0: checker foundations and CI | Foundation work | Repository setup and approved conventions | Establish test structure, linting, configuration and reproducible checks. Release 0 foundation work may begin before design approval where permitted by the PRD. |
| 2 | Course-model parser | FR-C-01 | B1 and B2 | Parse supported package and backup inputs into the normalised course model. |
| 3 | Availability and completion evaluator | FR-C-02 | B2 | Simulate learner progression and identify unreachable items. |
| 4 | Rule catalogue v1 | FR-C-03 | B2; B6 and B7 fields as needed | Implement CK-01 through CK-13 with rule-level unit tests. |
| 5 | Reports and course-model diff | FR-C-04, FR-C-05 | Course-model parser and rule engine | Provide web/CLI/JSON reports and structural, rule and point comparisons. |
| 6 | Role expectations and browser tests | FR-C-06, FR-C-07 | Lab Moodle setup and test accounts | Implement YAML expectations, Playwright coverage, negative tests and failure screenshots. |
| 6a | LTI gateway and launch validation (`libs/lti`) | B3, SEC-01, SEC-02, EXT-07 | ADR 0001 §0 (library settled; the independent `launch.py` review gates the merge) | **Outside the Student 2 Release 0 completion count; kept only for architectural traceability** (the mentor interface in row 7 depends on it; PRD D1: the `lti` library belongs to the first release that uses it, and the Release 0 notes say where it goes). No LTI code or B3 change is part of this document's pull requests. Owned by this module (B3). In progress as the `integration/lti-session-routing` and `integration/lti-authentication` branches; first used by row 7, so it belongs to Release 1 (PRD §D1) |
| 7 | Mentor-facing checker interface | FR-C-09 | B3, checker library and approved web conventions | Support authenticated launches and the two permitted input types. |
| 8 | Initial integration harness | FR-C-08 | M1 build output, checker, Moodle 5.3 and role tests | Run from a clean state and produce one consolidated report. |
| 9 | Harness extensions | FR-C-08 | M3 and M4 smoke-test interfaces | Add grading and video smoke tests when those releases exist. |
| 10 | Release verification and documentation | FR-C-01–FR-C-09 | All relevant preceding work | Verify acceptance criteria, dependency licences, security requirements, metrics and run/undo instructions. |

The PRD places the core Course Checker requirements in Release 1 and extends the harness in later releases. The sequence above is a proposed work breakdown, not permission to start feature implementation before the design is approved.

## 14. Review and approval

- [x] **Owner:** I understand and can explain every section of this design document. (Shraddha, Student 2, 2026-11-29)
- [x] **Peer reviewer:** The document has been checked against PRD §C2 and the relevant shared contracts; comments have been resolved. (Harshitha, Student 3, 2026-11-30)
- [x] **Guide:** The guide has reviewed and approved the design document and sets the status to `Approved`. (The guide, 1 December 2026, [issue #112, comment 7297301741](https://github.com/narenccode/learnops/issues/112#issuecomment-7297301741); his approval does not confirm any item that is still open, section 12 items 28 to 32.)

The document is `Approved` by the guide's decision of 1 December 2026 ([issue #112, comment 7297301741](https://github.com/narenccode/learnops/issues/112#issuecomment-7297301741)), set by a one-file pull request (CLAUDE.md section 6a). Feature implementation must follow the repository's approval process.

**Review status (1 December 2026).** `Approved`. The owner ticked the owner box on 29 November 2026 and Harshitha ticked the peer box on 30 November 2026 (#284). The guide approved the design on 1 December 2026 ([issue #112, comment 7297301741](https://github.com/narenccode/learnops/issues/112#issuecomment-7297301741)): the design does not wait for Akshita's answers, and he merges this one-file pull request himself. **Decided by the guide** earlier ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), 29 November): §12 item 24 (CK-02 explains a waiting item), item 25 (CK-07 and CK-08 as the design states it), item 27 and A1 (exact `Decimal`, no tolerance) and item 19 (the JSON report is the checker's own output). **Still open, and not confirmed by the approval:** items 28 (run date), 29 (the `e` value of a completion condition and hidden items; the lab check of the values 0, 1, 2 and 3 on Moodle 5.3 was done on 30 November 2026 but is not yet written into this item, which stays a Proposal), 30 (model comparison, A9, FR-C-05: Student 1 confirms), 31 (role-expectations YAML, A10, FR-C-07) and 32 (package handoff and the web reference model, A11, FR-C-09: Student 1 and the guide decide). They are owned by others and do not change the rest of the design. Nothing in this document claims that the checker, the media extractor or the 100 % detection target is implemented or achieved.

**Self-review (27 November 2026, not a human review).** The repository's first-pass `/review-design checker` found no blocking item and six advice items. Four are addressed in this revision: `--check` and `--config` in §6.2 (PRD OPS-05), the dependency status and the trusted-tool parser note in §8 (re-checked on PyPI on 2026-11-27, no vulnerability scan run), and row 6a of §13 (outside the Student 2 Release 0 completion count). The guide decided CK-02 as an explaining rule (item 24) on 29 November 2026. The PRD C2.7 wording (item 26) was decided by the guide (issue #112, comment 7221502371, item 10) and the PRD correction merged in pull request #259 on 28 November 2026. Items not verifiable offline (Moodle 5.3 behaviour, role capabilities) stay in §12. The status was `Draft` then; it is `Approved` now (see the review status above).
