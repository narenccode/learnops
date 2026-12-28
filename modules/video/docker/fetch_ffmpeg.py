"""Image build stage only: fetch the pinned ffmpeg build, check its SHA-256, and take out what the image needs.

Decision 0026: the LGPL static build of BtbN/FFmpeg-Builds, unmodified, started as a separate program
and never linked. This script runs in a throwaway build stage, so it is not part of the running image.
It downloads over https only, refuses a file whose SHA-256 differs, takes out only `bin/ffmpeg`,
`bin/ffprobe` and `LICENSE.txt`, and refuses links and paths that leave the archive's folder.

Settings come from the environment: FFMPEG_URL, FFMPEG_SHA256, and FFMPEG_OUT (default /out).
Exit codes: 0 done, 1 the build must stop (bad hash, bad archive, bad address), 2 a setting is missing.
"""

import hashlib
import os
import shutil
import sys
import tarfile
import urllib.request
from collections.abc import Mapping
from pathlib import Path, PurePosixPath

WANTED = ("bin/ffmpeg", "bin/ffprobe", "LICENSE.txt")
CHUNK = 1024 * 1024


class BuildError(Exception):
    """A reason the build must stop. The message names no secret (there is none in this script)."""


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(path: Path, expected: str) -> None:
    want = expected.strip().lower()
    if len(want) != 64 or any(c not in "0123456789abcdef" for c in want):
        raise BuildError("FFMPEG_SHA256 must be 64 hexadecimal digits.")
    if sha256_of(path) != want:
        raise BuildError(
            "The downloaded file's SHA-256 differs from FFMPEG_SHA256. Nothing was installed."
        )


def download(url: str, target: Path, timeout: int) -> None:
    if not url.startswith("https://"):
        raise BuildError("FFMPEG_URL must be an https address.")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as reply, target.open(
            "wb"
        ) as out:  # noqa: S310 - https only, checked above
            shutil.copyfileobj(reply, out, CHUNK)
    except OSError as error:
        raise BuildError(f"The download failed ({type(error).__name__}).") from None


def extract(archive: Path, dest: Path) -> None:
    """Write the wanted files below `dest`, under the same relative names (for example `bin/ffmpeg`)."""
    found: set[str] = set()
    with tarfile.open(archive, "r:xz") as tar:
        members = tar.getmembers()
        for (
            member
        ) in members:  # look at everything first: one unsafe entry stops the build
            parts = PurePosixPath(member.name).parts
            if (
                member.name.startswith("/")
                or ".." in parts
                or member.issym()
                or member.islnk()
            ):
                raise BuildError(
                    "The archive holds a link or a path that leaves its folder (unsafe)."
                )
        for member in members:
            if not member.isfile():
                continue
            relative = "/".join(
                PurePosixPath(member.name).parts[1:]
            )  # without the top folder
            if relative not in WANTED:
                continue
            source = tar.extractfile(member)
            if source is None:
                continue
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("wb") as out:
                shutil.copyfileobj(source, out, CHUNK)
            found.add(relative)
    for name in WANTED:
        if name not in found:
            raise BuildError(f"The archive has no {name}.")


def main(env: Mapping[str, str]) -> int:
    url = env.get("FFMPEG_URL", "").strip()
    expected = env.get("FFMPEG_SHA256", "").strip()
    if not url:
        print("FFMPEG_URL is not set.", file=sys.stderr)
        return 2
    if not expected:
        print("FFMPEG_SHA256 is not set.", file=sys.stderr)
        return 2
    out = Path(env.get("FFMPEG_OUT", "/out"))
    work = out / "download.tar.xz"
    try:
        out.mkdir(parents=True, exist_ok=True)
        download(url, work, timeout=300)
        verify(work, expected)
        extract(work, out)
    except (BuildError, tarfile.TarError) as error:
        print(
            str(error)
            if isinstance(error, BuildError)
            else "The archive cannot be read.",
            file=sys.stderr,
        )
        return 1
    finally:
        work.unlink(missing_ok=True)
    print("ffmpeg, ffprobe and the licence file are in place; SHA-256 matched.")
    return 0


if __name__ == "__main__":
    sys.exit(main(os.environ))
