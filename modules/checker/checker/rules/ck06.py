"""CK-06: duplicate or invalid idnumber (checker design §3.4; PRD B1.2 rule 6)."""

from collections.abc import Mapping
from typing import Any

from contracts.schema import identifier_pattern

from . import messages
from .items import Entry, entries
from .result import Result, State

RULE = "CK-06"


def ck06(model: Mapping[str, Any]) -> list[Result]:
    """A shared idnumber gives one finding, on its first item, naming every item that has it.

    Items without an idnumber are not judged (guide, issue #232; §12 item 14).
    """
    holders: dict[str, list[Entry]] = {}
    for entry in entries(model):
        if entry.item.idnumber is not None:
            holders.setdefault(entry.item.idnumber, []).append(entry)
    results: list[Result] = []
    for entry in entries(model):
        idnumber = entry.item.idnumber
        if idnumber is None:
            continue
        found: list[str] = []
        sharing = holders[idnumber]
        if len(sharing) > 1 and sharing[0] == entry:
            names = ", ".join(holder.name for holder in sharing)
            found.append(
                messages.CK06_DUPLICATE.format(
                    idnumber=idnumber, count=len(sharing), items=names
                )
            )
        # The B1 pattern is the one definition of the form.
        valid = identifier_pattern().match(idnumber) is not None
        if not valid:
            found.append(
                messages.CK06_INVALID.format(idnumber=idnumber, title=entry.title)
            )
        results.extend(
            Result(RULE, State.FINDING, entry.item, text, messages.CK06_FIX)
            for text in found
        )
        if valid and len(sharing) == 1:
            results.append(Result(RULE, State.PASS, entry.item))
    return results
