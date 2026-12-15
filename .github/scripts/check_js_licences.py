#!/usr/bin/env python3
"""Check the licence of every JavaScript package in the lock files (PRD C-11, CLAUDE.md rule 10).

Run from the repository root: `python .github/scripts/check_js_licences.py`. It reads each
`package-lock.json` (npm lockfile version 2 or 3) and writes nothing, so there is nothing to undo.
A package whose licence is missing, unclear or not on the allowed list FAILS the check; it is never
passed silently, because a lock file often has no clear licence value (guide, issue #112, 11 Dec 2026).
GPL and AGPL are never allowed. LGPL and MPL-2.0 are allowed only as an unmodified dependency, which
a lock file always is; they are listed so a person sees them.

CC-BY-4.0 and CC0-1.0 are not OSI-approved: they are allowed only for the data-only packages named
in DATA_ONLY_PACKAGES, each checked by a person (guide, issue #112, comment on #366, 15 Dec 2026).
The step also fails when it cannot be sure it looked at everything: a `package.json` with no
`package-lock.json` beside it or in a parent folder of the repository, and a yarn or pnpm lock file.

Exit code: 0 all licences allowed (or nothing to check), 1 at least one package or folder fails,
2 a lock file cannot be read.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

PERMISSIVE = frozenset(
    {
        "MIT", "MIT-0", "BSD-2-Clause", "BSD-3-Clause", "0BSD", "Apache-2.0", "ISC",
        "BlueOak-1.0.0", "Unlicense", "Python-2.0", "PSF-2.0", "Zlib",
    }
)  # fmt: skip
# Not OSI-approved: allowed only for a package that holds data, not code, and is named below.
DATA_LICENCES = frozenset({"CC-BY-4.0", "CC0-1.0"})
# Data-only packages, each checked by a person. Add one only after that check.
DATA_ONLY_PACKAGES = frozenset({"caniuse-lite"})
FOREIGN_LOCK_FILES = ("yarn.lock", "pnpm-lock.yaml")
WEAK_COPYLEFT = frozenset(
    {
        "MPL-2.0", "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later",
    }
)  # fmt: skip
SKIP_DIRECTORIES = {"node_modules", ".git"}
_TOKEN = re.compile(r"\(|\)|[^\s()]+")


def licence_of(entry: dict[str, Any]) -> str | None:
    """The licence text of a lock file entry, or None when it has none."""
    value = entry.get("license")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def verdict(expression: str, data_only: bool = False) -> str:
    """'ok', 'weak' (allowed, to be seen) or 'bad' for an SPDX expression.

    `data_only` is True for a package named in DATA_ONLY_PACKAGES: only then do the data licences pass.
    """
    tokens = _TOKEN.findall(expression)
    position = 0
    broken = False  # a part is missing or misplaced: the whole expression is refused

    def parse_or() -> str:
        nonlocal position
        best = parse_and()
        while position < len(tokens) and tokens[position].upper() == "OR":
            position += 1
            other = parse_and()
            best = min(
                best, other, key=_RANK.__getitem__
            )  # a choice: the better side counts
        return best

    def parse_and() -> str:
        nonlocal position
        worst = parse_atom()
        while position < len(tokens) and tokens[position].upper() == "AND":
            position += 1
            other = parse_atom()
            worst = max(
                worst, other, key=_RANK.__getitem__
            )  # both apply: the worse side counts
        return worst

    def parse_atom() -> str:
        nonlocal position, broken
        if position >= len(tokens):
            broken = True
            return "bad"
        token = tokens[position]
        position += 1
        if token == "(":
            inner = parse_or()
            if position < len(tokens) and tokens[position] == ")":
                position += 1
                return inner
            return "bad"
        if token == ")" or token.upper() in ("AND", "OR", "WITH"):
            broken = True
            return "bad"
        if position < len(tokens) and tokens[position].upper() == "WITH":
            return "bad"  # an exception clause changes the terms: a person decides
        if token in PERMISSIVE or (data_only and token in DATA_LICENCES):
            return "ok"
        if token in WEAK_COPYLEFT:
            return "weak"
        return "bad"

    result = parse_or()
    return result if position == len(tokens) and not broken else "bad"


_RANK = {"ok": 0, "weak": 1, "bad": 2}


def lock_files(root: Path) -> list[Path]:
    found = []
    for path in sorted(root.rglob("package-lock.json")):
        if not SKIP_DIRECTORIES.intersection(path.relative_to(root).parts):
            found.append(path)
    return found


def _walk(root: Path, name: str) -> list[Path]:
    found = []
    for path in sorted(root.rglob(name)):
        if not SKIP_DIRECTORIES.intersection(path.relative_to(root).parts):
            found.append(path)
    return found


def uncovered(root: Path) -> list[str]:
    """Reasons the check cannot be sure it saw every JavaScript dependency (no silent pass)."""
    root = root.resolve()
    reasons = []
    for manifest in _walk(root, "package.json"):
        folder = manifest.parent.resolve()
        covered = False
        while True:
            if (folder / "package-lock.json").is_file():
                covered = True
                break
            if folder == root or root not in folder.parents:
                break
            folder = folder.parent
        if not covered:
            reasons.append(
                f"{manifest.relative_to(root)}: no package-lock.json beside it or in a parent folder"
            )
    for name in FOREIGN_LOCK_FILES:
        for path in _walk(root, name):
            reasons.append(
                f"{path.relative_to(root)}: only package-lock.json is checked; use npm"
            )
    return reasons


def check_lock(path: Path) -> tuple[int, list[str], list[str]]:
    """(packages checked, failures, weak-copyleft notices) for one lock file."""
    data = json.loads(path.read_text(encoding="utf-8"))
    packages = data.get("packages") if isinstance(data, dict) else None
    if not isinstance(packages, dict):
        raise ValueError(
            'no "packages" list: use lockfileVersion 2 or 3 (npm 7 or later)'
        )
    checked, failures, notices = 0, [], []
    for key, entry in packages.items():
        if key == "" or not isinstance(entry, dict) or entry.get("link"):
            continue  # the project itself, or a link to a folder of this repository
        checked += 1
        package = key.rsplit("node_modules/", 1)[-1]
        name = f"{package}@{entry.get('version', '?')}"
        licence = licence_of(entry)
        if licence is None:
            failures.append(f"{name}: no licence in the lock file")
            continue
        result = verdict(licence, data_only=package in DATA_ONLY_PACKAGES)
        if result == "bad":
            failures.append(f"{name}: licence '{licence}' is not allowed or not clear")
        elif result == "weak":
            notices.append(f"{name}: {licence}")
    return checked, failures, notices


def main(root: Path = Path(".")) -> int:
    paths = lock_files(root)
    code = 0
    for reason in uncovered(root):
        print(f"::error::{reason}. Add a package-lock.json, or ask the guide.")
        code = 1
    if not paths:
        if code == 0:
            print("No package-lock.json: no JavaScript dependencies to check.")
        return code
    for path in paths:
        try:
            checked, failures, notices = check_lock(path)
        except (OSError, ValueError) as error:
            print(
                f"::error::{path}: cannot be read ({error}). Fix the file and run again."
            )
            return 2
        print(f"{path}: {checked} packages checked.")
        for notice in notices:
            print(f"  weak copyleft, allowed only unmodified: {notice}")
        for failure in failures:
            print(f"::error::{path}: {failure}. Replace the package, or ask the guide.")
            code = 1
    return code


if __name__ == "__main__":
    sys.exit(main())
