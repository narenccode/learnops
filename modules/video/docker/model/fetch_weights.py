"""Put the lab model's weights in a folder and check them (decision 0032).

    python fetch_weights.py <folder> [--dry-run | --check]

Two files of Qwen2.5-7B-Instruct (Q4_K_M, Apache-2.0) from the model's own publisher on Hugging Face, at one pinned
revision. A file is kept only when its size and SHA-256 both equal the values of the decision record; a download that
does not match is deleted. Standard library only. Run it on the lab VM, and only after the owner has said to download:
it fetches about 4.4 GiB.

--dry-run  says what would be downloaded and changes nothing.
--check    reads the folder only: exit 0 when both files are there and correct, 1 otherwise.
Undo: delete the two files (or the folder). Nothing else is written.
"""

import argparse
import hashlib
import sys
import urllib.request
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

REPOSITORY = "Qwen/Qwen2.5-7B-Instruct-GGUF"
REVISION = "bb5d59e06d9551d752d08b292a50eb208b07ab1f"
CHUNK = 1024 * 1024


@dataclass(frozen=True)
class Weight:
    name: str
    size: int
    sha256: str


# Sizes and SHA-256 values as listed by the Hugging Face API on 2026-12-19 (decision 0032).
FILES = (
    Weight(
        "qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf",
        3_993_201_344,
        "dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db",
    ),
    Weight(
        "qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf",
        689_872_288,
        "539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a",
    ),
)

Download = Callable[[str, Path], None]


class WeightsError(Exception):
    """A file that does not match the decision record; the text names the file, never a path."""


def url_of(weight: Weight) -> str:
    return f"https://huggingface.co/{REPOSITORY}/resolve/{REVISION}/{weight.name}"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while block := handle.read(CHUNK):
            digest.update(block)
    return digest.hexdigest()


def problem(path: Path, weight: Weight) -> str | None:
    """None when the file is there with the right size and SHA-256; otherwise what is wrong."""
    if not path.is_file():
        return f"{weight.name}: missing"
    if path.stat().st_size != weight.size:
        return f"{weight.name}: wrong size"
    if sha256_of(path) != weight.sha256:
        return f"{weight.name}: SHA-256 does not match"
    return None


def download(url: str, target: Path) -> None:
    with urllib.request.urlopen(url, timeout=60) as reply, target.open("wb") as out:  # noqa: S310 - https, fixed address
        while block := reply.read(CHUNK):
            out.write(block)


def fetch_one(weight: Weight, folder: Path, fetch: Download = download) -> None:
    final = folder / weight.name
    if problem(final, weight) is None:
        return
    part = folder / (weight.name + ".part")
    try:
        fetch(url_of(weight), part)
        found = problem(part, Weight(part.name, weight.size, weight.sha256))
        if found is not None:
            raise WeightsError(found.replace(part.name, weight.name))
        part.replace(final)
    finally:
        part.unlink(missing_ok=True)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fetch_weights", description=__doc__.splitlines()[0]
    )
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)

    if args.check:
        found = [p for w in FILES if (p := problem(args.folder / w.name, w))]
        print(
            "\n".join(found) if found else "both weight files are present and correct"
        )
        return 1 if found else 0
    if args.dry_run:
        for weight in FILES:
            state = problem(args.folder / weight.name, weight)
            print(f"{weight.name}: {'would download' if state else 'already correct'}")
        return 0
    try:
        args.folder.mkdir(parents=True, exist_ok=True)
        for weight in FILES:
            fetch_one(weight, args.folder)
            print(f"{weight.name}: ok")
    except (WeightsError, OSError) as error:
        print(f"Weights not ready: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
