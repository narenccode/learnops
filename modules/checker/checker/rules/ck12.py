"""CK-12: media referenced by a full fixed URL (checker design §3.4a; PRD C-08, B2 `media_refs`)."""

import re
from collections.abc import Mapping
from typing import Any

from .. import messages
from .items import Entry, entries
from .result import Result, State

RULE = "CK-12"
# Decided by the guide (issue #112, comment 7439377092, 5 December 2026): every URI scheme except
# `data:` is a fixed location (PRD C-08), and so is a protocol-relative `//host/` reference.
_SCHEME = re.compile(r"[a-z][a-z0-9+.\-]*:", re.IGNORECASE)


def is_full_url(reference: str) -> bool:
    # Browsers drop tabs and line breaks inside an address.
    text = re.sub(r"[\t\r\n]", "", reference).strip()
    if text.replace("\\", "/").startswith("//"):  # browsers read `\\host` like `//host`
        return True
    scheme = _SCHEME.match(text)
    return scheme is not None and scheme.group().lower() != "data:"


def shown_address(reference: str) -> str:
    """The address without query or fragment, which can hold an access token (never reported)."""
    return re.split(r"[?#]", reference, maxsplit=1)[0]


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
        messages.CK12_FINDING.format(
            name=entry.name, urls=", ".join(map(shown_address, flagged))
        ),
        messages.CK12_FIX,
    )
