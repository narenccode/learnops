"""The fixed-helpers step of a sandbox check job (FR-G-02, FR-G-04; design §9.2.2 step 5).

This runs on the sandbox worker, outside the execution container. It asks the two fixed helper programs
(`file_check_helper`, `fingerprint_helper`) to read the cloned repository through an injected `run`
(the worker's `docker exec`), and turns their answers into what `grading.sandbox_submit` takes: one
result per fixed check, the scrubbed README excerpt and the code fingerprint. No learner code runs here:
the helpers only read. `command` checks are not run here (design step 6); their keys are returned as
`pending`.

Everything the helpers print is untrusted, because it is made from a learner's repository. An answer that
is not exactly the expected shape is never repaired and never partly used: every fixed check becomes
`error` / `helper_failed`, and a fingerprint becomes `not_checked`, so a damaged answer is never read as
a pass or as "no similarity". The evidence is fixed wording with the check's own argument from the marking
table, never text from a helper's answer. The README excerpt is scrubbed and capped again here.

It starts no process itself and touches no file, so it can be tested with a fake `run`.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from .. import messages
from ..excerpts import excerpt
from ..similarity.code_fingerprint import code_method_version
from ..similarity.fingerprint import Fingerprint, FingerprintError, Method
from .fingerprint_helper import MAX_VALUE_BYTES, _value_bytes

FILE_HELPER: Final = "grading.sandbox.file_check_helper"
FINGERPRINT_HELPER: Final = "grading.sandbox.fingerprint_helper"
_REASON: Final = re.compile(r"[a-z][a-z0-9_]{0,63}")
_NUMBER: Final = re.compile(r"[0-9]{1,9}")
EVIDENCE_MAX: Final = 500  # the submit function's limit
MAX_DURATION_MS: Final = 9_999_999  # and its limit for a duration
FIXED_NAMES: Final = ("repo_file", "readme_sections", "word_count")


@dataclass(frozen=True)
class ExecResult:
    """What running a program in the execution container gave: its exit status (None if it was killed
    or timed out) and what it printed."""

    exit_code: int | None
    stdout: bytes
    timed_out: bool = False


Run = Callable[[Sequence[str], float], ExecResult]


@dataclass(frozen=True)
class FixedSettings:
    folder: str  # the repository's path inside the container
    k: int
    window: int
    excerpt_chars: int  # GRADING_EXCERPT_MAX_CHARS_README
    timeout_s: float = (
        60.0  # proposed; the worker's per-step budget (§9.2.5) may lower it
    )
    max_output_bytes: int = (
        1_048_576  # proposed; a fingerprint is at most 262,144 bytes
    )
    python: tuple[str, ...] = ("python", "-I", "-m")


@dataclass(frozen=True)
class FixedOutcome:
    results: tuple[dict[str, Any], ...]  # in the submit function's shape
    readme: dict[str, Any] | None  # {"text", "truncated"}, scrubbed and capped, or None
    fingerprint: dict[str, Any]  # {"method_version", "status", "value"}
    pending: tuple[str, ...]  # keys of the `command` checks, for the later step


def _elapsed_ms(start: float, end: float) -> int:
    return max(0, min(MAX_DURATION_MS, round((end - start) * 1000)))


def _json(
    done: ExecResult, limit: int, ok_codes: tuple[int, ...]
) -> dict[str, Any] | None:
    """The helper's answer as an object, or None when it timed out, exited oddly, printed too much or
    printed anything but one JSON object."""
    if done.timed_out or done.exit_code not in ok_codes or len(done.stdout) > limit:
        return None
    try:
        loaded = json.loads(done.stdout.decode("utf-8"))
    except (UnicodeDecodeError, ValueError, RecursionError):
        return None
    return loaded if isinstance(loaded, dict) else None


@dataclass(frozen=True)
class _Row:
    result: str
    reason: str | None
    missing: tuple[str, ...]


def _file_rows(
    document: dict[str, Any],
) -> tuple[dict[str, _Row], dict[str, Any] | None] | None:
    """The file-check answer, strictly: `check` string, `result` in pass/fail/error, `reason` a code
    or None, `missing` a list of strings; and the excerpt `{text, truncated}` or None."""
    rows: dict[str, _Row] = {}
    listed = document.get("checks")
    if not isinstance(listed, list):
        return None
    for item in listed:
        if not isinstance(item, dict):
            return None
        check, result = item.get("check"), item.get("result")
        reason, missing = item.get("reason"), item.get("missing", [])
        if (
            not isinstance(check, str)
            or result not in ("pass", "fail", "error")
            or not (reason is None or isinstance(reason, str))
            or not isinstance(missing, list)
            or not all(isinstance(name, str) for name in missing)
        ):
            return None
        rows[check] = _Row(result, reason, tuple(missing))
    found = document.get("readme_excerpt")
    if found is not None and not (
        isinstance(found, dict)
        and isinstance(found.get("text"), str)
        and isinstance(found.get("truncated"), bool)
    ):
        return None
    return rows, found


def _failed(key: str, ms: int) -> dict[str, Any]:
    return {
        "key": key,
        "result": "error",
        "reason_code": "helper_failed",
        "evidence": messages.CHECK_HELPER_FAILED,
        "duration_ms": ms,
    }


def _row(
    key: str, result: str, reason: str | None, evidence: str, ms: int
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "key": key,
        "result": result,
        "evidence": evidence[:EVIDENCE_MAX],
        "duration_ms": ms,
    }
    if reason is not None:
        row["reason_code"] = reason
    return row


def _file_result(name: str, arg: str, row: _Row, key: str, ms: int) -> dict[str, Any]:
    if row.result == "pass":
        text = (
            messages.CHECK_FILE_FOUND.format(path=arg)
            if name == "repo_file"
            else messages.CHECK_SECTIONS_FOUND
        )
        return _row(key, "pass", None, text, ms)
    if row.result == "fail":
        if name == "repo_file":
            return _row(
                key,
                "fail",
                "file_missing",
                messages.CHECK_FILE_MISSING.format(path=arg),
                ms,
            )
        wanted = {part.strip() for part in arg.split(",")}
        shown = [
            m for m in row.missing if m in wanted
        ]  # only names from the table, never the answer's text
        text = messages.CHECK_SECTIONS_MISSING.format(missing=", ".join(shown) or "?")
        return _row(key, "fail", "sections_missing", text, ms)
    # An error: its reason is passed on only when it is one of the helper's known codes.
    if row.reason == "path_not_allowed":
        return _row(
            key,
            "error",
            "path_not_allowed",
            messages.CHECK_PATH_NOT_ALLOWED.format(path=arg),
            ms,
        )
    if row.reason == "readme_unreadable":
        return _row(
            key, "error", "readme_unreadable", messages.CHECK_README_UNREADABLE, ms
        )
    return _failed(key, ms)


def _word_count(key: str, arg: str | None, words: int | None) -> dict[str, Any]:
    if arg is None or not _NUMBER.fullmatch(arg) or int(arg) < 1:
        return _row(key, "error", "bad_argument", messages.CHECK_BAD_ARGUMENT, 0)
    if words is None:
        return _row(
            key, "error", "report_unavailable", messages.CHECK_REPORT_UNAVAILABLE, 0
        )
    if words < int(arg):
        return _row(
            key,
            "fail",
            "too_few_words",
            messages.CHECK_WORDS_FEW.format(minimum=arg),
            0,
        )
    return _row(key, "pass", None, messages.CHECK_WORDS_ENOUGH.format(minimum=arg), 0)


def _not_checked(method_version: str) -> dict[str, Any]:
    return {"method_version": method_version, "status": "not_checked", "value": {}}


def _fingerprint(
    done: ExecResult, settings: FixedSettings, expected: str
) -> dict[str, Any]:
    document = _json(done, settings.max_output_bytes, (0, 1))
    found = document.get("fingerprint") if document is not None else None
    if not isinstance(found, dict) or found.get("method_version") != expected:
        return _not_checked(expected)
    if found.get("status") != "ok" or not isinstance(found.get("value"), dict):
        return _not_checked(expected)
    try:
        value = Fingerprint.from_json(
            found["value"]
        ).to_json()  # strict, then written out afresh
    except FingerprintError:
        return _not_checked(expected)
    if not value["hashes"] or _value_bytes(value) > MAX_VALUE_BYTES:
        return _not_checked(expected)
    return {"method_version": expected, "status": "ok", "value": value}


def run_fixed_helpers(
    run: Run,
    checks: Sequence[Mapping[str, Any]],
    *,
    word_count: int | None,
    settings: FixedSettings,
    starter_hashes: Sequence[str],
    clock: Callable[[], float] = time.monotonic,
) -> FixedOutcome:
    """Step 5 for one job: `checks` is the payload's list (`key`, `name`, `arg`)."""
    expected = code_method_version(Method(settings.k, settings.window))
    fixed = [c for c in checks if c.get("name") in ("repo_file", "readme_sections")]

    files = [*settings.python, FILE_HELPER, settings.folder]
    for item in fixed:
        flag = "--repo-file" if item["name"] == "repo_file" else "--readme-sections"
        files += [flag, str(item["arg"])]
    files += ["--excerpt-chars", str(settings.excerpt_chars)]
    start = clock()
    done = run(files, settings.timeout_s)
    files_ms = _elapsed_ms(start, clock())
    parsed = (
        _file_rows(document)
        if (document := _json(done, settings.max_output_bytes, (0, 1)))
        else None
    )

    prints = [*settings.python, FINGERPRINT_HELPER, settings.folder]
    prints += ["--k", str(settings.k), "--window", str(settings.window)]
    for digest in starter_hashes:
        prints += ["--starter-hash", digest]
    start = clock()
    printed = run(prints, settings.timeout_s)
    _elapsed_ms(start, clock())

    results: list[dict[str, Any]] = []
    pending: list[str] = []
    for item in checks:
        key, name, arg = str(item["key"]), item.get("name"), item.get("arg")
        if name == "command":
            pending.append(key)
        elif name == "word_count":
            results.append(_word_count(key, arg, word_count))
        elif name in ("repo_file", "readme_sections"):
            row = parsed[0].get(f"{name}:{arg}") if parsed is not None else None
            results.append(
                _failed(key, files_ms)
                if row is None
                else _file_result(str(name), str(arg), row, key, files_ms)
            )
        else:
            results.append(
                _row(
                    key,
                    "error",
                    "unknown_check",
                    messages.CHECK_UNKNOWN.format(name=str(name)[:40]),
                    0,
                )
            )

    readme = None
    if parsed is not None and parsed[1] is not None:
        cut = excerpt(parsed[1]["text"], settings.excerpt_chars)
        readme = {
            "text": cut.text,
            "truncated": cut.truncated or parsed[1]["truncated"],
        }
    return FixedOutcome(
        tuple(results),
        readme,
        _fingerprint(printed, settings, expected),
        tuple(pending),
    )
