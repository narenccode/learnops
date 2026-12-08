"""Shared contract library (PRD EXT-09): validators for the documents in `contracts/`.

Not to be confused with the repository folder `contracts/` (schemas and examples), which holds data,
not Python. Modules import this library; they never copy its code.

Public API: `validate_package` with `DirectorySource` (a package folder; `PackageSource` and
`FileState` describe any other source), `validate_course_document` (a parsed course.yaml),
`ValidationConfig`, `ConfigError`, `ValidationReport` and `Issue`. For the lesson files of PRD B6.2:
`validate_chapters`, `validate_slides`, `validate_cues`, `readable_cues`, `cue_is_required` and
`check_within_duration`. For the B2 course model: `validate_course_model` (a parsed model: schema
plus time zone), `site_timezone` (reads SITE_TIMEZONE from a mapping), `timezone_issues` and
`is_known_timezone`. For the B1.3 marking table: `parse_check_cell` (one `Check` cell) and
`read_marking_table` (a strict reader of the exact table form), with `Check`, `CheckCell`,
`CheckProblem`, `Criterion`, `MarkingTable`, `TableProblem` and `KNOWN_CHECKS`; for its HTML form,
`render_marking_table_html` (with `RenderedTable`) and `read_marking_table_html`. For B2
`media_refs`: `extract_media_refs` (the one shared extractor).
"""

from .config import ConfigError, ValidationConfig
from .lesson_files import (
    check_within_duration,
    cue_is_required,
    readable_cues,
    validate_chapters,
    validate_cues,
    validate_slides,
)
from .marking_table import (
    KNOWN_CHECKS,
    Check,
    CheckCell,
    CheckProblem,
    Criterion,
    MarkingTable,
    TableProblem,
    parse_check_cell,
    read_marking_table,
)
from .marking_table_html import (
    RenderedTable,
    read_marking_table_html,
    render_marking_table_html,
)
from .media_refs import extract_media_refs
from .report import Issue, ValidationReport
from .source import DirectorySource, FileState, PackageSource
from .timezones import is_known_timezone, site_timezone, timezone_issues
from .validate import validate_course_document, validate_course_model, validate_package

__all__ = [
    "KNOWN_CHECKS",
    "Check",
    "CheckCell",
    "CheckProblem",
    "ConfigError",
    "Criterion",
    "DirectorySource",
    "FileState",
    "Issue",
    "MarkingTable",
    "PackageSource",
    "RenderedTable",
    "TableProblem",
    "ValidationConfig",
    "ValidationReport",
    "check_within_duration",
    "cue_is_required",
    "extract_media_refs",
    "is_known_timezone",
    "parse_check_cell",
    "readable_cues",
    "read_marking_table",
    "read_marking_table_html",
    "render_marking_table_html",
    "site_timezone",
    "timezone_issues",
    "validate_chapters",
    "validate_course_document",
    "validate_course_model",
    "validate_cues",
    "validate_package",
    "validate_slides",
]
