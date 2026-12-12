"""Every variable the transcode step reads is listed in `.env.example` (PRD OPS-02)."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
READ = re.compile(r'"((?:FFMPEG|FFPROBE|FEATURE)_[A-Z0-9_]+)"')


def listed() -> set[str]:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    return set(re.findall(r"^([A-Z][A-Z0-9_]*)=", text, flags=re.MULTILINE))


def test_every_variable_the_step_reads_is_in_env_example() -> None:
    code = ROOT / "modules" / "video" / "video" / "transcode"
    read = {
        n
        for f in code.glob("*.py")
        for n in READ.findall(f.read_text(encoding="utf-8"))
    }
    assert {
        "FFMPEG_H264_ENCODER",
        "FFMPEG_TIMEOUT_SECONDS",
        "FEATURE_LOWRES_360P",
    } <= read
    assert read <= listed()


def test_the_encoder_has_no_default_so_nobody_ships_a_gpl_encoder_by_accident() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^FFMPEG_H264_ENCODER=$", text, flags=re.MULTILINE)


def test_no_transcode_variable_is_listed_twice() -> None:
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    names = re.findall(r"^((?:FFMPEG|FFPROBE)_[A-Z0-9_]*)=", text, flags=re.MULTILINE)
    assert len(names) == len(set(names))
