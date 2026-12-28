"""Small helpers that write Moodle backup XML (decision 0028).

Moodle writes `$@NULL@$` for a missing value, an empty element for an empty text, and indents
by two spaces. This module does the same, so each file reads like the ones a real backup holds.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from collections.abc import Iterable

NULL = "$@NULL@$"

# What XML 1.0 cannot hold: control characters other than tab, line feed and carriage return,
# lone surrogates, and the two non-characters at the end of the first plane.
_UNWRITABLE = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def unwritable_character(text: str) -> int | None:
    """The code point of the first character XML cannot hold, or None."""
    found = _UNWRITABLE.search(text)
    return ord(found.group()) if found else None


def el(
    tag: str, *children: ET.Element, text: object = None, **attrs: object
) -> ET.Element:
    """An element with child elements or text. `None` as text writes Moodle's NULL marker."""
    node = ET.Element(tag, {key: str(value) for key, value in attrs.items()})
    if children:
        node.extend(children)
    else:
        node.text = NULL if text is None else str(text)
    return node


def fields(
    tag: str, pairs: Iterable[tuple[str, object]], **attrs: object
) -> ET.Element:
    """An element whose children are `name = value` pairs, in the order given."""
    return el(tag, *(el(name, text=value) for name, value in pairs), **attrs)


def empty(tag: str, **attrs: object) -> ET.Element:
    """An element that has no content, written as `<tag></tag>`."""
    node = ET.Element(tag, {key: str(value) for key, value in attrs.items()})
    node.text = ""
    return node


def container(tag: str, *children: ET.Element) -> ET.Element:
    """A list element. With no children it is still written, because Moodle expects it."""
    node = ET.Element(tag)
    node.extend(children)
    return node


def to_bytes(root: ET.Element) -> bytes:
    ET.indent(root, space="  ")
    body = ET.tostring(root, encoding="unicode", short_empty_elements=False)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{body}\n'.encode()
