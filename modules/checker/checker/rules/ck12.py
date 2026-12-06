"""CK-12: media referenced by a full fixed URL (checker design §3.4a; PRD C-08, B2 `media_refs`)."""

from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, entries
from .result import Result, State

RULE = "CK-12"
# The guide's list: http://, https:// and a protocol-relative //host/. Other schemes are an open
# decision (decision 0003, section 3), so they are not flagged here.
FULL_URL_PREFIXES = ("http://", "https://", "//")


def is_full_url(reference: str) -> bool:
    return reference.strip().lower().startswith(FULL_URL_PREFIXES)


def ck12(model: Mapping[str, Any]) -> list[Result]:
    return [_judge(entry) for entry in entries(model) if entry.kind is not None]


def _judge(entry: Entry) -> Result:
    references = entry.data.get("media_refs")
    if references is None:
        return Result(
            RULE,
            State.NOT_CHECKED,
            entry.item,
            messages.CK12_ABSENT.format(name=entry.name),
            reason_code="media_refs_absent",
        )
    flagged = [ref for ref in references if is_full_url(ref)]
    if not flagged:
        return Result(RULE, State.PASS, entry.item)
    return Result(
        RULE,
        State.FINDING,
        entry.item,
        messages.CK12_FINDING.format(name=entry.name, urls=", ".join(flagged)),
        messages.CK12_FIX,
    )
