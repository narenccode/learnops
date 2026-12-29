"""The code fingerprint helper (FR-G-04; grading design 3.1 and 9.2.2). It prints a JSON document.

This is the fixed program the sandbox container runs on a cloned repository, after the network is
removed and before any learner command. It only reads text: it never runs, imports or evaluates
anything from the folder, and it never follows a link out of it. It writes nothing, so there is
nothing to undo. It reads no environment variable; the worker passes `--k` and `--window` from the
similarity settings, and the course's starter file hashes with `--starter-hash`.

The `fingerprint` object in its output is the argument the sandbox submit function takes
(`p_fingerprint`, migration 0013): `method_version`, `status` (`ok` or `not_checked`) and `value`
(empty when not checked). A repository that cannot be fingerprinted is `not_checked` with a
`reason`, never an empty fingerprint: the review view then says "not checked", not "no similarity".

Exit codes (PRD OPS-05): 0 done; 1 the repository could not be fingerprinted (the JSON says why);
2 a wrong command. Nothing from the files is printed except hashes, relative paths and line numbers.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, Final

from grading.similarity.code_fingerprint import (
    CodeResult,
    code_method_version,
    fingerprint_tree,
)
from grading.similarity.fingerprint import FingerprintError, Method

# The same as `load_similarity_settings({})`; a test keeps the two together.
DEFAULT_K: Final = 7
DEFAULT_WINDOW: Final = 4
# What the submit function accepts for `value`, as jsonb text (migration 0013). A bigger one is
# refused there, so it is "not checked" here instead of being cut, which would change its matches.
MAX_VALUE_BYTES: Final = 262144

_SHA256: Final = re.compile(r"[0-9a-f]{64}")
CONFIG_KEYS: Final[dict[str, type]] = {
    "k": str,
    "window": str,
    "starter-hash": str,  # one comma-separated list
    "dry-run": bool,
    "check": bool,
}


def _value_bytes(value: dict[str, Any]) -> int:
    """The size jsonb text gives the value: `, ` and `: ` between items, UTF-8."""
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def fingerprint_document(
    folder: Path, method: Method, starter_hashes: frozenset[str]
) -> tuple[int, dict[str, Any]]:
    """The exit code and the JSON document for one folder."""
    version = code_method_version(method)
    not_checked = {"method_version": version, "status": "not_checked", "value": {}}
    try:
        result = fingerprint_tree(folder, method, starter_hashes=starter_hashes)
    except FingerprintError as error:
        return 1, {"ok": False, "reason": error.code, "fingerprint": not_checked}
    value = result.fingerprint.to_json()
    if _value_bytes(value) > MAX_VALUE_BYTES:
        return 1, _refusal("fingerprint_too_large", not_checked, result)
    fingerprint = {"method_version": version, "status": "ok", "value": value}
    return 0, {
        "ok": True,
        "fingerprint": fingerprint,
        "files_used": result.files_used,
        "skipped": result.skipped,
    }


def _refusal(
    reason: str, fingerprint: dict[str, Any], result: CodeResult
) -> dict[str, Any]:
    return {
        "ok": False,
        "reason": reason,
        "fingerprint": fingerprint,
        "files_used": result.files_used,
        "skipped": result.skipped,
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
    for name in ("k", "window"):
        if getattr(args, name) is None and name in settings:
            try:
                setattr(args, name, int(str(settings[name])))
            except ValueError:
                parser.error(f"{name} in the config file must be a number, in quotes")
    if not args.starter_hash and "starter-hash" in settings:
        args.starter_hash = [
            part.strip()
            for part in str(settings["starter-hash"]).split(",")
            if part.strip()
        ]
    # A mode chosen on the command line replaces the file's mode, and --no-... switches one off.
    chosen = args.dry_run or args.check
    if args.dry_run is None:
        args.dry_run = not chosen and bool(settings.get("dry-run"))
    if args.check is None:
        args.check = not chosen and bool(settings.get("check"))


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Fingerprint the source and text files of a cloned repository (read only)."
    )
    parser.add_argument("folder", type=Path)
    parser.add_argument("--k", type=int, help=f"k-gram length (default {DEFAULT_K})")
    parser.add_argument(
        "--window", type=int, help=f"winnowing window (default {DEFAULT_WINDOW})"
    )
    parser.add_argument(
        "--starter-hash",
        action="append",
        default=[],
        help="SHA-256 (64 lower-case hex digits) of a starter file's bytes; repeat for more",
    )
    switch = argparse.BooleanOptionalAction  # also gives --no-dry-run and --no-check
    parser.add_argument(
        "--dry-run", action=switch, help="say what would run, read no file"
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
    try:
        method = Method(
            k=DEFAULT_K if args.k is None else args.k,
            window=DEFAULT_WINDOW if args.window is None else args.window,
        )
    except ValueError as error:
        parser.error(str(error))
    for digest in args.starter_hash:
        if not _SHA256.fullmatch(digest):
            parser.error("--starter-hash must be 64 lower-case hex digits (a SHA-256)")
    try:
        is_folder = args.folder.is_dir()
    except OSError:
        parser.error("the folder cannot be read; check its permissions")
    if not is_folder:
        parser.error("the folder does not exist; clone the repository first")

    if args.dry_run:
        print(
            json.dumps(
                {
                    "ok": True,
                    "would_run": ["code_fingerprint"],
                    "method_version": code_method_version(method),
                }
            )
        )
        return 0
    if args.check:
        try:
            next(args.folder.iterdir(), None)
        except OSError:
            print(json.dumps({"ok": False, "reason": "folder_unreadable"}))
            return 1
        print(json.dumps({"ok": True, "reason": None}))
        return 0

    code, document = fingerprint_document(
        args.folder, method, frozenset(args.starter_hash)
    )
    print(json.dumps(document))
    return code


if __name__ == "__main__":
    sys.exit(main())
