# Signed media addresses for the lecture player

**Status:** recorded from the approved design (`docs/design/player.md` 3.3 and 7, approved 30 December 2026).
**Number:** 0036, the next free number when this was written. It is taken again at merge if another record has merged first.
**Requirements:** PRD FR-X-11, B6.4, C-08.
**Contracts touched:** none.

## Decision

With `MEDIA_SIGNING=hmac` an address carries an expiry time and an HMAC-SHA-256 signature over the relative path and
expiry, and the media proxy asks `video-web` (`GET /media-auth`) to check it, as it does for uploads. With `s3` the
store's own pre-signed address is used. `none` stays the lab default, and FR-X-11 is not met with it.

## Why not nginx `secure_link`

It uses MD5 and ties the design to one proxy.

## Open

The proxy change on the lab is not made. It needs the guide's agreement, and it must not cover the paths the Moodle
snippets read, which use plain addresses.
