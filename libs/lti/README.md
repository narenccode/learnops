# `libs/lti`: LTI 1.3 gateway

Moodle launches the Video and Grading tools through this gateway (PRD §B3,
`contracts/lti-launch.v1.md`). The gateway turns a **verified** launch into a server-side
session and sends the user to the right tool. It does not check ID tokens itself: launch
validation (signature, claims, state, nonce; PRD SEC-01) is plugged in through
`lti.gateway.verifier.LaunchVerifier`.

## Endpoints

| Method and path | What it does |
|---|---|
| `GET /health` | `{"status": "ok"}` while the gateway runs |
| `GET /lti/jwks` | The gateway's public keyset (empty when `LTI_PUBLIC_KEY_PATH` is not set) |
| `GET` or `POST /lti/login` | OIDC login from Moodle. `target_link_uri` must be exactly one of the launch URLs below; the verifier builds Moodle's auth redirect |
| `POST /lti/launch/video`, `POST /lti/launch/grading` | Verified launch → session cookie → `303` to `VIDEO_APP_URL` or `GRADING_APP_URL` |
| `GET /lti/session[?tool=video\|grading][&context_id=42]` | For the tools: the current session's tool and B3 launch result, or `401`/`403`. Counts as activity |

A tool behind this gateway reads `/lti/session` with `libs/gateway_session`, whose contract test
(`libs/gateway_session/tests/test_gateway_contract.py`) runs against this app.

## Moodle tool registration

Register **one tool per LearnOps tool** in Moodle (Site administration → Plugins → Manage tools). In
Moodle 5.3 an activity cannot set its own launch URL, so every activity launches its registration's
Tool URL (the lab, 11 December). For the Video tool:

- Tool URL: `<GATEWAY_BASE_URL>/lti/launch/video`
- Initiate login URL: `<GATEWAY_BASE_URL>/lti/login`
- Redirection URI(s): `<GATEWAY_BASE_URL>/lti/launch/video`
- Public key type: Keyset URL `<GATEWAY_BASE_URL>/lti/jwks` (only if the tool key pair is set up)
- Launch container: **new window**. The session cookie is `SameSite=Lax` (ADR 0001 §8.2), which
  browsers do not send inside a Moodle iframe.

Do the same for each other tool with its own launch path, then give the gateway each client id and
deployment id: `LTI_CLIENT_ID_VIDEO` and `LTI_DEPLOYMENT_ID_VIDEO`, and so on. A client id opens only
its own tool; a tool without its own settings uses `LTI_CLIENT_ID` and `LTI_DEPLOYMENT_ID`.

## Rules the gateway enforces

- The tool comes from the launch path and is matched exactly against a fixed list; the
  destination comes only from configuration. The browser cannot choose a redirect address.
- An unknown tool is refused before the verifier runs, so no state or nonce is used up.
- The verifier's result is checked against the B3 v1 model before a session exists. Only
  `mentor` and `administrator` get a session; Learner is refused (PRD EXT-07).
- The session is bound to `(iss, sub, context.id)` and ends after two hours idle (B3 §6). The
  cookie `__Host-learnops-session` is `Secure; HttpOnly; SameSite=Lax; Path=/`. A new launch ends
  the earlier session.
- Login sets the OIDC state cookie `__Host-lti-state` (`Secure; HttpOnly; SameSite=None`,
  ten minutes; ADR 0001 §8.1). A launch whose form `state` does not match it is refused before
  the verifier runs. The cookie is deleted only once the posted `state` has matched it, so a
  junk request from another site cannot break a login in progress.
- A launch must arrive on the launch URL its login was made for; a login for Video cannot be
  completed on the Grading URL.
- `/lti/session` refuses a request for the other tool, and a mentor's request for another
  course (PRD SEC-02, A5).
- The raw ID token, nonce and state never reach a tool or a log; `name` and `email` are never
  logged (B3 §10).
- Without a verifier, login and launch answer `503`: the gateway never creates a session from an
  unverified launch.

## Run it

```bash
uvicorn --app-dir libs --factory lti.gateway.app:app_from_env --no-access-log --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips 127.0.0.1
```

Logins and launches are checked by `lti.launch.LaunchValidator` against the one Moodle site in
the `LTI_*` settings. Pending logins are held in memory too.

If Moodle's HTTPS certificate comes from a private authority, as the lab's does, start the gateway
with `SSL_CERT_FILE` set to that authority's certificate file. Without it the gateway cannot fetch
Moodle's keys, and every launch answers `401` "could not be verified".

