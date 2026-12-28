"""Code fingerprints of a repository folder (design §3.1; PRD FR-G-04).

It only reads text. It never runs, imports or evaluates anything from the folder, never follows a
link, and returns hashes, relative paths and line numbers only, never the text. Standard library
and `fingerprint.py` only, so the sandbox image can copy the two files together: this is what runs
inside the container, after its network is removed (design §9.2.2). Nothing calls it on a real
submission until the sandbox exists and its review has passed.

Tokenizing is the same idea for every language (design §3.1): comments are dropped; identifiers,
strings and numbers become the placeholders `ID`, `STR` and `NUM`; keywords and operators are
kept. So renaming, changing a literal or editing a comment does not change the fingerprint, and
changing the structure does. Limits, stated so nobody relies on more: a regular expression
literal in JavaScript is read as operators and words; a template literal is one string whatever it
holds; a language that is not listed is read as plain words, so renaming in it is not seen.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Final

from .fingerprint import (
    Fingerprint,
    FingerprintError,
    Mark,
    Method,
    _marks,
    report_words,
)

# Bump when the tokenizer changes: the hashes change, so the version must say so (design §3.1).
TOKENIZER: Final = "code1"

# Proposed limits, to tune on the lab (design §3.1 names "a size cap" without a number).
MAX_FILE_BYTES: Final = 256 * 1024
MAX_FILES: Final = 2000
MAX_TOTAL_BYTES: Final = 8 * 1024 * 1024

_EXCLUDED_FOLDERS: Final = frozenset(
    {
        ".git", ".hg", ".svn", "node_modules", "vendor", "bower_components", "dist", "build",
        "out", "target", "coverage", "__pycache__", ".venv", "venv", "env", ".tox", ".next",
        ".nuxt", ".idea", ".vscode", ".pytest_cache", ".mypy_cache",
    }
)  # fmt: skip
_LOCK_FILES: Final = frozenset(
    {
        "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "pipfile.lock",
        "composer.lock", "cargo.lock", "gemfile.lock", "go.sum", "uv.lock",
    }
)  # fmt: skip
_EXTENSIONS: Final = {
    ".py": "python",
    ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "javascript", ".tsx": "javascript",
    ".html": "html", ".htm": "html",
    ".css": "css",
}  # fmt: skip

_PYTHON_KEYWORDS: Final = frozenset(
    "False None True and as assert async await break class continue def del elif else except "
    "finally for from global if import in is lambda nonlocal not or pass raise return try while "
    "with yield".split()
)
_JS_KEYWORDS: Final = frozenset(
    "async await break case catch class const continue debugger default delete do else enum "
    "export extends false finally for from function if implements import in instanceof interface "
    "let new null of package private protected public return static super switch this throw true "
    "try typeof undefined var void while with yield as readonly type namespace abstract declare "
    "keyof number string boolean any unknown never".split()
)
_OPERATORS: Final = (
    ">>>=", "===", "!==", "**=", "<<=", ">>=", ">>>", "...", "&&=", "||=", "??=", "//=",
    "==", "!=", "<=", ">=", "=>", "->", "**", "//", "<<", ">>", "&&", "||", "??", "?.", "++",
    "--", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^=", ":=", "<>",
)  # fmt: skip
_STRING_PREFIXES: Final = frozenset({"r", "b", "u", "f", "br", "rb", "fr", "rf", "ur"})
_WORD_START: Final = re.compile(r"[^\W\d]\w*|\$\w*")
_NUMBER: Final = re.compile(r"\d[\w.]*|\.\d[\w.]*")
_CSS_WORD: Final = re.compile(r"-?[^\W\d][\w-]*")
_HTML_NAME: Final = re.compile(r"[^\s/>=\"'<]+")


@dataclass(frozen=True)
class _Language:
    line_comments: tuple[str, ...]
    block_comments: tuple[tuple[str, str], ...]
    quotes: str
    triple_quotes: bool
    template: bool
    keywords: frozenset[str]


_PYTHON = _Language(("#",), (), "'\"", True, False, _PYTHON_KEYWORDS)
_JAVASCRIPT = _Language(("//",), (("/*", "*/"),), "'\"", False, True, _JS_KEYWORDS)


def language_for(path: str) -> str:
    """`python`, `javascript` (also TypeScript), `html`, `css`, or `text` for any other file."""
    return _EXTENSIONS.get(PurePosixPath(path).suffix.lower(), "text")


def code_method_version(method: Method) -> str:
    """What is stored as `method_version` for a code fingerprint: k, window and the tokenizer."""
    return f"{method.version}-{TOKENIZER}"


Token = tuple[str, int]


def tokenize(source: str, language: str) -> list[Token]:
    """The tokens of one file, each with the line it starts on."""
    if language == "python":
        return _scan(source, _PYTHON, 1)
    if language == "javascript":
        return _scan(source, _JAVASCRIPT, 1)
    if language == "html":
        return _scan_html(source)
    if language == "css":
        return _scan_css(source, 1)
    return _scan_text(source)


def _scan_text(source: str) -> list[Token]:
    return [
        ("NUM" if word.isdigit() else word, line) for word, line in report_words(source)
    ]


def _string_end(
    source: str, start: int, quote: str, triple: bool, multiline: bool
) -> int:
    """The index just after the string that starts at `start` (its opening quote), reading no
    further than the end of the line unless the string may span lines."""
    i = start + (3 if triple else 1)
    closing = quote * 3 if triple else quote
    length = len(source)
    while i < length:
        char = source[i]
        if char == "\\":
            i += 2
            continue
        if source.startswith(closing, i):
            return i + len(closing)
        if char == "\n" and not (triple or multiline):
            return i
        i += 1
    return length


def _scan(source: str, spec: _Language, first_line: int) -> list[Token]:
    tokens: list[Token] = []
    line = first_line
    i = 0
    length = len(source)
    while i < length:
        char = source[i]
        if char == "\n":
            line += 1
            i += 1
            continue
        if char.isspace():
            i += 1
            continue
        comment_end = _comment_end(source, i, spec)
        if comment_end is not None:
            line += source.count("\n", i, comment_end)
            i = comment_end
            continue
        if char in spec.quotes or (spec.template and char == "`"):
            triple = spec.triple_quotes and source.startswith(char * 3, i)
            end = _string_end(source, i, char, triple, char == "`")
            tokens.append(("STR", line))
            line += source.count("\n", i, end)
            i = end
            continue
        if char.isdigit() or (char == "." and source[i + 1 : i + 2].isdigit()):
            match = _NUMBER.match(source, i)
            assert match is not None
            tokens.append(("NUM", line))
            i = match.end()
            continue
        word = _WORD_START.match(source, i)
        if word is not None:
            text = word.group()
            after = word.end()
            if (
                spec is _PYTHON
                and text.lower() in _STRING_PREFIXES
                and source[after : after + 1] in ("'", '"')
            ):
                i = after  # the prefix belongs to the string that follows
                continue
            tokens.append((text if text in spec.keywords else "ID", line))
            i = after
            continue
        operator = next((op for op in _OPERATORS if source.startswith(op, i)), char)
        tokens.append((operator, line))
        i += len(operator)
    return tokens


def _comment_end(source: str, i: int, spec: _Language) -> int | None:
    for opener in spec.line_comments:
        if source.startswith(opener, i):
            end = source.find("\n", i)
            return len(source) if end == -1 else end
    for opener, closer in spec.block_comments:
        if source.startswith(opener, i):
            end = source.find(closer, i + len(opener))
            return len(source) if end == -1 else end + len(closer)
    return None


# --- CSS ------------------------------------------------------------------------------------------


def _scan_css(source: str, first_line: int) -> list[Token]:
    """Outside braces every word is a selector (`ID`); inside, property names and keyword values
    stay and numbers, colours and strings become placeholders."""
    tokens: list[Token] = []
    line = first_line
    depth = 0
    i = 0
    length = len(source)
    while i < length:
        char = source[i]
        if char == "\n":
            line += 1
            i += 1
        elif char.isspace():
            i += 1
        elif source.startswith("/*", i):
            end = source.find("*/", i + 2)
            end = length if end == -1 else end + 2
            line += source.count("\n", i, end)
            i = end
        elif char in "'\"":
            end = _string_end(source, i, char, False, False)
            tokens.append(("STR", line))
            i = end
        elif char == "#" and depth > 0:
            match = re.compile(r"#[0-9A-Za-z]+").match(source, i)
            tokens.append(("NUM", line))
            i = match.end() if match else i + 1
        elif char in ".#" and source[i + 1 : i + 2].isalpha():
            match = re.compile(r"[.#][\w-]+").match(source, i)
            assert match is not None
            tokens.append(("ID", line))
            i = match.end()
        elif char == "@" and source[i + 1 : i + 2].isalpha():
            match = re.compile(r"@[\w-]+").match(source, i)
            assert match is not None
            tokens.append((match.group().lower(), line))
            i = match.end()
        elif char.isdigit() or (char == "." and source[i + 1 : i + 2].isdigit()):
            match = _NUMBER.match(source, i)
            assert match is not None
            tokens.append(("NUM", line))
            i = match.end()
        else:
            word = _CSS_WORD.match(source, i)
            if word is not None:
                tokens.append((word.group().lower() if depth > 0 else "ID", line))
                i = word.end()
                continue
            if char == "{":
                depth += 1
            elif char == "}":
                depth = max(0, depth - 1)
            tokens.append((char, line))
            i += 1
    return tokens


# --- HTML -----------------------------------------------------------------------------------------

_BLOCK: Final = re.compile(r"<(script|style)\b[^>]*>(.*?)(?:</\1\s*>|\Z)", re.S | re.I)


def _scan_html(source: str) -> list[Token]:
    """Tag and attribute names are kept, attribute values and text words become placeholders, and
    a `<script>` or `<style>` block is read as JavaScript or CSS."""
    tokens: list[Token] = []
    line = 1
    i = 0
    length = len(source)
    while i < length:
        char = source[i]
        if char == "\n":
            line += 1
            i += 1
        elif char.isspace():
            i += 1
        elif source.startswith("<!--", i):
            end = source.find("-->", i + 4)
            end = length if end == -1 else end + 3
            line += source.count("\n", i, end)
            i = end
        elif char == "<" and source[i + 1 : i + 2] in ("!", "?"):
            end = source.find(">", i)
            end = length if end == -1 else end + 1
            line += source.count("\n", i, end)
            i = end
        elif char == "<" and (
            source[i + 1 : i + 2].isalpha() or source.startswith("</", i)
        ):
            i, line = _html_tag(source, i, line, tokens)
        else:
            end = source.find("<", i)
            end = length if end == -1 else end
            for word, word_line in report_words(source[i:end]):
                tokens.append(("ID", line + word_line - 1))
            line += source.count("\n", i, end)
            i = end if end > i else i + 1
    return tokens


def _html_tag(
    source: str, start: int, line: int, tokens: list[Token]
) -> tuple[int, int]:
    """One tag from `<` to `>`; returns where to go on and the line there."""
    closing = source.startswith("</", start)
    tokens.append(("</" if closing else "<", line))
    i = start + (2 if closing else 1)
    name = _HTML_NAME.match(source, i)
    tag = ""
    if name is not None:
        tag = name.group().lower()
        tokens.append((tag, line))
        i = name.end()
    length = len(source)
    while i < length and source[i] != ">":
        char = source[i]
        if char == "\n":
            line += 1
            i += 1
        elif char.isspace() or char in "/=":
            i += 1
        elif char in "'\"":
            end = _string_end(source, i, char, False, True)
            tokens.append(("STR", line))
            line += source.count("\n", i, end)
            i = end
        else:
            attribute = _HTML_NAME.match(source, i)
            if attribute is None:
                i += 1
                continue
            tokens.append((attribute.group().lower(), line))
            i = attribute.end()
            follow = source[i : i + 1]
            if follow == "=":
                unquoted = _HTML_NAME.match(source, i + 1)
                if unquoted is not None and source[i + 1 : i + 2] not in "'\"":
                    tokens.append(("STR", line))
                    i = unquoted.end()
    tokens.append((">", line))
    i = min(i + 1, length)
    if not closing and tag in ("script", "style"):
        match = _BLOCK.match(source, start)
        if match is not None:
            body_line = line
            if tag == "script":
                tokens.extend(_scan(match.group(2), _JAVASCRIPT, body_line))
            else:
                tokens.extend(_scan_css(match.group(2), body_line))
            consumed = source[i : match.end()]
            line += consumed.count("\n")
            tokens.append(("</", line))
            tokens.append((tag, line))
            tokens.append((">", line))
            return match.end(), line
    return i, line


# --- a whole folder -------------------------------------------------------------------------------


@dataclass(frozen=True)
class CodeResult:
    """The fingerprint, how many files it came from, and how many were left out and why."""

    fingerprint: Fingerprint
    files_used: int
    skipped: dict[str, int] = field(default_factory=dict)


def fingerprint_tree(
    root: str | os.PathLike[str],
    method: Method,
    *,
    starter_hashes: frozenset[str] = frozenset(),
    max_file_bytes: int = MAX_FILE_BYTES,
    max_files: int = MAX_FILES,
    max_total_bytes: int = MAX_TOTAL_BYTES,
) -> CodeResult:
    """Winnowed k-grams of every source and text file under `root` (design §3.1).

    `starter_hashes` are SHA-256 hex digests of the raw bytes of the course's starter files; a file
    with one of those hashes is left out. A repository that cannot be fingerprinted raises
    `FingerprintError` with a code (`not_a_folder`, `no_files`, `too_many_files`,
    `repository_too_large`); the caller shows "not checked", never "no similarity".
    """
    base = os.fspath(root)
    if not os.path.isdir(base) or os.path.islink(base):
        raise FingerprintError("not_a_folder")
    skipped: dict[str, int] = {}
    candidates: list[tuple[str, str]] = []
    for folder, names, files in os.walk(base, followlinks=False):
        names.sort()
        kept = []
        for name in names:
            full = os.path.join(folder, name)
            if os.path.islink(full):
                skipped["link"] = skipped.get("link", 0) + 1
            elif name.lower() in _EXCLUDED_FOLDERS:
                skipped["excluded_folder"] = skipped.get("excluded_folder", 0) + 1
            else:
                kept.append(name)
        names[:] = kept
        for name in sorted(files):
            full = os.path.join(folder, name)
            if os.path.islink(full):
                skipped["link"] = skipped.get("link", 0) + 1
            elif name.lower() in _LOCK_FILES:
                skipped["lock_file"] = skipped.get("lock_file", 0) + 1
            else:
                relative = os.path.relpath(full, base).replace(os.sep, "/")
                candidates.append((relative, full))
    if len(candidates) > max_files:
        raise FingerprintError("too_many_files")

    marks: list[Mark] = []
    used = 0
    total = 0
    for relative, full in candidates:
        data = _read(full, max_file_bytes, skipped)
        if data is None:
            continue
        total += len(data)
        if total > max_total_bytes:
            raise FingerprintError("repository_too_large")
        if hashlib.sha256(data).hexdigest() in starter_hashes:
            skipped["starter"] = skipped.get("starter", 0) + 1
            continue
        text = data.decode("utf-8-sig")
        file_marks = _marks(tokenize(text, language_for(relative)), relative, method)
        if file_marks:
            marks.extend(file_marks)
            used += 1
    if not marks:
        raise FingerprintError("no_files")
    return CodeResult(Fingerprint(tuple(marks)), used, skipped)


def _read(full: str, cap: int, skipped: dict[str, int]) -> bytes | None:
    """The file's bytes if it is a small text file, otherwise None with the reason counted."""
    try:
        size = os.stat(full, follow_symlinks=False).st_size
        if size > cap:
            skipped["too_large"] = skipped.get("too_large", 0) + 1
            return None
        with open(full, "rb") as handle:
            data = handle.read(cap + 1)
    except OSError:
        skipped["unreadable"] = skipped.get("unreadable", 0) + 1
        return None
    if len(data) > cap:
        skipped["too_large"] = skipped.get("too_large", 0) + 1
        return None
    if b"\x00" in data:
        skipped["binary"] = skipped.get("binary", 0) + 1
        return None
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError:
        skipped["not_utf8"] = skipped.get("not_utf8", 0) + 1
        return None
    return data
