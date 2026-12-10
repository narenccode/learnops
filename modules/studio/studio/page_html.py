"""A Page or Assignment body (Markdown) as safe HTML (PRD FR-S-05, SEC-05; Studio design §9).

Raw HTML is allowed in a body, and a package can come from anyone, so the result is cleaned
against an allow-list (nh3). What the cleaning takes out is listed, so that nothing disappears
without the mentor knowing. The list is a help for people; the safety rests on nh3 alone.

Media addresses stay as written (C-08). The marking table is not rendered from Markdown but by the
shared B1.3 renderer, and put in after the cleaning, which would strip its attribute and comments.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from html.parser import HTMLParser

import nh3
from markdown_it import MarkdownIt

from contracts import TableProblem, read_marking_table, render_marking_table_html
from contracts.marking_table import END_MARKER, START_MARKER

from . import messages

_PLAIN_TAGS = (
    "h1 h2 h3 h4 h5 h6 p br hr blockquote pre ul li em strong b i u s del sub sup kbd "
    "div span table caption thead tbody tfoot tr figure figcaption dl dt dd"
).split()
_ATTRIBUTES: dict[str, set[str]] = {
    **{tag: set() for tag in _PLAIN_TAGS},
    "a": {"href", "title"},
    "img": {"src", "srcset", "alt", "title", "width", "height"},
    "video": {"src", "poster", "controls", "width", "height", "preload"},
    "audio": {"src", "controls", "preload"},
    "source": {"src", "srcset", "type"},
    "track": {"src", "kind", "srclang", "label", "default"},
    "code": {"class"},
    "ol": {"start"},
    "th": {"style", "colspan", "rowspan", "scope"},
    "td": {"style", "colspan", "rowspan"},
}
_ADDRESSES = ("href", "src", "poster")
_SCHEMES = ("http", "https", "mailto")
_SCHEME = re.compile(r"([a-z][a-z0-9+.-]*):", re.IGNORECASE)
_IGNORED_BY_BROWSERS = re.compile(r"[\x00-\x20]")
_DATA_IMAGE = re.compile(r"data:image/(png|jpeg|gif|webp)[;,]", re.IGNORECASE)
# What Markdown itself writes for a code fence's language and a table column's alignment.
_VALUES = {
    "class": re.compile(r"language-[\w+#.-]+"),
    "style": re.compile(r"text-align:(left|center|right)"),
}
_LINE_END = re.compile(r"\r\n|\r|\n")
_SLOT = "learnops-marking-table-slot"


@dataclass(frozen=True)
class RenderedPage:
    """`problems` are marking-table errors; `removed` names what the cleaning took out."""

    html: str
    problems: tuple[TableProblem, ...] = ()
    removed: tuple[str, ...] = ()


def render_page(body: str, *, assignment_points: int | None = None) -> RenderedPage:
    """The HTML of one body. Give `assignment_points` for a graded assignment: its body must
    then hold a B1.3 marking table that adds up to them. A wrong table is shown as written and
    reported in `problems`; a build must not use such a result."""
    table_html, slot, problems = None, "", []
    if assignment_points is not None:
        rendered = render_marking_table_html(
            read_marking_table(body), assignment_points
        )
        if rendered.html is None:
            assert rendered.problem is not None  # RenderedTable gives one or the other
            problems.append(rendered.problem)
        else:
            table_html = rendered.html
            body, slot = _cut_out_table(body)

    markdown = MarkdownIt("commonmark", {"html": True}).enable("table")
    raw = markdown.render(body)
    html = nh3.clean(
        raw,
        tags=set(_ATTRIBUTES),
        clean_content_tags={"script", "style"},
        attributes=_ATTRIBUTES,
        attribute_filter=_kept_value,
        url_schemes={*_SCHEMES, "data"},  # `data:` is narrowed to images by the filter
    )

    if table_html is not None:
        paragraph = f"<p>{slot}</p>"
        if paragraph in html:
            html = html.replace(paragraph, table_html.rstrip("\n"))
        else:
            message, hint = messages.PAGE_TABLE_HIDDEN
            problems.append(TableProblem("table_hidden", message, hint))
    return RenderedPage(html, tuple(problems), _removed(raw))


def _cut_out_table(body: str) -> tuple[str, str]:
    """The body with the marked table replaced by one placeholder paragraph. The body is kept
    in one piece so that links defined after the table still work."""
    slot = _SLOT
    while slot in body:
        slot += "-x"
    lines = _LINE_END.split(body)
    trimmed = [line.strip(" \t") for line in lines]
    start, end = trimmed.index(START_MARKER), trimmed.index(END_MARKER)
    return "\n".join([*lines[:start], "", slot, "", *lines[end + 1 :]]), slot


def _kept_value(tag: str, attribute: str, value: str) -> str | None:
    """The value of an allowed attribute, or None to drop it."""
    if attribute in _ADDRESSES:
        scheme = _scheme(value)
        if scheme == "data":
            image = tag == "img" and attribute == "src"
            return value if image and _DATA_IMAGE.match(value) else None
        return value if scheme in (None, *_SCHEMES) else None
    if attribute in _VALUES:
        return value if _VALUES[attribute].fullmatch(value) else None
    return value


def _scheme(address: str) -> str | None:
    found = _SCHEME.match(_IGNORED_BY_BROWSERS.sub("", address))
    return found.group(1).lower() if found else None


class _Removed(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: dict[str, None] = {}  # in order, each once

    def parse_html_declaration(self, i: int) -> int:
        # `<![...` raises AssertionError in the standard parser; a browser reads it as a comment.
        if self.rawdata.startswith("<![", i):
            return self.parse_bogus_comment(i)
        return super().parse_html_declaration(i)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag not in _ATTRIBUTES:
            self.found[f"<{tag}>"] = None
            return
        for name, value in attrs:
            if name == "rel" and tag == "a":
                continue  # replaced by the safe one
            if name not in _ATTRIBUTES[tag]:
                self.found[f"{name} attribute"] = None
            elif _kept_value(tag, name, value or "") is None:
                what = (
                    f"{_scheme(value or '')}: address"
                    if name in _ADDRESSES
                    else f"{name} attribute"
                )
                self.found[what] = None


def _removed(html: str) -> tuple[str, ...]:
    parser = _Removed()
    parser.feed(html)
    parser.close()
    return tuple(parser.found)
