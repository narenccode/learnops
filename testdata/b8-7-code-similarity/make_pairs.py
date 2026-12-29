"""Make the code-similarity calibration pairs (PRD B8.7; design 3.1, Q68).

    python make_pairs.py OUT_FOLDER [--seed N] [--dry-run | --check]

Writes 25 pairs of small repositories in each of five classes, from the fictional programs in references.py:
    unrelated    two repositories of four different programs
    boilerplate  the same starter file and one different program each
    renamed      the same two programs, every identifier changed
    reordered    the same two programs, the functions in another order
    partial      one of two files copied whole, the other file different
and `index.json` (the pairs, their split, the starter file's hash). Each class has 15 development pairs and 10
test pairs, chosen by a hash of the seed, so the same seed always gives the same files on every Python version.
It uses only the standard library, reads nothing but references.py and writes only below OUT_FOLDER (which must
not exist). Undo: delete OUT_FOLDER. `--dry-run` says what it would write; `--check` says whether the files
it would write match the digest in manifest.yaml.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from itertools import combinations, permutations
from pathlib import Path

from references import REFERENCES, STARTER, Reference

SEED = 4401
PER_CLASS = 25
TEST_PER_CLASS = 10
CLASSES = ("unrelated", "boilerplate", "renamed", "reordered", "partial")
WORDS = (
    "river",
    "stone",
    "maple",
    "copper",
    "harbor",
    "lantern",
    "meadow",
    "falcon",
    "garnet",
    "willow",
    "ember",
    "pebble",
    "cedar",
    "marble",
    "thistle",
    "quartz",
    "beacon",
    "orchid",
    "saffron",
    "tundra",
)

Repo = dict[str, str]


def rank(seed: int, *parts: object) -> str:
    """A stable order that does not depend on the Python version: a hash of the seed and the parts."""
    return hashlib.sha256(":".join(map(str, (seed, *parts))).encode()).hexdigest()


def pick[T](seed: int, label: str, options: list[T], how_many: int) -> list[T]:
    return sorted(options, key=lambda option: rank(seed, label, option))[:how_many]


def program(name: str, blocks: list[str] | None = None) -> str:
    ref: Reference = REFERENCES[name]
    body = "\n".join(blocks if blocks is not None else ref["blocks"])
    return (ref["header"] + "\n" if ref["header"] else "") + body


def filename(name: str, tag: str = "") -> str:
    return f"{name}{tag}.{REFERENCES[name]['ext']}"


def renamed(name: str, seed: int, tag: object) -> str:
    """The program with each of its own identifiers replaced by a made-up one."""
    text = program(name)
    for index, old in enumerate(REFERENCES[name]["names"]):
        pick_word = WORDS[int(rank(seed, "word", tag, name, old), 16) % len(WORDS)]
        new = f"{pick_word}{index}" if "-" not in old else f"{pick_word}-{index}"
        text = re.sub(rf"(?<![\w-]){re.escape(old)}(?![\w-])", new, text)
    return text


def reordered(name: str, seed: int, tag: object) -> str:
    """The program with its functions (or rules) in another order; never the same order."""
    blocks = REFERENCES[name]["blocks"]
    order = sorted(range(len(blocks)), key=lambda i: rank(seed, "order", tag, name, i))
    if order == list(range(len(blocks))):
        order = order[1:] + order[:1]
    return program(name, [blocks[i] for i in order])


def build_pairs(seed: int) -> list[dict[str, object]]:
    names = sorted(REFERENCES)
    pairs: list[dict[str, object]] = []

    def add(cls: str, number: int, a: Repo, b: Repo) -> None:
        pairs.append({"class": cls, "id": f"{cls}-{number:02d}", "a": a, "b": b})

    quads = [
        (p, q)
        for p, q in combinations(combinations(names, 2), 2)
        if not set(p) & set(q)
    ]
    for n, (left, right) in enumerate(pick(seed, "unrelated", quads, PER_CLASS), 1):
        add(
            "unrelated",
            n,
            {filename(x): program(x) for x in left},
            {filename(x): program(x) for x in right},
        )
    solo = list(permutations(names, 2))
    for n, (i, j) in enumerate(pick(seed, "boilerplate", solo, PER_CLASS), 1):
        add(
            "boilerplate",
            n,
            {STARTER["name"]: STARTER["text"], filename(i): program(i)},
            {STARTER["name"]: STARTER["text"], filename(j): program(j)},
        )
    both = list(combinations(names, 2))
    for cls, change in (("renamed", renamed), ("reordered", reordered)):
        for n, (i, j) in enumerate(pick(seed, cls, both, PER_CLASS), 1):
            add(
                cls,
                n,
                {filename(i): program(i), filename(j): program(j)},
                {
                    filename(i, "_copy"): change(i, seed, f"{cls}{n}"),
                    filename(j, "_copy"): change(j, seed, f"{cls}{n}"),
                },
            )
    triples = [t for t in permutations(names, 3)]
    for n, (i, j, k) in enumerate(pick(seed, "partial", triples, PER_CLASS), 1):
        add(
            "partial",
            n,
            {filename(i): program(i), filename(j): program(j)},
            {filename(i): program(i), filename(k): program(k)},
        )
    return pairs


def write_repo(root: Path, repo: Repo) -> None:
    for relative, text in repo.items():
        target = root / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(
            text.encode("utf-8")
        )  # exact bytes: no newline changes on Windows


def make(out: Path, seed: int) -> dict[str, object]:
    pairs = build_pairs(seed)
    index = []
    for cls in CLASSES:
        members = [p for p in pairs if p["class"] == cls]
        test_ids = {
            p["id"]
            for p in sorted(members, key=lambda p: rank(seed, "split", p["id"]))[
                :TEST_PER_CLASS
            ]
        }
        for pair in members:
            folder = f"pairs/{pair['id']}"
            write_repo(out / folder / "a", pair["a"])  # type: ignore[arg-type]
            write_repo(out / folder / "b", pair["b"])  # type: ignore[arg-type]
            index.append(
                {
                    "id": pair["id"],
                    "class": cls,
                    "split": "test" if pair["id"] in test_ids else "dev",
                    "a": f"{folder}/a",
                    "b": f"{folder}/b",
                }
            )
    document = {
        "seed": seed,
        "starter_hashes": [hashlib.sha256(STARTER["text"].encode("utf-8")).hexdigest()],
        "pairs": index,
    }
    (out / "index.json").write_text(
        json.dumps(document, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return document


def digest(folder: Path) -> str:
    """One SHA-256 over every file's relative path and bytes, in sorted order."""
    total = hashlib.sha256()
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        total.update(
            path.relative_to(folder).as_posix().encode()
            + b"\0"
            + path.read_bytes()
            + b"\0"
        )
    return total.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Make the code-similarity calibration pairs."
    )
    parser.add_argument("out", type=Path, help="a folder that does not exist yet")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="say what would be written, write nothing",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="make the files in a temporary folder and print their digest",
    )
    args = parser.parse_args(argv)
    if args.dry_run and args.check:
        parser.error("use --dry-run or --check, not both")
    count = len(CLASSES) * PER_CLASS
    if args.dry_run:
        print(
            json.dumps(
                {"ok": True, "would_write": {"pairs": count, "folder": str(args.out)}}
            )
        )
        return 0
    if args.check:
        import tempfile

        with tempfile.TemporaryDirectory() as scratch:
            make(Path(scratch), args.seed)
            print(
                json.dumps(
                    {"ok": True, "pairs": count, "digest": digest(Path(scratch))}
                )
            )
        return 0
    if args.out.exists():
        parser.error(
            "the output folder exists; give a new folder, or delete the old one"
        )
    make(args.out, args.seed)
    print(json.dumps({"ok": True, "pairs": count, "digest": digest(args.out)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
