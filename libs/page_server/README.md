# Page server (`libs/page_server`), SEC-05

Serves a module's built React pages beside its API, with the security headers of PRD SEC-05, so each
module does not write its own (CLAUDE.md: shared code lives in `libs/`, never copied between modules).
Moved here from Video's `video/pages.py`, unchanged in behaviour, so Grading can serve its pages the same
way.

Every response: `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, and the
Content-Security-Policy the module passes. `index.html` is `no-cache` (a new build shows at once); hashed
files under `assets/` are cached for a year. A path that leaves the folder is 404.

## Configure

Nothing. The library reads no environment variable; each module passes its own settings (Video:
`MEDIA_BASE_URL`, `VIDEO_FRAME_ANCESTORS`).

## Use

```python
from page_server import Pages, content_security_policy

policy = content_security_policy(media_base_url="", frame_sites="")  # 'self' only, no framing
app.mount("/app", Pages(directory="/srv/pages", policy=policy), name="pages")
```

`content_security_policy` allows only the service's own scripts, styles and connections, no plugins and no
other `<base>`. `media_base_url` adds one media server to `img-src` and `media-src`; `frame_sites` (https
addresses separated by spaces) adds sites that may show the pages in a frame. Only an address's origin
(`https://host` or `https://host:port`) reaches the header: a path, query or fragment is dropped, so
`https://media.example.test/files/` gives `https://media.example.test`. An address that is not https, has a
user name or password, a port outside 1 to 65535, or a host with other characters is refused as a whole and
never copied into the header.

## Test

`python -m pytest libs/page_server/tests` (with `libs` on the path). Video's own page tests
(`modules/video/tests/test_video_pages.py`) still pass unchanged.

## Undo

Revert the pull request: Video's `video/pages.py` holds the code again and the Dockerfile line goes.
