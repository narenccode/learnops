"""The activities a criterion or unlock rule can name, looked up inside one model only.

A `cmid` has meaning only in its own model (decision 0003 #4), so nothing here crosses models.
"""

from collections.abc import Iterator, Mapping
from typing import Any

from .items import Entry, entries


class Activities:
    def __init__(self, model: Mapping[str, Any]) -> None:
        found = [entry for entry in entries(model) if entry.kind is not None]
        self.by_cmid: dict[int, Entry] = {entry.data["cmid"]: entry for entry in found}
        self.idnumbers = {entry.item.idnumber for entry in found}

    def dangling(self, criterion: Mapping[str, Any]) -> list[str]:
        """The references the criterion holds that no activity has. Absent is not dangling."""
        cmid, idnumber = criterion.get("cmid"), criterion.get("idnumber")
        missing: list[str] = []
        if idnumber is not None and idnumber not in self.idnumbers:
            missing.append(f"'{idnumber}'")
        if cmid is not None and cmid not in self.by_cmid:
            missing.append(f"course module {cmid}")
        return missing


def criteria_sets(
    model: Mapping[str, Any],
) -> Iterator[tuple[str | None, list[Mapping[str, Any]]]]:
    """(badge name, criteria); the name is None for course completion. Nulls are left out."""
    completion = model.get("course_completion")
    if completion is not None:
        yield None, completion["criteria"]
    for badge in model.get("badges") or []:
        yield badge["name"], badge["criteria"]
