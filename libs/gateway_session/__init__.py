"""The client a tool behind the LTI gateway uses to read its session (PRD SEC-02)."""

from .client import (
    MESSAGE_CODES,
    ROLES,
    SESSION_COOKIE,
    AccessRefused,
    GatewaySessions,
    Principal,
    SessionSource,
)

__all__ = [
    "MESSAGE_CODES",
    "ROLES",
    "SESSION_COOKIE",
    "AccessRefused",
    "GatewaySessions",
    "Principal",
    "SessionSource",
]
