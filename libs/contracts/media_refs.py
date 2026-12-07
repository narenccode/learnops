"""The shared extractor of embedded-media references (PRD FR-C-01; B2 `media_refs`; CK-12 scope).

One implementation, used by the checker's model builders and by Course Studio. It lists, as
written and in document order, every in-scope reference in an activity body:

* Markdown images, inline `![alt](url "title")` and reference-style `![alt][label]`;
* HTML `img` (src, srcset), `video` (src, poster), `audio` (src), `source` (src, srcset) and
  `track` (src), also when the HTML sits inside a Markdown body.

Each URL of an srcset is its own entry, without its descriptor. Ordinary links, PDF links and
`iframe` embeds are not listed. Whether a reference is a problem is not decided here: CK-12 does that.
Not decided by the guide, so not handled: Markdown inside code spans or fences, and nested
parentheses in an inline image address.
"""

from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser

from . import messages

FORMATS = ("markdown", "html")

# element -> attributes whose value is one reference; SRCSET_ATTRIBUTES hold a list of them.
URL_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "img": ("src",),
    "video": ("src", "poster"),
    "audio": ("src",),
    "source": ("src",),
    "track": ("src",),
}
SRCSET_ATTRIBUTES: dict[str, tuple[str, ...]] = {
    "img": ("srcset",),
    "source": ("srcset",),
}

# Alt text may hold escaped brackets and one level of balanced ones; a title may be in "", '' or ().
_ALT = r"(?:\\.|\[(?:\\.|[^\[\]\\])*\]|[^\[\]\\])*"
_TITLE = r"(?:\"(?:\\.|[^\"\\])*\"|'(?:\\.|[^'\\])*'|\((?:\\.|[^()\\])*\))"
_INLINE = re.compile(rf"!\[{_ALT}\]\(\s*(?:<([^>\n]*)>|([^\s)]*))(?:\s+{_TITLE})?\s*\)")
_REFERENCE = re.compile(rf"!\[({_ALT})\](?:\[([^\]]*)\])?(?![\[(])")
_DEFINITION = re.compile(
    r"^ {0,3}\[([^\]\n]+)\]:[ \t]*(?:<([^>\n]*)>|(\S+))", re.MULTILINE
)

# Markdown code: a fence, an indented line, or a span closed by an equal run of backticks in the
# same paragraph.
_CODE = re.compile(
    r"^ {0,3}(?P<fence>`{3,}|~{3,})[^\n]*(?:\n.*?)??(?:^ {0,3}(?P=fence)[`~]*[ \t]*$|\Z)"
    r"|^(?: {4}|\t)[^\n]*"
    r"|(?<![`\\])(?P<ticks>`+)(?!`)(?:(?!\n[ \t]*\n).)*?(?<!`)(?P=ticks)(?!`)",
    re.MULTILINE | re.DOTALL,
)


def extract_media_refs(text: str, body_format: str) -> list[str]:
    """In-scope media references of one body, as written, in document order."""
    if body_format not in FORMATS:
        raise ValueError(messages.MEDIA_REFS_FORMAT.format(formats=", ".join(FORMATS)))
    found = _html_refs(text)
    if body_format == "markdown":
        found += _hidden_by_code(text, found)
        found += _markdown_refs(text)
    found.sort(key=lambda pair: pair[0])  # stable: equal positions keep their order
    return [ref for _, ref in found]


def _hidden_by_code(text: str, found: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """References the HTML pass lost because `<script>`, `<style>` or `<!--` written as code
    made it skip what follows. Only adds: a wrong guess about what is code loses nothing."""
    plain = _CODE.sub(lambda match: match.group().replace("<", " "), text)
    return list((Counter(_html_refs(plain)) - Counter(found)).elements())


def _markdown_refs(text: str) -> list[tuple[int, str]]:
    found = [
        (match.start(), (match.group(1) or match.group(2) or "").strip())
        for match in _INLINE.finditer(text)
    ]
    definitions = {
        _label(match.group(1)): match.group(2) or match.group(3)
        for match in _DEFINITION.finditer(text)
    }
    for match in _REFERENCE.finditer(text):
        label = match.group(2) if match.group(2) else match.group(1)
        address = definitions.get(_label(label))
        if address:
            found.append((match.start(), address))
    return [(position, ref) for position, ref in found if ref]


def _label(label: str) -> str:
    return " ".join(label.split()).casefold()


class _MediaParser(HTMLParser):
    def __init__(self, text: str) -> None:
        super().__init__(convert_charrefs=True)
        self.found: list[tuple[int, str]] = []
        self._line_starts = [0]
        for line in text.splitlines(keepends=True):
            self._line_starts.append(self._line_starts[-1] + len(line))

    def parse_html_declaration(self, i: int) -> int:
        # `<![...` raises AssertionError in the standard parser; a browser reads it as a comment.
        if self.rawdata.startswith("<![", i):
            return self.parse_bogus_comment(i)
        return super().parse_html_declaration(i)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        line, column = self.getpos()
        position = self._line_starts[min(line - 1, len(self._line_starts) - 1)] + column
        for name, value in attrs:  # in the order written, so document order holds
            if value is None:
                continue
            if name in URL_ATTRIBUTES.get(tag, ()) and value.strip():
                self.found.append((position, value.strip()))
            elif name in SRCSET_ATTRIBUTES.get(tag, ()):
                self.found += [(position, url) for url in srcset_urls(value)]


def _html_refs(text: str) -> list[tuple[int, str]]:
    parser = _MediaParser(text)
    parser.feed(text)
    parser.close()
    return parser.found


def srcset_urls(value: str) -> list[str]:
    """The URLs of an srcset, following the HTML rules: a URL is a run without spaces, so a
    `data:` address that holds a comma stays whole; a trailing comma ends a URL with no descriptor."""
    urls: list[str] = []
    position, size = 0, len(value)
    while position < size:
        while position < size and (value[position].isspace() or value[position] == ","):
            position += 1
        start = position
        while position < size and not value[position].isspace():
            position += 1
        url = value[start:position]
        if not url:
            break
        if url.endswith(","):
            url = url.rstrip(",")
        else:
            depth = 0  # skip the descriptor up to the next comma outside brackets
            while position < size and not (value[position] == "," and depth == 0):
                depth += {"(": 1, ")": -1}.get(value[position], 0)
                position += 1
        if url:
            urls.append(url)
    return urls
