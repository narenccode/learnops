from typing import Any

import pytest

from video.snippet import messages
from video.snippet.core import SnippetRefused, build, snippet_for

BASE = "https://media.lab.invalid/"
FOLDER = "courses/intro/01-basics/02-welcome"


class Database:
    def __init__(self, row: tuple[str, ...] | None) -> None:
        self.row, self.params = row, None  # type: ignore[var-annotated]

    def execute(self, query: str, params: Any) -> "Database":
        self.params = params
        return self

    def fetchone(self) -> tuple[str, ...] | None:
        return self.row


def ask(row: tuple[str, ...] | None) -> Any:
    return snippet_for(Database(row), "id", iss="iss", context_id="7", base_url=BASE)


def test_an_approved_lesson_gets_its_path_and_a_video_with_captions() -> None:
    snippet = ask(("intro", "01-basics/02-welcome", "ready", "approved"))
    assert snippet.path == FOLDER
    assert f'src="https://media.lab.invalid/{FOLDER}/720p.mp4"' in snippet.html
    assert f'src="https://media.lab.invalid/{FOLDER}/captions.en.vtt"' in snippet.html
    assert 'kind="captions"' in snippet.html


def test_the_player_has_a_pixel_width_because_moodles_player_ignores_a_percentage() -> (
    None
):
    """On the lab (22 Dec 2026) Moodle's Video.js player shrank a `width="100%"` video to about
    125 px; `width="720"` gave a normal size. The maximum keeps a narrow column from overflowing."""
    html = build(FOLDER, BASE).html
    assert 'width="720"' in html
    assert 'style="max-width:100%"' in html
    assert 'width="100%"' not in html


@pytest.mark.parametrize(
    ("row", "message"),
    [
        (None, messages.NOT_FOUND),
        (("intro", "01-a/02-b", "processing", "draft"), messages.NOT_READY),
        (("intro", "01-a/02-b", "ready", "draft"), messages.NOT_APPROVED),
    ],
)
def test_no_snippet_before_approval_or_for_another_course(
    row: tuple[str, ...] | None, message: str
) -> None:
    with pytest.raises(SnippetRefused) as seen:
        ask(row)
    assert str(seen.value) == message


def test_the_lesson_is_looked_up_within_the_course() -> None:
    database = Database(None)
    with pytest.raises(SnippetRefused):
        snippet_for(database, "id", iss="iss", context_id="7", base_url=BASE)
    assert database.params == ("id", "iss", "7")


@pytest.mark.parametrize(
    "base",
    [
        "",
        "http://media.lab.invalid",
        "https://",
        "https://h/?a=1",
        "https://user:made-up@h.invalid",
        "https://user@h.invalid",
        "https://:made-up@h.invalid",
        "https://@h.invalid",
    ],
)
def test_only_a_plain_https_base_is_used(base: str) -> None:
    with pytest.raises(SnippetRefused):
        build(FOLDER, base)


def test_a_base_address_cannot_break_out_of_the_attribute() -> None:
    assert '"><script>' not in build(FOLDER, 'https://h.invalid/"><script>').html
