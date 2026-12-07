"""User-facing messages of the grading module, all in one place (PRD UI-05, UI-07).

A message never repeats a learner's text: it may hold personal data or a secret pasted by mistake.
"""

from __future__ import annotations

from typing import Final

NOT_DEFINED_HTML_ELEMENT: Final = (
    "The online text uses HTML other than paragraphs and line breaks, which the submission rules "
    "(B1.5) do not define yet, so it was not read. Grade this submission in Moodle."
)
NOT_DEFINED_CHARACTER_REFERENCE: Final = (
    "The online text holds an HTML character reference (such as &amp;), which the submission rules "
    "(B1.5) do not define yet, so it was not read. Grade this submission in Moodle."
)
NOT_DEFINED_REPORT_FILE_SPACE: Final = (
    "The report file holds a no-break space, which the word-count rule (B1.3) does not define for "
    "files yet, so it was not read. Grade this submission in Moodle."
)
UNKNOWN_ONLINETEXT_FORMAT: Final = (
    "The online text format must be 'plain' or 'html'. Pass the format Moodle gave."
)
