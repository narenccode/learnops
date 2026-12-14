"""An audit entry and the rules it must meet before the database sees it (PRD OPS-06, decision 0024 item 6).

The table already refuses some bad rows. These checks repeat those rules in the caller's language, so a
mistake is reported before a connection is used, and add the limits the table does not have: sizes,
characters, and `object_ids` that hold identifiers only, never names or content.
"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from audit_log import messages

MAX_ACTOR = 255
MAX_ISSUER = 2048
MAX_CONTEXT_ID = 255
MAX_OBJECT_KEYS = 20
MAX_OBJECT_TEXT = 128
BIGINT_MIN = -(2**63)
BIGINT_MAX = 2**63 - 1
SYSTEM_PREFIX = "system:"

MODULE = re.compile(r"[a-z][a-z0-9_]{0,99}")
ACTION = re.compile(r"[a-z][a-z0-9_.-]{0,99}")
SYSTEM_ACTOR = re.compile(r"system:[A-Za-z0-9._-]{1,200}")
OBJECT_KEY = re.compile(r"[a-z][a-z0-9_]{0,63}")
OBJECT_TEXT = re.compile(r"[A-Za-z0-9._:/-]{1,128}")


class AuditError(Exception):
    """The entry was not written. The message holds no value, identifier or database text."""


class InvalidEntryError(AuditError, ValueError):
    """The entry breaks a rule; nothing was sent to the database."""


@dataclass(frozen=True)
class AuditEntry:
    module: str
    actor: str
    action: str
    iss: str | None = None
    lti_context_id: str | None = None
    object_ids: Mapping[str, str | int] = field(default_factory=dict)


def _text(value: Any, longest: int) -> str:
    """A non-empty string of at most `longest` characters, without control, format, unassigned,
    private-use or surrogate characters, or line and paragraph separators."""
    if (
        not isinstance(value, str)
        or not 0 < len(value) <= longest
        # C*: control, direction and zero-width characters; Zl, Zp: line and paragraph separators.
        or any(
            unicodedata.category(char)[0] == "C"
            or unicodedata.category(char) in ("Zl", "Zp")
            for char in value
        )
    ):
        raise InvalidEntryError(messages.BAD_TEXT)
    return value


def _check_actor(actor: Any) -> bool:
    """True for a system worker, False for a person. Refuses anything else."""
    text = _text(actor, MAX_ACTOR)
    if text.startswith(SYSTEM_PREFIX):
        if not SYSTEM_ACTOR.fullmatch(text):
            raise InvalidEntryError(messages.BAD_ACTOR)
        return True
    return False


def _check_object_ids(object_ids: Any) -> None:
    if not isinstance(object_ids, Mapping) or len(object_ids) > MAX_OBJECT_KEYS:
        raise InvalidEntryError(messages.BAD_OBJECT_IDS)
    for key, value in object_ids.items():
        if not isinstance(key, str) or not OBJECT_KEY.fullmatch(key):
            raise InvalidEntryError(messages.BAD_OBJECT_IDS)
        is_integer = isinstance(value, int) and not isinstance(value, bool)
        if is_integer and BIGINT_MIN <= value <= BIGINT_MAX:
            continue
        if isinstance(value, str) and OBJECT_TEXT.fullmatch(value):
            continue
        raise InvalidEntryError(messages.BAD_OBJECT_IDS)


def check(entry: AuditEntry) -> None:
    """Raise `InvalidEntryError` unless the entry may be written."""
    if not isinstance(entry.module, str) or not MODULE.fullmatch(entry.module):
        raise InvalidEntryError(messages.BAD_MODULE)
    if not isinstance(entry.action, str) or not ACTION.fullmatch(entry.action):
        raise InvalidEntryError(messages.BAD_ACTION)
    is_system = _check_actor(entry.actor)
    if entry.iss is not None:
        _text(entry.iss, MAX_ISSUER)
    if entry.lti_context_id is not None:
        _text(entry.lti_context_id, MAX_CONTEXT_ID)
    if entry.lti_context_id is not None and entry.iss is None:
        raise InvalidEntryError(messages.ISSUER_NEEDED)
    if not is_system and entry.iss is None:
        raise InvalidEntryError(messages.ISSUER_NEEDED)
    _check_object_ids(entry.object_ids)
