"""`repo_file` and `readme_sections` on a cloned repository (FR-G-02; grading design 9.2.2 step 5).

The repository is untrusted. This only reads it, never runs anything from it, and never follows a
path out of the folder. Standard library only, so the sandbox image needs nothing for it.
`word_count` is not here: report text never enters the sandbox.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

MAX_README_BYTES = 1024 * 1024
EXCERPT_CHARS = 4000  # design 6.3, GRADING_EXCERPT_MAX_CHARS_README

_LINE_END = re.compile(r"\r\n|\r|\n")
_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})(.*)")
_HEADING = re.compile(r" {0,3}#{1,6}[ \t]+(.*)")
_CLOSING_HASHES = re.compile(r"(?:^|[ \t]+)#+$")


@dataclass(frozen=True)
class CheckResult:
    check: str
    result: str  # pass, fail or error
    reason: str | None = None
    missing: tuple[str, ...] = ()


@dataclass(frozen=True)
class Excerpt:
    text: str
    truncated: bool


class _Unreadable(Exception):
    pass


def _inside(root: Path, path: str) -> Path | None:
    """The file `path` names under `root`, resolved, or None when it could be outside it."""
    if not path or "\\" in path or "\x00" in path or PureWindowsPath(path).drive:
        return None
    relative = PurePosixPath(path)
    if relative.is_absolute() or ".." in relative.parts:
        return None
    try:
        base = root.resolve()
        resolved = (base / relative).resolve()
    except (OSError, RuntimeError):  # a symlink loop, or a name the system refuses
        return None
    return resolved if resolved.is_relative_to(base) else None


def check_repo_file(root: Path, path: str) -> CheckResult:
    check = f"repo_file:{path}"
    target = _inside(root, path)
    if target is None:
        return CheckResult(check, "error", "path_not_allowed")
    try:
        found = target.is_file()
    except OSError:
        return CheckResult(check, "error", "path_not_allowed")
    return CheckResult(check, "pass" if found else "fail")


def _read_readme(root: Path) -> str | None:
    """The root README.md, None when there is none."""
    # The listing gives the exact name: a case-insensitive disk would also accept readme.md.
    try:
        names = {entry.name for entry in root.iterdir()}
    except OSError:
        raise _Unreadable from None
    if "README.md" not in names:
        return None
    target = _inside(root, "README.md")
    if target is None:
        raise _Unreadable
    try:
        if not target.is_file():
            raise _Unreadable
        with target.open("rb") as file:
            data = file.read(MAX_README_BYTES + 1)
        if len(data) > MAX_README_BYTES:
            raise _Unreadable
        return data.decode("utf-8-sig")
    except (OSError, UnicodeDecodeError):
        raise _Unreadable from None


def _key(text: str) -> str:
    """PRD B1.3 matching: NFC, case folding, each run of spaces or tabs as one space."""
    folded = unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())
    return re.sub(r"[ \t]+", " ", folded)


def _headings(text: str) -> set[str]:
    """The keys of the ATX headings that are outside fenced code blocks."""
    found: set[str] = set()
    fence = ""
    for line in _LINE_END.split(text):
        marker = _FENCE.fullmatch(line)
        if fence:
            if marker and marker[1].startswith(fence) and not marker[2].strip(" \t"):
                fence = ""
            continue
        if marker and not (marker[1][0] == "`" and "`" in marker[2]):
            fence = marker[1]
            continue
        heading = _HEADING.fullmatch(line)
        if heading:
            body = _CLOSING_HASHES.sub("", heading[1].strip(" \t"))
            found.add(_key(body.strip(" \t")))
    return found


def check_readme_sections(root: Path, argument: str) -> CheckResult:
    check = f"readme_sections:{argument}"
    wanted = [name.strip() for name in argument.split(",")]
    try:
        text = _read_readme(root)
    except _Unreadable:
        return CheckResult(check, "error", "readme_unreadable")
    have = _headings(text) if text is not None else set()
    missing = tuple(dict.fromkeys(name for name in wanted if _key(name) not in have))
    return CheckResult(check, "fail" if missing else "pass", missing=missing)


def readme_excerpt(root: Path, max_chars: int = EXCERPT_CHARS) -> Excerpt | None:
    """The start of the README. The worker scrubs it before anything is stored (design 9.5)."""
    try:
        text = _read_readme(root)
    except _Unreadable:
        return None
    if text is None:
        return None
    return Excerpt(text[:max_chars], len(text) > max_chars)


CONFIG_KEYS: dict[str, type] = {
    "repo-file": str,  # one path
    "readme-sections": str,  # one comma-separated list
    "excerpt-chars": str,
    "dry-run": bool,
    "check": bool,
}


def _apply_config(parser: argparse.ArgumentParser, args: argparse.Namespace) -> None:
    """Fill what the command line left out from the --config file (decision 0020)."""
    # Imported here so that the sandbox image needs PyYAML only when a config file is used.
    from grading.config import load_config
    from grading.errors import UsageError

    try:
        settings = load_config(args.config, CONFIG_KEYS)
    except UsageError as error:
        parser.error(str(error))
    if not args.repo_file and "repo-file" in settings:
        args.repo_file = [str(settings["repo-file"])]
    if not args.readme_sections and "readme-sections" in settings:
        args.readme_sections = [str(settings["readme-sections"])]
    if args.excerpt_chars is None and "excerpt-chars" in settings:
        try:
            args.excerpt_chars = int(settings["excerpt-chars"])
        except ValueError:
            parser.error("excerpt-chars in the config file must be a number, in quotes")
    # A mode chosen on the command line replaces the file's mode, and --no-... switches one off
    # (decision 0020).
    chosen = args.dry_run or args.check
    if args.dry_run is None:
        args.dry_run = not chosen and bool(settings.get("dry-run"))
    if args.check is None:
        args.check = not chosen and bool(settings.get("check"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the file checks on a cloned repository."
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--repo-file", action="append", default=[])
    parser.add_argument("--readme-sections", action="append", default=[])
    parser.add_argument("--excerpt-chars", type=int)
    switch = argparse.BooleanOptionalAction  # also gives --no-dry-run and --no-check
    parser.add_argument(
        "--dry-run", action=switch, help="list the checks, read nothing"
    )
    parser.add_argument(
        "--check", action=switch, help="see that the folder can be read"
    )
    parser.add_argument(
        "--config", type=Path, help="YAML file with these options as keys"
    )
    args = parser.parse_args(argv)
    if args.config is not None:
        _apply_config(parser, args)
    if args.dry_run and args.check:
        parser.error("use --dry-run or --check, not both")
    if args.excerpt_chars is None:
        args.excerpt_chars = EXCERPT_CHARS
    if args.excerpt_chars <= 0:  # a negative slice would return almost the whole file
        parser.error("--excerpt-chars must be above 0")
    try:
        is_folder = args.folder.is_dir()
    except OSError:
        parser.error("the folder cannot be read; check its permissions")
    if not is_folder:
        parser.error("the folder does not exist; clone the repository first")

    if args.dry_run:
        names = [f"repo_file:{path}" for path in args.repo_file]
        names += [f"readme_sections:{sections}" for sections in args.readme_sections]
        print(json.dumps({"ok": True, "would_run": names}))
        return 0
    if args.check:
        try:
            next(args.folder.iterdir(), None)
        except OSError:
            print(json.dumps({"ok": False, "reason": "folder_unreadable"}))
            return 1
        print(json.dumps({"ok": True, "reason": None}))
        return 0

    checks = [check_repo_file(args.folder, path) for path in args.repo_file]
    checks += [
        check_readme_sections(args.folder, names) for names in args.readme_sections
    ]
    excerpt = readme_excerpt(args.folder, args.excerpt_chars)
    print(
        json.dumps(
            {
                "checks": [asdict(check) for check in checks],
                "readme_excerpt": asdict(excerpt) if excerpt else None,
            }
        )
    )
    # PRD OPS-05: 1 means problems were found. The JSON says which; 2 is a wrong command.
    return 0 if all(check.result == "pass" for check in checks) else 1


if __name__ == "__main__":
    sys.exit(main())
