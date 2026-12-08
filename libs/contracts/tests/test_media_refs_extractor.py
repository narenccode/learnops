"""The shared media-reference extractor passes the CK-12 vectors (FR-C-01, B2 `media_refs`).

The vectors are data (`contracts/test-vectors/media-refs.v1.json`); this file runs the real
extractor on every case. Cases the guide has not decided are skipped for the undecided part only.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from contracts.media_refs import extract_media_refs

from .helpers import ROOT

VECTORS: list[dict[str, Any]] = json.loads(
    (ROOT / "contracts" / "test-vectors" / "media-refs.v1.json").read_text(
        encoding="utf-8"
    )
)["cases"]


@pytest.mark.parametrize("case", VECTORS, ids=[case["id"] for case in VECTORS])
def test_extractor_lists_exactly_the_vector_references(case: dict[str, Any]) -> None:
    body = case["body"]
    assert (
        extract_media_refs(body["text"], body["format"])
        == case["expected"]["media_refs"]
    )


def test_an_unknown_format_is_refused() -> None:
    with pytest.raises(ValueError, match="markdown"):
        extract_media_refs("x", "docx")


def test_a_reference_style_image_without_a_definition_is_not_listed() -> None:
    assert extract_media_refs("![Diagram][nowhere]", "markdown") == []


def test_reference_labels_ignore_case_and_collapsed_and_shortcut_forms_work() -> None:
    text = '![A][FIG]\n\n![fig][]\n\n![fig]\n\n[Fig]: media/a.png "Title"\n'
    assert extract_media_refs(text, "markdown") == ["media/a.png"] * 3


def test_a_markdown_inline_image_with_a_title_and_angle_brackets() -> None:
    text = "![A](<media/my pic.png> \"T\") and ![B](media/b.png 'T')"
    assert extract_media_refs(text, "markdown") == ["media/my pic.png", "media/b.png"]


def test_references_come_in_document_order_across_markdown_and_html() -> None:
    text = '<img src="a.png">\n\n![B](b.png)\n\n<audio src="c.mp3"></audio>'
    assert extract_media_refs(text, "markdown") == ["a.png", "b.png", "c.mp3"]


def test_html_tag_and_attribute_case_quotes_and_entities_are_read() -> None:
    text = "<IMG SRC='a.png?x=1&amp;y=2'><video poster=p.png src = \"v.mp4\"></video>"
    assert extract_media_refs(text, "html") == ["a.png?x=1&y=2", "p.png", "v.mp4"]


def test_an_empty_attribute_gives_no_reference() -> None:
    assert extract_media_refs('<img src="  " alt="x"><img src>', "html") == []


def test_srcset_urls_are_separate_entries_without_descriptors() -> None:
    text = '<img srcset="a.png 1x,b.png 2x ,  c.png 100w">'
    assert extract_media_refs(text, "html") == ["a.png", "b.png", "c.png"]


def test_a_data_uri_with_a_comma_stays_one_entry_in_srcset() -> None:
    uri = "data:image/png;base64,iVBORw0KGgo="
    assert extract_media_refs(f'<img srcset="{uri} 2x">', "html") == [uri]


def test_other_attributes_and_elements_are_not_listed() -> None:
    text = '<a href="x.png">x</a><img data-src="y.png"><iframe src="z"></iframe><video src="v.mp4"></video>'
    assert extract_media_refs(text, "html") == ["v.mp4"]


def test_an_attribute_that_does_not_belong_to_the_element_is_not_listed() -> None:
    assert (
        extract_media_refs('<audio poster="p.png"><img poster="q.png">', "html") == []
    )


def test_unfinished_html_does_not_crash() -> None:
    assert isinstance(extract_media_refs('<img src="a.png" <video', "html"), list)


@pytest.mark.parametrize(
    "text",
    [
        "![alt [with] brackets](https://h.invalid/a.png)",
        r"![a \] b](https://h.invalid/a.png)",
        "![paren title](https://h.invalid/a.png (title))",
        r'![x](https://h.invalid/a.png "a \" quote")',
    ],
    ids=["balanced brackets", "escaped bracket", "title in brackets", "escaped quote"],
)
def test_commonmark_alt_text_and_title_forms_are_images(text: str) -> None:
    assert extract_media_refs(text, "markdown") == ["https://h.invalid/a.png"]


def test_a_reference_style_image_with_brackets_in_the_alt_text() -> None:
    text = "![a [b] c][fig]\n\n[fig]: media/a.png\n"
    assert extract_media_refs(text, "markdown") == ["media/a.png"]


@pytest.mark.parametrize(
    "before",
    [
        "Use the `<script>` tag.",
        "```html\n<style>\n```",
        "~~~\n<!--\n~~~",
        "Write ``<!--`` to start a comment.",
        "    <script>",
    ],
    ids=["span", "backtick fence", "tilde fence", "double backticks", "indented"],
)
def test_code_before_an_image_does_not_hide_it(before: str) -> None:
    text = f'{before}\n\n<img src="https://h.invalid/a.png">\n'
    assert extract_media_refs(text, "markdown") == ["https://h.invalid/a.png"]


def test_a_backtick_in_an_attribute_does_not_hide_or_repeat_an_image() -> None:
    text = '<img alt="`" src="a.png"> and `code`'
    assert extract_media_refs(text, "markdown") == ["a.png"]


def test_a_marked_section_does_not_crash_and_the_next_image_is_read() -> None:
    text = '<![x[ y ]]><img src="a.png">'
    assert extract_media_refs(text, "html") == ["a.png"]
