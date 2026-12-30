# Grading sandbox independent review

**Status: part one signed on 24 December 2026 with open conditions; part two started on 30 December 2026 and not complete.** This document is the sign-off checklist for the Q30/Q64 review. It does not itself approve the design, authorize a test, or clear the sandbox for learner code.

**Independent reviewer:** Akshita (Student 1, Course Studio), named by the guide and accepted by Akshita. She is outside Module 3 and owns no grading paths. This is an independent review, not code-owner approval. Part one was reviewed and signed by the alternate the guide named, shraddha0103 (Student 2), who is also outside Module 3 and owns no grading paths ([issue 112, comment 7990322355](https://github.com/narenccode/learnops/issues/112#issuecomment-7990322355)).

Sources:
- Guide's two-part review and named reviewer: [issue 112, comment 7770085378](https://github.com/narenccode/learnops/issues/112#issuecomment-7770085378).
- Akshita's acceptance and start conditions: [issue 112, comment 7777923909](https://github.com/narenccode/learnops/issues/112#issuecomment-7777923909).
- Q30/Q64 scope: [issue 112, comment 7402358644](https://github.com/narenccode/learnops/issues/112#issuecomment-7402358644).
- Design: `docs/design/grading.md` §§9.2, 12 and 12.3.

## Review record

- Reviewer: shraddha0103, alternate named by the guide ([issue 112, comment 7990322355](https://github.com/narenccode/learnops/issues/112#issuecomment-7990322355)); part one was looked at with Harshitha beside the reviewer
- Design revision / commit: `c8fc91e1`
- Dedicated sandbox VM: provided; inspected on 24 December 2026 through a read-only reviewer account (not in the docker or sudo group). Host details are not written here.
- Pinned Docker version: 29.9.3 with the packages held, approved by the guide ([issue 112, comment 8032222042](https://github.com/narenccode/learnops/issues/112#issuecomment-8032222042)). Installed: Docker 29.9.3 (server commit 70efc0e, built 3 November 2026), containerd 2.4.3, runc 1.5.3. The hold stops security patches arriving. The sandbox maintainer (Harshitha) lifts it, after the guide approves the new version.
- Approved Git source / destination list: pending (Q69).
- Evidence location: command output was read during the session and is not committed. Use sanitized evidence only. Do not put credentials, learner data, private repository URLs, or secrets here.
- Overall status: **NOT CLEARED** for learner code (part two is not done)

The review has two separately recorded parts. Part one covers the design and the actual configuration on the dedicated sandbox VM. Part two covers the results from the authorized security tests. Do not run any test listed here until part one is signed. Do not run real learner code until part two is signed.

## Part one — design and configuration

### A. Design review

Akshita reviews every §9.2 subsection against the proposed implementation, configuration and evidence plan. A desk review of the design can begin from this pull request. The part-one sign-off is incomplete until the dedicated VM and pinned Docker configuration have also been inspected.

| Design section | Review evidence | Result | Reviewer notes |
|---|---|---|---|
| §9.2.1 Host | Dedicated host inventory, isolation from other LearnOps services, swap, Docker socket, daemon configuration, patching and image digest process | Pending | Host settings inspected and match the design. Open: time sync, patch schedule (no patch source is reachable now), images and digest list. |
| §9.2.2 Submission lifecycle | Job claim, clone, host-side check that the execution container has no network, checks, result collection and destruction | Pending | Sound on paper: learner code runs only in a container that never had a network. Not seen running. Open: the volume helper with higher rights (Q59). |
| §9.2.3 Container settings | Exact image and effective security, identity and resource settings | Pending | Daemon defaults match. Per-run settings and images are not built, so not checked. |
| §9.2.4 Network | Firewall rules, approved clone destinations, database route, IPv4/IPv6 behavior and the execution container without a network | Pending | Firewall rules match after the `docker0` fix below. Open: DNS resolver, reboot check. No network test run. |
| §9.2.5 Limits and timeouts | CPU, memory, process, storage, output and wall-clock limits; enforcement | Pending | Reasonable on paper: a timeout or failure never counts as a pass. The time values are untested. The VM size fits two jobs; disk space not checked. Not seen running. |
| §9.2.6 Results and database access | Restricted functions, lease-token checks, result validation and audit path | Pending | Reasonable on paper: the VM has no table access. The database route is not installed and the functions were not reviewed. |
| §9.2.7 Cleanup and recovery | Container/volume cleanup, interrupted-worker recovery, retries and orphan handling | Pending | Reasonable on paper: containers and files are removed after every run and leftovers are reaped. Not seen running. |
| §9.2.8 Threat model | Threats, attacker capabilities, controls and assumptions | Pending | Threats stated clearly. |
| §9.2.9 Residual risk | Remaining risks and the boundary of v1 claims | Pending | Stated clearly. The database-route risk is not accepted or closed here: it depends on T54 and a review of the route once installed. |
| §9.2.10 Logging and learner data | Redaction, minimization, retention and host-side artifacts | Pending | Docker logging is off. Worker logging is not built. |
| §9.2.11 Operational dependencies | Host, database, Git source, image distribution and operational ownership | Pending | Open: time source, code server reachability (not tested from the VM), patch schedule. |
| §9.2.12 Dependency policy | Pre-baked dependencies, no package mirror in v1, missing-dependency behavior | Pending | Decided in the design. Images are not built. |

### B. Dedicated VM configuration review

Record the evidence reference and result for every Q64 item. Redact addresses where disclosure would expose lab infrastructure. A pending item blocks the part-one sign-off.

| Q64 control | Evidence to inspect on the dedicated VM | Result | Reviewer notes |
|---|---|---|---|
| Dedicated host boundary | Host service inventory shows no other LearnOps service | Pass | Running services are system services, Docker, containerd and SSH. No containers. TCP listeners: SSH and the local DNS resolver. Swap off. VM: 6 CPUs, 7.75 GiB. |
| Firewall | Deny-by-default rules and only the reviewed routes | Pending | IPv4 and IPv6 default DROP. Clone network: TCP 443 to one destination only. Host outbound: loopback, replies, TCP 443 to that destination. No rule for the database port, DNS resolver or time server. See the finding below. |
| Docker API | Local socket only; no remote API and no socket mounted in a container | Pass | Unix socket only (`root:docker`, 0660); no Docker network listener; no containers, so no socket mounted. |
| Daemon settings | Effective settings match §9.2.1, including cgroups, user namespaces, ICC, no-new-privileges, IPv6 and socket access | Pass | userns-remap, icc off, no-new-privileges, IPv6 and ip6tables off, log driver none, live-restore off, cgroup v2, seccomp, AppArmor. Host IPv6 disabled, no IPv6 address or TCP listener, chrony command port IPv4 only. Time sync **not passed**: chrony reports not synchronised. |
| Pinned Docker version | Exact version/build recorded and used for configuration review and later tests | Pass | 29.9.3 installed, packages held (Harshitha). Approved by the guide as the pin for the review and the tests; any change of version is a new decision for the guide. |
| Image identity | Reviewed image digest matches the digest list | Blocked | No images on the VM and no digest list. |
| Test boundary | The selected tests can run only on this dedicated VM with fictional/malicious test repositories; no learner code is used | Pending | The test plan limits the tests to this VM with test repositories. The tests and repositories are not written. |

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

Part one may be signed with open conditions, as the guide allowed ([issue 112, comment 7973518460](https://github.com/narenccode/learnops/issues/112#issuecomment-7973518460)), and each open condition blocks only the tests it names.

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

### Part-one finding and change during the review (24 December 2026)

1. **Found:** `DOCKER-USER` dropped only the clone network, and `DOCKER-FORWARD` accepted traffic leaving `docker0`. From the rules, a container on the default network could forward anywhere.
2. **Changed by Harshitha during the review:** a final drop rule was added to `DOCKER-USER` and saved.
3. **Rechecked:** the rule is present in the running firewall. Not tested after a reboot or with a container.
4. A safety-net reload also dropped the reviewer's unsaved inbound SSH rule; Harshitha added it back. Running and saved rules can differ.
5. **Reported by Harshitha, not seen by the reviewer:** a netplan file (`/etc/netplan/90-learnops-no-ipv6.yaml`) was also added during the review, turning off IPv6 link-local addressing and router advertisements on `eth0`. Not tested after a reboot; condition 1 covers it.

The VM clock is not synchronised, so times from this session are not exact.

### Part-one open conditions

The guide accepts this record as sign-off 1 under Q64 ([comment 8032222042](https://github.com/narenccode/learnops/issues/112#issuecomment-8032222042)). The guide said a reviewer's conditions go on the sign-off as open items ([issue 112, comment 7973518460](https://github.com/narenccode/learnops/issues/112#issuecomment-7973518460)). Part one is signed on that basis, although rows above are still Pending or Blocked. Each condition must be met before the tests it names.

| # | Condition | Before |
|---|---|---|
| 1 | Reboot check of the firewall and IPv6, including the `docker0` drop | any test run. Met: 28 December 2026 (recheck below) |
| 2 | Docker version approved by the guide | any test run. Met: guide, 24 December 2026 ([comment 8032222042](https://github.com/narenccode/learnops/issues/112#issuecomment-8032222042)) |
| 3 | Images built and an approved digest list; the reviewer rechecks them | any container test. Met: 29 December 2026, confirmed by the reviewer ([8185905491](https://github.com/narenccode/learnops/issues/112#issuecomment-8185905491)); recorded below |
| 4 | No DNS from the clone network, shown by a test: (1) a lookup of a non-approved name fails, including through Docker's DNS, and is shown dropped on the VM; (2) the clone works with certificate checking on, by the code server's address, with no `--add-host` (reworded by the guide, 29 December 2026, [comment 8184273991](https://github.com/narenccode/learnops/issues/112#issuecomment-8184273991): the lab server's certificate lists only its address); (3) the address comes from configuration and matches the firewall's allowed destination; (4) no outbound DNS rule on the VM. Was "DNS resolver rule set up"; reworded by the guide, 28 December 2026 ([comment 8149334104](https://github.com/narenccode/learnops/issues/112#issuecomment-8149334104)). The §9.2.4 design change needs a repeat review (Q64) | any clone or network test. The four checks may run to show it is met: 1, 3 and 4 with the approved base image, 2 after the clone-helper digest is listed. Met: 29 December 2026, confirmed by the reviewer ([8185827987](https://github.com/narenccode/learnops/issues/112#issuecomment-8185827987)); recorded below |
| 5 | Database route installed and reviewed: the Grading lab database on the tools host, TLS only, the restricted role (guide, 28 December 2026 ([comment 8149334104](https://github.com/narenccode/learnops/issues/112#issuecomment-8149334104))) | any database test. Met: 29 December 2026, route reviewed ([8177282414](https://github.com/narenccode/learnops/issues/112#issuecomment-8177282414)); the reboot check is open, recorded below |
| 6 | Time sync stays "not passed"; the clock is set by hand before each test session and every evidence record is marked "clock not synchronised" (guide, 28 December 2026 ([comment 8149334104](https://github.com/narenccode/learnops/issues/112#issuecomment-8149334104))) | any test run. Recorded as "not passed", as the guide decided |
| 7 | T28 and T55 reworded for the two-container design | any test run. Met: #625, merged 24 December 2026 |
| 8 | A numbered test (T46) for symlink escape, git-hook payload and writing outside the work directory | any test run. Met: #625, merged 24 December 2026 |
| 9 | T27 extended so a container on `docker0` reaches nothing | any test run. Met: #625, merged 24 December 2026 |

Also noted, not conditions: no patch schedule is stated (Q63), and the code server was not tested from the VM.

### Recheck after the VM was restored (28 December 2026)

The VM was reverted to its pre-hardening snapshot and the settings were applied again (reported by the maintainer,
Harshitha), then rebooted. The reviewer rechecked what changed. Commands needing `sudo` were typed by the maintainer
and their output read by the reviewer. Nothing was changed by the reviewer.

- **Seen, after the reboot:** IPv4 and IPv6 default policy DROP; `DOCKER-USER` ends in a drop for all other forwarded
  traffic, including from `docker0`; IPv6 disabled with no address or TCP listener; TCP listeners are SSH (IPv4) and
  the local resolver; SSH allowed from two addresses; Docker 29.9.3 held, same server, containerd and runc builds;
  daemon settings as before; no containers; clock not synchronised.
- **Changed since 24 December:** two images are present (`alpine/git` 2.47.2 and `busybox` 1.37, reported by the
  maintainer as test images brought back by the revert). They are not approved check images and stay unused.
- **Reported, shown as text by the maintainer:** the netplan file turns off link-local addressing and router
  advertisements.
- The reviewer's inbound SSH rule is not saved; it goes with the reviewer account when the review ends.

No test was run.

### Conditions 3 to 5 (29 December 2026)

Run by the maintainer (Harshitha) on the sandbox VM and the tools VM. The VM clock is **not synchronised** (set by
hand). The evidence is private; a copy with addresses replaced was sent to the reviewer. No learner code ran.

- **Condition 3, images.** The guide approved the two new digests ([8184273991](https://github.com/narenccode/learnops/issues/112#issuecomment-8184273991), #663). The saved builds were
  loaded without a rebuild and the VM shows the listed IDs. T45 passed for both. The base image's listed digest is the
  tag index; the VM shows the configuration digest of its `linux/amd64` manifest, a link the reviewer checked at the
  registry. **Limits:** the load and layer comparison are as the maintainer reported. The T45 script's compiler
  pattern was corrected afterwards to catch symlinks; the corrected script was run on the VM later on 29 December
  and passed, 16 checks and 0 failed, as the maintainer reported
  ([8186780065](https://github.com/narenccode/learnops/issues/112#issuecomment-8186780065)); the reviewer had not
  seen the output then; it was read on 30 December (T45 in part two).
- **Condition 4, no DNS.** Check 1: a lookup of an unapproved name failed, its packets were stopped on the VM, and
  none was captured on the network card. Check 2: the fictional test repository was cloned by address with
  certificate checking on and no `--add-host`; without the lab CA the clone failed. Check 3: the address came from a
  configuration file on the VM and matched the firewall rule. Check 4: no port 53 rule, live or saved.
  **Limits:** run by script, not by the worker; with addresses replaced, the reviewer relied on the maintainer for
  check 3's address being the allowed one.
- **Condition 5, database route.** TLS on with a certificate from a database-only CA (its key readable by root only,
  on the tools VM); the port published by a local override file, restricted to the sandbox VM by a `DOCKER-USER` rule
  that a small service re-adds; a first login from the sandbox VM over TLS with the certificate verified.
  **Limits:** the `sudo` output (firewall rule and CA folder) was run by the maintainer and read by the reviewer; the
  first TLS login came after the route review, is as the maintainer reported, and used a small script, not the worker
  or libpq.
  **Open:** the rule has not been checked after a reboot of the tools VM (tested by restarting the service only);
  check it after the next restart and report on #112. The design text of §9.2.6 still has to say which CA is used.
- **Also checked:** the kill-and-restart of the execution container (design 9.2.2, agreed in [8169335074](https://github.com/narenccode/learnops/issues/112#issuecomment-8169335074)) passed
  with a plain Docker volume, not the capped one. Design §9.2.2 and §9.2.3 were updated in #670 (`3eeb4791`), which
  the reviewer approved at `c2382f35` on 29 December, so the check counts.

### C. Part-one decision

Choose one and record the commit, date and reviewer:

- **Pending** — review has not started or evidence is incomplete.
- **Changes requested** — list the required changes; no tests are authorized.
- **Passed; restricted test authorization granted** — design and configuration passed. This authorizes only T27–T32, T43–T55 and T57, using test data and malicious test repositories, on this dedicated VM. It does not authorize running learner code or using another machine.

| Decision | Reviewer | Date | Reviewed design commit | Notes / follow-up |
|---|---|---|---|---|
| **Passed; restricted test authorization granted**, with the open conditions above | shraddha0103 | 24 December 2026 | `c8fc91e1` | Only T27–T32, T43–T55 and T57, on this VM, with test data and malicious test repositories, each after its conditions are met. No learner code. |

No test authorization exists until the reviewer (Akshita, or the alternate shraddha0103) records **Passed; restricted test authorization granted** above.

## Part two — security-test results and final gate

Run this part only after part one has passed and the guide has supplied the dedicated sandbox VM, pinned Docker version and approved Git source. Attach a sanitized evidence reference for every result. The reviewer checks the recorded results and confirms the §9.2 controls still match the reviewed design and configuration.

| Test | Evidence expected | Result | Evidence reference / reviewer notes |
|---|---|---|---|
| T27 | Clone egress is limited to approved destinations; a container on the default `docker0` bridge reaches nothing | **Passed** (30 December) | Run [8209606866](https://github.com/narenccode/learnops/issues/112#issuecomment-8209606866); reviewed [8209885692](https://github.com/narenccode/learnops/issues/112#issuecomment-8209885692) |
| T28 | The execution container is created with no network, before learner-code execution would begin | **Passed** (30 December) | Run [8209736400](https://github.com/narenccode/learnops/issues/112#issuecomment-8209736400); reviewed [8209885692](https://github.com/narenccode/learnops/issues/112#issuecomment-8209885692) |
| T29 | Resource attacks are contained | **Partly** (30 December): timeouts and reason codes need the worker | Run [8211722070](https://github.com/narenccode/learnops/issues/112#issuecomment-8211722070); reviewed [8211775449](https://github.com/narenccode/learnops/issues/112#issuecomment-8211775449). Process, memory, CPU and open-file limits held |
| T30 | Check-result tampering is refused or detected | Not run — gated | |
| T31 | Reaper and concurrent-job cleanup work | Not run — gated | |
| T32 | Sandbox database role is restricted | Not run — gated | |
| T43 | IPv6 egress is blocked during and after clone | **Passed** on the second run (30 December) | Run [8209606866](https://github.com/narenccode/learnops/issues/112#issuecomment-8209606866); reviewed [8209885692](https://github.com/narenccode/learnops/issues/112#issuecomment-8209885692). The first run failed its capture check, because the script counted multicast from other lab machines; its packets were not kept, so the reviewer relies on the rerun |
| T44 | Private, loopback, link-local and metadata addresses are unreachable during clone, including redirects and DNS answers | **Partly** (30 December): the redirect case is not run | Runs [8209606866](https://github.com/narenccode/learnops/issues/112#issuecomment-8209606866), [8209966187](https://github.com/narenccode/learnops/issues/112#issuecomment-8209966187); reviewed [8209885692](https://github.com/narenccode/learnops/issues/112#issuecomment-8209885692), [8210038134](https://github.com/narenccode/learnops/issues/112#issuecomment-8210038134). Loopback and the probes during a clone passed. DNS answers were stood in by `--add-host` |
| T45 | Image has no setuid/setgid binaries, Docker socket or devices; digest matches | **Passed** (run 29 December, reviewed 30 December) | Run [8186780065](https://github.com/narenccode/learnops/issues/112#issuecomment-8186780065); reviewed [8213010353](https://github.com/narenccode/learnops/issues/112#issuecomment-8213010353). Both images, 16 checks, 0 failed, with the corrected script. The log has no date or host, so the reviewer relies on the maintainer that it is that VM run |
| T46 | Privileged container actions are refused; a write outside `/work`, a symlink out of the work folder and a git-hook payload are contained | **Partly** (30 December): the git-hook payload is not run | Run [8211722070](https://github.com/narenccode/learnops/issues/112#issuecomment-8211722070); reviewed [8211775449](https://github.com/narenccode/learnops/issues/112#issuecomment-8211775449). `/dev/shm` and `/dev/mqueue` are writable (in memory); no change proposed |
| T47 | Disk and inode exhaustion are contained and reported | **Partly** (30 December): the worker reporting `disk_limit` is not run | Run [8210918194](https://github.com/narenccode/learnops/issues/112#issuecomment-8210918194); reviewed [8211113311](https://github.com/narenccode/learnops/issues/112#issuecomment-8211113311). `/tmp` file count was not tried here; see T57 |
| T48 | Clone attack cases are rejected or contained | Not run — gated | |
| T49 | A background process cannot survive into the next command check | Not run — gated | |
| T50 | Output flood is bounded and reported as truncated | Not run — gated | |
| T51 | Learner output is absent from host disk after a run | Not run — gated | |
| T52 | Worker/daemon interruption leaves no orphan and recovery works | Not run — gated | |
| T53 | Per-check and total timeouts stop work and preserve completed results | Not run — gated | |
| T54 | Database functions reject wrong/expired leases and out-of-job keys; direct table access is absent | Not run — gated | |
| T55 | On the pinned Docker version, host confirms the execution container has no network, the probe fails, and a container created with a network stops the run before learner code | **Partly** (30 December): the worker stopping a run is not run | Run [8209736400](https://github.com/narenccode/learnops/issues/112#issuecomment-8209736400); reviewed [8209885692](https://github.com/narenccode/learnops/issues/112#issuecomment-8209885692). See the note below the table |
| T57 | A process or connection started in the preparation container does not reach the execution container | **Partly** (30 December): the run stopping when the preparation container is not removed is not run | Run [8211259951](https://github.com/narenccode/learnops/issues/112#issuecomment-8211259951); reviewed [8212607618](https://github.com/narenccode/learnops/issues/112#issuecomment-8212607618). Also measured: `/tmp` has no file-count limit; no change proposed |

**Results of 30 December** (reviewer: shraddha0103, who read the scripts and logs and did not run anything). The tests
were run on the sandbox VM by the maintainer (Harshitha), by script and not by the worker, with the clock **not
synchronised** and no learner code. T28 and T55 used a plain Docker volume, not the size-capped one. T47 and T57 used the installed volume helper. T45 was run on 29 December. The scripts and
logs are private.

**For the Q64 decision** (reported by the maintainer, [8209736400](https://github.com/narenccode/learnops/issues/112#issuecomment-8209736400)): the container cannot be connected to a
network while it has mode `none`, but someone with the Docker socket can run `docker network disconnect none` and then
connect one; this worked on the VM. Learner code has no access to the socket, and the worker does neither. The reviewer
has not ruled on it.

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
| `58717837` (#649) | §9.2.4, §9.2.11: no DNS resolver; `--add-host` | Passed | — | shraddha0103, 28 December 2026 |
| `61e75142` (#673) | §9.2.4: the lab code server is cloned by address | Passed | — | shraddha0103, 29 December 2026 |
| `3eeb4791` (#670) | §9.2.2, §9.2.3: kill-and-restart, inspection repeated after a restart | Passed | — | shraddha0103, 29 December 2026 |

## Related decisions and dependencies

- Q57, Q58, Q64, Q65 and Q66 are decided at the Release 4 sandbox review, as the guide confirmed in comment 7759479898.
- Q23 (sandbox VM) and Q69 (approved Git source) are guide-provided lab infrastructure; until provided, tests remain not run.
- Q62 requires coordination with Shraddha for the migration tool.
- Q61 and T56 remain out of scope unless the guide approves the gVisor evaluation.
- This checklist does not settle those decisions and does not itself grant sandbox clearance.
