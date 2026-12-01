# App-C item 10: who can back up and restore on Moodle 5.3 (lab result)

**Date:** 2026-11-28 (role definitions inspected 2026-11-27)
**Status:** accepted by the guide ([issue #112, comment 7253116296](https://github.com/narenccode/learnops/issues/112#issuecomment-7253116296), item 7). The rule is the guide's answer ([issue #256, item 5](https://github.com/narenccode/learnops/issues/256#issuecomment-7221502872)); the lab observations are the Student 2 (checker and integration) owner's. Its open points stay open (see "Still open")
**Owner:** Student 2
**Requirement:** PRD App-C item 10; the PRD rule that restores stay administrator-only (A5)
**Contracts touched:** none
**Numbering:** 0021, the next free number when this was written (`main` has 0001 to 0020). It is taken again at
merge if another record has merged first.

## Decision (the guide's answer on [issue #256, item 5](https://github.com/narenccode/learnops/issues/256#issuecomment-7221502872))

Moodle 5.3's own defaults (`public/lib/db/access.php`) allow the editing teacher and the manager roles
`moodle/restore:restorecourse`, `moodle/restore:restoreactivity` and `moodle/backup:backupcourse`. "Restores remain
administrator-only" is **LearnOps's workflow rule** (a mentor sends the `.mbz` to an administrator), **not something
Moodle enforces by default**. No role definition was changed on the lab site. The first release that relies on this
checks it again.

## What was seen on the lab site

Moodle 5.3+ (Build 20261030), version 2026100500.08 (corrected 2026-11-30: this record first said 5.3.1+ Build 20261124, which is the update the Notifications page offers, not the installed version; decision 0022), read only, all through the shared Admin account (no individual account exists yet).

| Where | Role or user | `backupcourse` | `restorecourse` | `restoreactivity` |
|---|---|---|---|---|
| Role definition | Teacher | Allow | Allow | not recorded |
| Role definition | Manager | Allow | Allow | not recorded |
| Role definition | Student, Course creator, Non-editing teacher, Guest, Authenticated user, LearnOps grader, LearnOps web service, LearnOps web service (course) | no matching row | no matching row | not recorded |
| Check permissions, course "Engineering design analysis" | a Student | No | No | No |
| Check permissions, same course | a Teacher | Yes | Yes | Yes |
| Check system permissions | the shared Admin account | Yes | Yes | not recorded |

- "No matching row" means the filtered role view showed no row. It is **not** recorded as Prevent or Prohibit.
- Manager effective permission: **not checked** (no user holds the role). Administrator at course level: **not checked**.
- Moodle 4.5: not tested (decision 0017).

## What this means for LearnOps

A mentor with the Teacher role can restore a course in Moodle on this site. LearnOps must therefore enforce "a mentor
cannot restore" in its own authorisation and workflow, and must not assume that Moodle refuses it. Changing the Teacher
or Manager role on the site is the administrator's and the guide's decision, not this record's.

## Still open (checked again in the first release that relies on this)

- `restoreactivity` is "not recorded" for every role definition in the table above.
- The Teacher and Student results come from "Check permissions" run through the shared Admin account; no individual account exists yet.
- The Manager's effective permission and a course-level Administrator were not checked (no user holds the role).

## Not decided here

- Whether the lab administrator wants to change any role.
- The least-privilege review of the six capabilities missing for the web-service account (a B4 matter).
