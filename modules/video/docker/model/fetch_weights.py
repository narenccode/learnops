"""Put the lab model's weights in a folder and check them (decision 0032).

    python fetch_weights.py <folder> [--dry-run | --check] [--config FILE]

Two files of Qwen2.5-7B-Instruct (Q4_K_M, Apache-2.0) from the model's own publisher on Hugging Face, at one pinned
revision. A file is kept only when its size and SHA-256 both equal the values of the decision record; a download that
does not match is deleted. Standard library only (a `--config` file also needs PyYAML, which the project already pins). Run it on the lab VM, and only after the owner has said to download:
it fetches about 4.4 GiB.

--dry-run  says what would be downloaded and changes nothing.
--check    reads the folder only: exit 0 when both files are there and correct, 1 otherwise.
--config   a YAML file of non-secret options with the option names as keys: `folder`, `dry-run`, `check`
           (decision 0020). The command line wins over the file. A bad file, an unknown key or a wrong type is exit 2.
Exit codes (OPS-05): 0 done or OK, 1 `--check` found a problem, 2 an error.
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


class ConfigError(Exception):
    """The --config file cannot be used. The text says what to write instead."""


CONFIG_KEYS = {"folder": str, "dry-run": bool, "check": bool}


def read_config(path: Path) -> dict[str, object]:
    """The options of a --config file (decision 0020): YAML, `safe_load`, the option names as keys."""
    try:
        import yaml  # only a --config file needs it; the rest is standard library
    except ImportError:
        raise ConfigError(
            "--config needs PyYAML, which the project pins in requirements.txt."
        ) from None

    class Loader(yaml.SafeLoader):
        def construct_mapping(
            self, node: yaml.MappingNode, deep: bool = False
        ) -> dict[object, object]:
            keys = [k.value for k, _ in node.value if isinstance(k, yaml.ScalarNode)]
            if len(keys) != len(
                set(keys)
            ):  # keeping the last value could switch a dry run off
                raise ConfigError(
                    f"The config file {path.name} repeats a key. Write each key once."
                )
            return super().construct_mapping(node, deep=deep)

    try:
        loaded = yaml.load(path.read_text(encoding="utf-8"), Loader=Loader)  # noqa: S506 - a SafeLoader
    except ConfigError:
        raise
    except (OSError, UnicodeDecodeError, yaml.YAMLError):
        raise ConfigError(
            f"The config file {path.name} could not be read as YAML. Check that it exists and is valid."
        ) from None
    if not isinstance(loaded, dict):
        raise ConfigError(
            f"The config file {path.name} must be a list of keys and values, such as `dry-run: true`."
        )
    for key, value in loaded.items():
        if key not in CONFIG_KEYS:
            raise ConfigError(
                f"The config file has the key {key!r}, which is not an option. Use: {', '.join(CONFIG_KEYS)}."
            )
        if not isinstance(value, CONFIG_KEYS[key]):
            wanted = "text" if CONFIG_KEYS[key] is str else "true or false"
            raise ConfigError(f"The config file key {key!r} must be {wanted}.")
    return dict(loaded)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="fetch_weights", description=__doc__.splitlines()[0]
    )
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--config", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    try:
        options = read_config(args.config) if args.config else {}
        # The command line wins; a flag can only switch an option on (decision 0020).
        folder = args.folder or (
            Path(str(options["folder"])) if "folder" in options else None
        )
        dry_run = args.dry_run or bool(options.get("dry-run", False))
        check = args.check or bool(options.get("check", False))
        if folder is None:
            raise ConfigError(
                "Name the weights folder on the command line or as `folder:` in the config file."
            )
        if dry_run and check:
            raise ConfigError(
                "--dry-run and --check cannot be used together. Use one of them."
            )
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    args.folder, args.dry_run, args.check = folder, dry_run, check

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
