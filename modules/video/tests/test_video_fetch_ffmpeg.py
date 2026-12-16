"""FR-V-03: the image build takes ffmpeg only from the pinned file, checked by its SHA-256 (decision 0026).

The script runs only in a build stage; these tests give it small fake archives, never the real build."""

import hashlib
import importlib.util
import io
import tarfile
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "docker" / "fetch_ffmpeg.py"
spec = importlib.util.spec_from_file_location("fetch_ffmpeg", SCRIPT)
assert spec and spec.loader
fetch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fetch)

TOP = "ffmpeg-n1-linux64-lgpl-1"


def archive(
    tmp_path: Path, members: dict[str, bytes], links: dict[str, str] | None = None
) -> Path:
    path = tmp_path / "ff.tar.xz"
    with tarfile.open(path, "w:xz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mode = 0o644
            tar.addfile(info, io.BytesIO(data))
        for name, target in (links or {}).items():
            info = tarfile.TarInfo(name)
            info.type = tarfile.SYMTYPE
            info.linkname = target
            tar.addfile(info)
    return path


GOOD = {
    f"{TOP}/bin/ffmpeg": b"ffmpeg-bytes",
    f"{TOP}/bin/ffprobe": b"ffprobe-bytes",
    f"{TOP}/bin/ffplay": b"not-wanted",
    f"{TOP}/LICENSE.txt": b"licence text",
    f"{TOP}/doc/faq.html": b"not-wanted",
}


def test_the_hash_must_match_exactly(tmp_path: Path) -> None:
    path = archive(tmp_path, GOOD)
    good = hashlib.sha256(path.read_bytes()).hexdigest()
    fetch.verify(path, good)
    fetch.verify(path, good.upper())  # a hash is the same in either case
    with pytest.raises(fetch.BuildError, match="SHA-256"):
        fetch.verify(path, "0" * 64)
    with pytest.raises(fetch.BuildError, match="64"):
        fetch.verify(path, "abc")  # a short or empty value is never a pass


def test_only_ffmpeg_ffprobe_and_the_licence_are_taken_out(tmp_path: Path) -> None:
    dest = tmp_path / "out"
    fetch.extract(archive(tmp_path, GOOD), dest)
    assert sorted(
        p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()
    ) == [
        "LICENSE.txt",
        "bin/ffmpeg",
        "bin/ffprobe",
    ]
    assert (dest / "bin/ffmpeg").read_bytes() == b"ffmpeg-bytes"


@pytest.mark.parametrize("missing", ["bin/ffmpeg", "bin/ffprobe", "LICENSE.txt"])
def test_a_missing_program_or_licence_stops_the_build(
    tmp_path: Path, missing: str
) -> None:
    members = {k: v for k, v in GOOD.items() if not k.endswith(missing)}
    with pytest.raises(fetch.BuildError, match=missing.split("/")[-1]):
        fetch.extract(archive(tmp_path, members), tmp_path / "out")


def test_a_link_or_a_path_that_leaves_the_folder_is_refused(tmp_path: Path) -> None:
    with pytest.raises(fetch.BuildError, match="unsafe"):
        fetch.extract(
            archive(tmp_path, GOOD, links={f"{TOP}/bin/evil": "/etc/passwd"}),
            tmp_path / "out1",
        )
    bad = {**GOOD, f"{TOP}/../../outside": b"x"}
    with pytest.raises(fetch.BuildError, match="unsafe"):
        fetch.extract(archive(tmp_path, bad), tmp_path / "out2")
    assert not (tmp_path / "outside").exists()


def test_only_an_https_address_is_downloaded(tmp_path: Path) -> None:
    for url in (
        "http://example.invalid/f.tar.xz",
        "file:///etc/passwd",
        "ftp://x/y",
        "",
    ):
        with pytest.raises(fetch.BuildError, match="https"):
            fetch.download(url, tmp_path / "f", timeout=1)


def test_main_needs_both_settings_and_refuses_a_bad_address(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert fetch.main({}) == 2
    assert "FFMPEG_URL" in capsys.readouterr().err
    assert fetch.main({"FFMPEG_URL": "https://x.invalid/f"}) == 2
    assert "FFMPEG_SHA256" in capsys.readouterr().err
    code = fetch.main(
        {"FFMPEG_URL": "http://x.invalid/f", "FFMPEG_SHA256": "0" * 64,
         "FFMPEG_OUT": str(tmp_path / "o")}
    )  # fmt: skip
    assert code == 1
    assert "https" in capsys.readouterr().err