Put it behind one HTTPS reverse proxy that also serves every tool behind the gateway (Video, Grading,
Course Studio and the checker) on the same origin as `GATEWAY_BASE_URL`: the `__Host-` cookie reaches
only that origin, and the CSRF check compares the browser's `Origin` with it. Run **one** worker: pending logins and sessions are held in memory.

### In a container, on the machine that runs the reverse proxy

Put the `LTI_*` and `GATEWAY_*` settings (see `.env.example`) in a file outside the repository, then,
from the repository root:

```bash
export GATEWAY_ENV_FILE=<path of the settings file> GATEWAY_CA_FILE=<path of the CA certificate>
docker compose -f libs/lti/compose.gateway.yaml up --build -d
```

The container uses the host's network and listens on `127.0.0.1:8000` only, so nothing else on that
machine may use port 8000 (Course Studio's web service defaults to it: set `STUDIO_WEB_PORT`).
`GATEWAY_CA_FILE` is the certificate of the private authority that signed Moodle's HTTPS certificate;
the gateway trusts it when it fetches Moodle's keys. Undo: `docker compose -f libs/lti/compose.gateway.yaml down`.

Sessions are held in memory so far, so the gateway **refuses to start** unless
`LTI_GATEWAY_ALLOW_MEMORY_STORE_LAB_ONLY=true` is set (ADR 0001 OI-06, OI-07). Set it only for local
tests and the lab. A deployment with more than one process, or one that must survive a restart, needs a
PostgreSQL store, which does not exist yet.

## Checker and Studio launches, and CSRF

`CHECKER_APP_URL` and `STUDIO_APP_URL` are optional; register `/lti/launch/checker` or
`/lti/launch/studio` in Moodle for the tools you set. `GET /lti/session` also returns
`csrf_token`. A tool's page sends it back in the `X-LearnOps-CSRF` header, and its web API checks
it, and the `Origin`, with `lti.gateway.csrf.csrf_ok` (SEC-09, ADR 0001 OI-20).

## The course link (decision 0015 item 5)

With `LTI_COURSE_LINK_WRITER=true` the gateway records `shared.course_link` after a verified launch by a
mentor or administrator. Settings: `LTI_COURSE_LINK_SITE_ID` (for example `moodle53`),
`LTI_COURSE_LINK_DATABASE_URL` and the site's `MOODLE53_URL` and `MOODLE53_WS_TOKEN`; a half-set writer stops
the gateway at start, and the messages never repeat the token or the database address.

- The course is the LTI context id (B3 section 3.1); Moodle is asked for it with `libs/moodle_ws`
  (`core_course_get_courses_by_field`, read only). No answer, or a course Moodle does not show: no row.
- A row for the same issuer and context is kept as it is, without a Moodle call; nothing is updated.
  Another issuer for the same site and course is refused by the table and logged as `conflict`.
- It runs in a worker thread and never stops a launch. A launch waits for it at most 4 seconds (Moodle 3 s,
  database 3 s, fixed in `course_link.py`; `MOODLE_WS_TIMEOUT_S` does not apply); after that the outcome is
  `timeout`. A missing `psycopg` stops the gateway at start. The log line `course_link` carries only the outcome
  (`written`, `exists`, `conflict`, `course_not_found`, `lookup_failed`, `store_failed`, `timeout`, `skipped_*`);
  a failure also logs the exception class name, never its text.
- Only with the writer on, the gateway image also needs `psycopg`, `psycopg-binary` and `jsonschema`
  (`libs/moodle_ws` reads its allow-list with it); `libs/moodle_ws` itself uses the standard library
  for HTTP.
- Undo: set `LTI_COURSE_LINK_WRITER` to anything but `true` and restart; rows already written stay and are
  removed with `DELETE FROM shared.course_link WHERE ...` by the operator.

## Not done yet

- Session storage in PostgreSQL, with migrations (ADR 0001 OI-06, OI-07). Until then
  `InMemorySessionStore`; a database store implements the same `SessionStore` protocol.
- No tool calls `csrf_ok` yet; each web API must, on every request that changes something.
- A rate limit on `/lti/login`. Moodle's issuer and client id are public, so a script could fill
  the 10,000 pending logins and push out a real one.
- Every tool allows the same two roles, so the per-tool role check refuses nobody yet.
- A launch from a live Moodle is **not verified**. ADR 0001 is not `Approved`, and its
  implementation is not approved until the lab check is recorded.

## Undo

Remove `libs/lti/gateway`, the gateway lines in `requirements*.txt` and `.env.example`, and the
Moodle tool registration. No database or Moodle data is changed.
