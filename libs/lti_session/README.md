# LTI session client (`libs/lti_session`)

For a module behind the LTI gateway (`libs/lti/gateway`): turn the session cookie into who is asking.

```python
from lti_session import SESSION_COOKIE, AccessRefused, GatewaySessions

sessions = GatewaySessions("http://gateway:8000", "video", timeout_seconds=5)
who = sessions.session(request.cookies[SESSION_COOKIE])   # Principal: iss, sub, role, context_id
```

Only mentors and administrators are returned; a learner is refused (EXT-07). Refusals raise `AccessRefused`
with a status and a stable code; each module writes its own messages.

- **Install:** nothing beyond Python 3.12. **Configure:** the caller passes the gateway's address.
- **Check:** `python -m pytest libs/lti_session` (one test serves the real `libs/lti` gateway app on this machine). **Undo:** it keeps no state.
- Course Studio has the same checks in `modules/studio/studio/auth.py`. Moving Studio to this library is a
  follow-up for its owner; until then a change to one should be made in both.
