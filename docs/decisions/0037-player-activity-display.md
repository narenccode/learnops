# How the lecture player shows activities

**Status:** recorded from the approved design (`docs/design/player.md` 3.6, approved 30 December 2026; gate 4 passed by
the guide).
**Number:** 0037, the next free number when this was written. It is taken again at merge if another record has merged first.
**Requirements:** PRD FR-X-12, C-11.
**Contracts touched:** none.

## Decision

The player draws Video's approved checkpoint questions itself and ships no H5P code. Another `h5p` activity is a link
to the course in Moodle; an `image` is shown; a `url` is framed, sandboxed, only for hosts in
`PLAYER_ACTIVITY_HOSTS`. Nothing is graded.

## Why

H5P core is GPL-3.0, which C-11 does not allow with our code, and the standalone players include it. Licences checked
on 30 December 2026 (design 3.6).

## Limit

For another Moodle activity the player cannot tell whether it was completed, even when the cue is `required`.
