"""The sections and activities of a model, in course order, and how messages name them."""

from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from .. import messages
from .result import Item

PROTECTED = ("final-project", "course-feedback")  # PRD B1.4


@dataclass(frozen=True)
class Entry:
    item: Item
    data: Mapping[str, Any]
    kind: str | None  # the activity type; None for a section

    @property
    def title(self) -> str:
        """The title, or words that stand in for a missing one."""
        if self.item.title:
            return self.item.title
        if self.kind is None:
            return messages.SECTION.format(number=self.item.section)
        return messages.UNTITLED.format(type=self.kind)

    @property
    def name(self) -> str:
        """Title and idnumber; title and section number when there is no idnumber (§3.4)."""
        if self.kind is None:
            template = messages.NAMED_SECTION if self.item.title else messages.SECTION
            named = template.format(number=self.item.section, title=self.item.title)
            if self.item.idnumber is None:
                return named
            return messages.WITH_IDNUMBER.format(
                name=named, idnumber=self.item.idnumber
            )
        if self.item.idnumber is None:
            return messages.IN_SECTION.format(name=self.title, number=self.item.section)
        return messages.WITH_IDNUMBER.format(
            name=self.title, idnumber=self.item.idnumber
        )


def entries(model: Mapping[str, Any]) -> Iterator[Entry]:
    for section in model["sections"]:
        number: int = section["number"]
        yield _entry(number, section, None)
        for activity in section["activities"]:
            yield _entry(number, activity, activity["type"])


def activities(model: Mapping[str, Any], kind: str) -> Iterator[Entry]:
    return (entry for entry in entries(model) if entry.kind == kind)


def _entry(number: int, data: Mapping[str, Any], kind: str | None) -> Entry:
    item = Item(section=number, idnumber=data.get("idnumber"), title=data.get("title"))
    return Entry(item=item, data=data, kind=kind)
