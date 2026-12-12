"""Ask the LTI gateway who a session cookie belongs to (PRD SEC-02, EXT-07).

A module does no LTI itself: the gateway in `libs/lti/gateway` verifies the launch and keeps the
session. This client asks `GET /lti/session?tool=<tool>` with the cookie and checks the answer again.
It returns codes, not sentences: each module writes its own user-facing messages.
"""

from lti_session.client import (
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
    SessionSource,
)

__all__ = [
    "SESSION_COOKIE",
    "AccessRefused",
    "GatewaySessions",
    "Principal",
    "SessionSource",
]
