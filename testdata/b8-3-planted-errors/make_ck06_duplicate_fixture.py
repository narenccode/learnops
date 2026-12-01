#!/usr/bin/env python3
"""Make the synthetic CK-06 duplicate-idnumber fixture from a COPY of the B8.2 backup (PRD B8.3, C2.3).

Why a script: Moodle refuses a second activity with an ID number that is already in the course ("This ID
number is already taken", lab probe of 29 November 2026), so the duplicate cannot be planted on Moodle's
own screens. The guide's answer 6 on issue #256 allows a scripted, repeatable edit of the backup for such a
variant: kept in `testdata`, SHA-256 before and after recorded, labelled synthetic, and it must not also
fire another rule. It never touches Moodle.

What it does, and nothing else: the activity whose idnumber is `--source-idnumber` is given the idnumber
of `--duplicate-of`, in that activity's `module.xml` (and in its `grades.xml` grade item, where Moodle keeps
the same value). Both activities stay in the course. Their ids, completion, restrictions and grades are not
touched. The sizes of the edited files are updated in `.ARCHIVE_INDEX`. Every other byte of every other file
is copied unchanged and the archive is written deterministically (the same input gives the same output
SHA-256). Pick a source activity that nothing depends on by idnumber, for example a Page that nothing
unlocks from, so that only CK-06 can fire.

This is a trusted, offline test-data tool. It reuses the checked archive reader and writer of the CK-08 tool
(`make_ck08_fixture.py`), including its refusal of unsafe paths, links, duplicates, oversized entries and
DTD/ENTITY XML. Do not reuse it for uploaded backups.

    make_ck06_duplicate_fixture.py --input b8-2.mbz --source-idnumber wk-01-guide \\
        --duplicate-of wk-01-task --output ck-06-duplicate-idnumber.synthetic.mbz
    make_ck06_duplicate_fixture.py ... --dry-run     # do all the work, write nothing
    make_ck06_duplicate_fixture.py ... --check       # read-only: verify an existing --output

Undo: delete the two files it wrote (`<output>` and `<output>.report.json`). The input is never modified.
Exit codes: 0 done / check passed, 1 refused or check failed, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

# No .pyc next to this tool: the dataset tests scan this folder. The sibling tool is imported by path
# because `python -I` does not put the script's folder on sys.path.
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import make_ck08_fixture as base  # noqa: E402  (path set above)

FixtureError = base.FixtureError
SUFFIX = base.SUFFIX
INDEX_PATH = base.INDEX_PATH
# Where Moodle keeps an activity's idnumber: its module.xml and, for graded activities, the grade item.
EDITABLE = ("module.xml", "grades.xml")


def _idnumber_tag(value: str) -> bytes:
    return b"<idnumber>" + value.encode("utf-8") + b"</idnumber>"


def _activity_folder(
    inventory: dict[int, dict[str, str]], archive: base.Archive, idnumber: str
) -> tuple[int, str]:
    hits = [cmid for cmid, a in inventory.items() if a["idnumber"] == idnumber]
    if len(hits) != 1:
        known = sorted(a["idnumber"] for a in inventory.values() if a["idnumber"])
        raise FixtureError(
            f"Expected exactly one activity with the idnumber {idnumber!r}, found {len(hits)}. "
            f"Activity idnumbers in this backup: {', '.join(known) or '(none)'}."
        )
    cmid = hits[0]
    folder = next(
        n.rsplit("/", 1)[0]
        for n in archive.data
        if re.fullmatch(rf"activities/[^/]+_{cmid}/module\.xml", n)
    )
    return cmid, folder


def update_index(index: bytes, sizes: dict[str, tuple[int, int]]) -> bytes:
    """The input's `.ARCHIVE_INDEX` with only the size field of each edited file changed.

    Every edited file must be listed once and carry its real size, otherwise the backup is not one this
    tool was checked on.
    """
    lines = index.split(b"\n")
    for path, (old_size, new_size) in sizes.items():
        hits = [
            i for i, line in enumerate(lines) if line.startswith(path.encode() + b"\t")
        ]
        if len(hits) != 1:
            raise FixtureError(
                f"{INDEX_PATH} must list {path} exactly once; it lists it {len(hits)} times."
            )
        fields = lines[hits[0]].split(b"\t")
        if len(fields) != 4 or fields[1] != b"f" or fields[2] != str(old_size).encode():
            raise FixtureError(
                f"The {path} line in {INDEX_PATH} does not match the file ({old_size} bytes). "
                "Use an unmodified backup."
            )
        fields[2] = str(new_size).encode()
        lines[hits[0]] = b"\t".join(fields)
    return b"\n".join(lines)


def build(
    input_path: Path, source_idnumber: str, duplicate_of: str
) -> tuple[base.Archive, dict[str, bytes], dict[str, Any]]:
    if not source_idnumber.strip() or not duplicate_of.strip():
        raise FixtureError("--source-idnumber and --duplicate-of must not be blank.")
    if source_idnumber == duplicate_of:
        raise FixtureError(
            "--source-idnumber and --duplicate-of are the same idnumber: nothing would change."
        )
    archive = base.read_archive(input_path)
    inventory = base.discover_activities(archive)
    source_cmid, folder = _activity_folder(inventory, archive, source_idnumber)
    target_cmid, _ = _activity_folder(inventory, archive, duplicate_of)
    old, new = _idnumber_tag(source_idnumber), _idnumber_tag(duplicate_of)

    data = dict(archive.data)
    sizes: dict[str, tuple[int, int]] = {}
    edited: dict[str, dict[str, Any]] = {}
    for name in EDITABLE:
        path = f"{folder}/{name}"
        raw = archive.data.get(path)
        if raw is None or old not in raw:
            continue
        if name == "module.xml" and raw.count(old) != 1:
            raise FixtureError(
                f"{path} must carry the idnumber {source_idnumber!r} exactly once."
            )
        changed = raw.replace(old, new)
        data[path] = changed
        sizes[path] = (len(raw), len(changed))
        edited[path] = {
            "sha256_before": base.sha256(raw),
            "sha256_after": base.sha256(changed),
            "size_before": len(raw),
            "size_after": len(changed),
            "occurrences_changed": raw.count(old),
        }
    if f"{folder}/module.xml" not in edited:
        raise FixtureError(
            f"{folder}/module.xml does not carry the idnumber {source_idnumber!r} as <idnumber> text."
        )
    # An edit that leaves the old idnumber elsewhere would make the backup contradict itself.
    leftovers = sorted(
        n
        for n, payload in archive.data.items()
        if n.endswith(".xml") and old in payload and n not in edited
    )
    if leftovers:
        raise FixtureError(
            f"The idnumber {source_idnumber!r} also appears in {', '.join(leftovers)}. "
            "The edit would be incomplete; choose another source activity."
        )
    if INDEX_PATH not in archive.data:
        raise FixtureError(
            f"{INDEX_PATH} is missing. Moodle always writes it; use an unmodified backup."
        )
    data[INDEX_PATH] = update_index(archive.data[INDEX_PATH], sizes)
    report = {
        "fixture": "synthetic",
        "purpose": "B8.3 CK-06 duplicate idnumber: two activities carry the same idnumber",
        "moodle_modified": False,
        "why_scripted": "Moodle refuses a second activity with an idnumber already used in the course",
        "input_sha256": base.sha256(input_path.read_bytes()),
        "source_idnumber_before": source_idnumber,
        "source_activity_cmid": source_cmid,
        "source_activity_module": inventory[source_cmid]["module"],
        "duplicate_idnumber": duplicate_of,
        "other_holder_cmid": target_cmid,
        "other_holder_module": inventory[target_cmid]["module"],
        "files_edited": edited,
        "archive_index_sizes_updated": sorted(
            p for p, s in sizes.items() if s[0] != s[1]
        ),
        "activities_in_backup": len(inventory),
        "activities_removed": 0,
        "note": (
            "Built from whatever ids this backup holds. That no other rule fires is NOT verified here: "
            "it needs the checker. Check by hand that nothing depends on the source idnumber."
        ),
    }
    return archive, data, report


def check_fixture(
    input_path: Path, output_path: Path, source_idnumber: str, duplicate_of: str
) -> list[str]:
    """Read-only: list what is wrong with an existing fixture (empty = it is a valid CK-06 duplicate edit)."""
    expected_archive, expected, _ = build(input_path, source_idnumber, duplicate_of)
    after = base.read_archive(output_path)
    problems: list[str] = []
    if expected_archive.names != after.names:
        problems.append("The member list or order differs from the input.")
    changed = sorted(
        n for n in after.data if n in expected and after.data[n] != expected[n]
    )
    if changed or set(after.data) != set(expected):
        problems.append(
            "The output differs from the expected edit of the input in: "
            f"{changed or 'the member list'}."
        )
    inventory = base.discover_activities(after)
    holders = [c for c, a in inventory.items() if a["idnumber"] == duplicate_of]
    if len(holders) != 2:
        problems.append(
            f"Expected exactly two activities with the idnumber {duplicate_of!r}; found {len(holders)}."
        )
    if any(a["idnumber"] == source_idnumber for a in inventory.values()):
        problems.append(f"The idnumber {source_idnumber!r} is still in use.")
    if base.discover_activities(expected_archive).keys() != inventory.keys():
        problems.append("The set of activities changed.")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Make or check the synthetic CK-06 duplicate-idnumber fixture."
    )
    parser.add_argument(
        "--input", required=True, type=Path, help="B8.2 .mbz (read only)"
    )
    parser.add_argument(
        "--output", required=True, type=Path, help=f"new file; must end in {SUFFIX}"
    )
    parser.add_argument(
        "--source-idnumber",
        required=True,
        help="idnumber of the activity that receives the duplicate",
    )
    parser.add_argument(
        "--duplicate-of",
        required=True,
        help="idnumber that two activities will then share",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="do everything but write nothing"
    )
    mode.add_argument(
        "--check", action="store_true", help="read-only: verify an existing --output"
    )
    args = parser.parse_args(argv)
    try:
        if not args.output.name.endswith(SUFFIX):
            raise FixtureError(
                f"The output name must end in {SUFFIX} so the file is labelled synthetic."
            )
        if args.input.resolve() == args.output.resolve():
            raise FixtureError("The output must be a different file from the input.")
        if args.check:
            problems = check_fixture(
                args.input, args.output, args.source_idnumber, args.duplicate_of
            )
            print(
                "\n".join(problems)
                if problems
                else "OK: a valid synthetic CK-06 duplicate edit of the input."
            )
            return 1 if problems else 0
        report_path = Path(f"{args.output}.report.json")
        if not args.dry_run:
            for existing in (args.output, report_path):
                if os.path.lexists(existing):  # also a dangling symlink
                    raise FixtureError(
                        f"{existing} exists. Delete it first (that is the undo); never overwritten."
                    )
        archive, data, report = build(
            args.input, args.source_idnumber, args.duplicate_of
        )
        if args.dry_run:
            print(json.dumps({**report, "dry_run": True}, indent=2))
            return 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        try:
            base.write_archive(archive, data, args.output)
        except OSError as error:
            raise FixtureError(
                f"Could not create {args.output} ({error}). Nothing was overwritten."
            ) from error
        report["output_sha256"] = base.sha256(args.output.read_bytes())
        problems = check_fixture(
            args.input, args.output, args.source_idnumber, args.duplicate_of
        )
        if problems:
            args.output.unlink()
            raise FixtureError(
                "Self-check failed, output removed: " + " ".join(problems)
            )
        try:
            with open(report_path, "x", encoding="utf-8") as handle:
                handle.write(json.dumps(report, indent=2) + "\n")
        except OSError as error:
            args.output.unlink(missing_ok=True)  # no fixture without its report
            raise FixtureError(
                f"Could not write {report_path} ({error}); the fixture was removed. "
                "Fix the cause and run again."
            ) from error
        print(json.dumps(report, indent=2))
        return 0
    except FixtureError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
