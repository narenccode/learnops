# Grading sandbox independent review

**Status: draft; review not started.** This document is the sign-off checklist for the Q30/Q64 review. It does not itself approve the design, authorize a test, or clear the sandbox for learner code.

**Independent reviewer:** Akshita (Student 1, Course Studio), named by the guide and accepted by Akshita. She is outside Module 3 and owns no grading paths. This is an independent review, not code-owner approval.

Sources:
- Guide's two-part review and named reviewer: [issue 112, comment 7770085378](https://github.com/narenccode/learnops/issues/112#issuecomment-7770085378).
- Akshita's acceptance and start conditions: [issue 112, comment 7777923909](https://github.com/narenccode/learnops/issues/112#issuecomment-7777923909).
- Q30/Q64 scope: [issue 112, comment 7402358644](https://github.com/narenccode/learnops/issues/112#issuecomment-7402358644).
- Design: `docs/design/grading.md` §§9.2, 12 and 12.3.

## Review record

- Reviewer: Akshita21-09
- Design revision / commit: pending
- Dedicated sandbox VM: pending; the guide provides the host details when Release 4 needs them (Q23).
- Pinned Docker version: pending; record the exact version and build.
- Approved Git source / destination list: pending (Q69).
- Evidence location: pending; use sanitized evidence only. Do not put credentials, learner data, private repository URLs, or secrets here.
- Overall status: **NOT CLEARED**

The review has two separately recorded parts. Part one covers the design and the actual configuration on the dedicated sandbox VM. Part two covers the results from the authorized security tests. Do not run any test listed here until part one is signed. Do not run real learner code until part two is signed.

## Part one — design and configuration

### A. Design review

Akshita reviews every §9.2 subsection against the proposed implementation, configuration and evidence plan. A desk review of the design can begin from this pull request. The part-one sign-off is incomplete until the dedicated VM and pinned Docker configuration have also been inspected.

| Design section | Review evidence | Result | Reviewer notes |
|---|---|---|---|
| §9.2.1 Host | Dedicated host inventory, isolation from other LearnOps services, swap, Docker socket, daemon configuration, patching and image digest process | Pending | |
| §9.2.2 Submission lifecycle | Job claim, clone, host-side check that the execution container has no network, checks, result collection and destruction | Pending | |
| §9.2.3 Container settings | Exact image and effective security, identity and resource settings | Pending | |
| §9.2.4 Network | Firewall rules, approved clone destinations, database route, IPv4/IPv6 behavior and the execution container without a network | Pending | |
| §9.2.5 Limits and timeouts | CPU, memory, process, storage, output and wall-clock limits; enforcement | Pending | |
| §9.2.6 Results and database access | Restricted functions, lease-token checks, result validation and audit path | Pending | |
| §9.2.7 Cleanup and recovery | Container/volume cleanup, interrupted-worker recovery, retries and orphan handling | Pending | |
| §9.2.8 Threat model | Threats, attacker capabilities, controls and assumptions | Pending | |
| §9.2.9 Residual risk | Remaining risks and the boundary of v1 claims | Pending | |
| §9.2.10 Logging and learner data | Redaction, minimization, retention and host-side artifacts | Pending | |
| §9.2.11 Operational dependencies | Host, database, Git source, image distribution and operational ownership | Pending | |
| §9.2.12 Dependency policy | Pre-baked dependencies, no package mirror in v1, missing-dependency behavior | Pending | |

### B. Dedicated VM configuration review

Record the evidence reference and result for every Q64 item. Redact addresses where disclosure would expose lab infrastructure. A pending item blocks the part-one sign-off.

| Q64 control | Evidence to inspect on the dedicated VM | Result | Reviewer notes |
|---|---|---|---|
| Dedicated host boundary | Host service inventory shows no other LearnOps service | Pending | |
| Firewall | Deny-by-default rules and only the reviewed routes | Pending | |
| Docker API | Local socket only; no remote API and no socket mounted in a container | Pending | |
| Daemon settings | Effective settings match §9.2.1, including cgroups, user namespaces, ICC, no-new-privileges, IPv6 and socket access | Pending | |
| Pinned Docker version | Exact version/build recorded and used for configuration review and later tests | Pending | |
| Image identity | Reviewed image digest matches the digest list | Pending | |
| Test boundary | The selected tests can run only on this dedicated VM with fictional/malicious test repositories; no learner code is used | Pending | |

### Part-one readiness sequence

Use this sequence so the authorization boundary is auditable:

1. Confirm §12 and §12.3 describe the same two-part review.
2. Confirm the checklist is in this pull request and Akshita has the reviewed revision.
3. Complete the desk review of §9.2 and resolve or list every requested change.
4. When provisioned, inspect the dedicated VM, firewall, daemon, pinned Docker version and image digest.
5. Record the configuration evidence references in section B; do not include credentials or secrets.
6. Confirm the test plan covers only the Q64 list and uses fictional or malicious test repositories.
7. Akshita records the part-one outcome and reviewed commit below.
8. Only the exact restricted authorization outcome permits the listed security tests to start.

A desk review can be reported while VM details are pending, but it is not a part-one pass and does not authorize tests.

### Evidence and result labels

Use one result label consistently in the tables:

- **Pending** — evidence has not been reviewed or the reviewer has not recorded a decision.
- **Not run — gated** — a test is waiting for part-one authorization or required infrastructure.
- **Pass** — the evidence supports the stated control or expected test outcome.
- **Fail** — evidence shows the control or expected outcome did not hold; record the issue and stop dependent work.
- **Blocked** — the check could not be completed; state the missing dependency and keep the gate closed.
- **Not applicable** — only for T56 when Q61 has not been approved.

Each evidence reference should identify the sanitized artifact, test ID, host/runtime version and run date. Do not attach learner submissions, credentials, private repository URLs or unredacted network details. Preserve failed results; do not replace them with a later pass without linking both runs.

### C. Part-one decision

Choose one and record the commit, date and reviewer:

- **Pending** — review has not started or evidence is incomplete.
- **Changes requested** — list the required changes; no tests are authorized.
- **Passed; restricted test authorization granted** — design and configuration passed. This authorizes only T27–T32, T43–T55 and T57, using test data and malicious test repositories, on this dedicated VM. It does not authorize running learner code or using another machine.

| Decision | Reviewer | Date | Reviewed design commit | Notes / follow-up |
|---|---|---|---|---|
| Part one | Pending | Pending | Pending | |

No test authorization exists until Akshita records **Passed; restricted test authorization granted** above.

## Part two — security-test results and final gate

Run this part only after part one has passed and the guide has supplied the dedicated sandbox VM, pinned Docker version and approved Git source. Attach a sanitized evidence reference for every result. The reviewer checks the recorded results and confirms the §9.2 controls still match the reviewed design and configuration.

| Test | Evidence expected | Result | Evidence reference / reviewer notes |
|---|---|---|---|
| T27 | Clone egress is limited to approved destinations; a container on the default `docker0` bridge reaches nothing | Not run — gated | |
| T28 | The execution container is created with no network, before learner-code execution would begin | Not run — gated | |
| T29 | Resource attacks are contained | Not run — gated | |
| T30 | Check-result tampering is refused or detected | Not run — gated | |
| T31 | Reaper and concurrent-job cleanup work | Not run — gated | |
| T32 | Sandbox database role is restricted | Not run — gated | |
| T43 | IPv6 egress is blocked during and after clone | Not run — gated | |
| T44 | Private, loopback, link-local and metadata addresses are unreachable during clone, including redirects and DNS answers | Not run — gated | |
| T45 | Image has no setuid/setgid binaries, Docker socket or devices; digest matches | Not run — gated | |
| T46 | Privileged container actions are refused; a write outside `/work`, a symlink out of the work folder and a git-hook payload are contained | Not run — gated | |
| T47 | Disk and inode exhaustion are contained and reported | Not run — gated | |
| T48 | Clone attack cases are rejected or contained | Not run — gated | |
| T49 | A background process cannot survive into the next command check | Not run — gated | |
| T50 | Output flood is bounded and reported as truncated | Not run — gated | |
| T51 | Learner output is absent from host disk after a run | Not run — gated | |
| T52 | Worker/daemon interruption leaves no orphan and recovery works | Not run — gated | |
| T53 | Per-check and total timeouts stop work and preserve completed results | Not run — gated | |
| T54 | Database functions reject wrong/expired leases and out-of-job keys; direct table access is absent | Not run — gated | |
| T55 | On the pinned Docker version, host confirms the execution container has no network, the probe fails, and a container created with a network stops the run before learner code | Not run — gated | |
| T57 | A process or connection started in the preparation container does not reach the execution container | Not run — gated | |

T56 is excluded unless the guide approves the optional gVisor evaluation under Q61. If approved, repeat applicable tests under that runtime and record it separately.

### Part-two decision and learner-code gate

Part two passes only when every required result above has been reviewed, the Q64 proof that a container cannot rejoin the network is recorded on the pinned Docker version, and all requested fixes have been re-reviewed. A failed, missing or inconclusive result means **NOT CLEARED**.

| Decision | Reviewer | Date | Evidence set / design commit | Notes / follow-up |
|---|---|---|---|---|
| Part two | Pending | Pending | Pending | |
| Guide's final gate decision | Pending | Pending | Pending | |

**Learner-code gate:** no real learner code runs before the part-two sign-off and the guide's final gate decision. The part-one sign-off authorizes only the named security tests on the dedicated sandbox VM.

## Changes after review

Q64 requires a repeat review after any change to §9.2 controls. Record the changed design commit and repeat the affected review parts before relying on the earlier sign-off.

| Changed §9.2 commit | Affected controls | Part-one re-review | Part-two re-review, if required | Reviewer / date |
|---|---|---|---|---|
| Pending | — | Pending | Pending | |

## Related decisions and dependencies

- Q57, Q58, Q64, Q65 and Q66 are decided at the Release 4 sandbox review, as the guide confirmed in comment 7759479898.
- Q23 (sandbox VM) and Q69 (approved Git source) are guide-provided lab infrastructure; until provided, tests remain not run.
- Q62 requires coordination with Shraddha for the migration tool.
- Q61 and T56 remain out of scope unless the guide approves the gVisor evaluation.
- This checklist does not settle those decisions and does not itself grant sandbox clearance.
