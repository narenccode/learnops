"""FR-V-03: what is made from a source, and which ffmpeg commands make it."""

import pytest
from video.transcode.ffmpeg import poster_command, remux_command, video_command
from video.transcode.plan import make_plan
from video.transcode.probe import MediaInfo, parse_probe

from fake_ffmpeg import probe_json


def info(**changes: object) -> MediaInfo:
    base = dict(
        width=1920,
        height=1080,
        video_codec="h264",
        audio_codec="aac",
        duration_s=600.0,
        pix_fmt="yuv420p",
        sample_aspect_ratio="1:1",
        rotation=0,
    )
    base.update(changes)
    return MediaInfo(**base)  # type: ignore[arg-type]


def test_parse_probe_reads_codecs_size_and_duration() -> None:
    result = parse_probe(
        probe_json(width=1280, height=720, video="h264", audio="aac", duration=61.5)
    )
    assert result == MediaInfo(1280, 720, "h264", "aac", 61.5, "yuv420p", "1:1", 0)


def test_parse_probe_allows_no_audio() -> None:
    assert parse_probe(probe_json(audio=None)).audio_codec is None


def test_parse_probe_rejects_a_file_without_video() -> None:
    import pytest

    from video.transcode.errors import TranscodeError

    with pytest.raises(TranscodeError):
        parse_probe(
            '{"streams": [{"codec_type": "audio"}], "format": {"duration": "5"}}'
        )


def test_parse_probe_rejects_garbage() -> None:
    import pytest

    from video.transcode.errors import TranscodeError

    with pytest.raises(TranscodeError):
        parse_probe("not json")


def test_a_1080p_source_is_transcoded_to_720p() -> None:
    plan = make_plan(info(), lowres=False)
    assert plan.main == "transcode"
    assert plan.lowres is False


def test_a_source_already_720p_h264_aac_is_remuxed_not_re_encoded() -> None:
    plan = make_plan(info(width=1280, height=720), lowres=False)
    assert plan.main == "remux"


def test_720p_with_another_audio_codec_is_transcoded() -> None:
    assert (
        make_plan(info(width=1280, height=720, audio_codec="mp3"), lowres=False).main
        == "transcode"
    )


def test_720p_without_audio_is_remuxed() -> None:
    assert (
        make_plan(info(width=1280, height=720, audio_codec=None), lowres=False).main
        == "remux"
    )


def test_720p_with_another_video_codec_is_transcoded() -> None:
    assert (
        make_plan(info(width=1280, height=720, video_codec="vp9"), lowres=False).main
        == "transcode"
    )


def test_360p_is_planned_only_when_the_flag_is_on() -> None:
    assert make_plan(info(), lowres=True).lowres is True
    assert make_plan(info(), lowres=False).lowres is False


def test_720p_command_is_exact_size_with_chosen_encoder_and_aac() -> None:
    command = video_command("ffmpeg", "libx264", info(), "in.mov", "out/720p.mp4", 720)
    text = " ".join(command)
    assert command[0] == "ffmpeg"
    assert "scale=1280:720" in text and "pad=1280:720" in text
    assert command[command.index("-c:v") + 1] == "libx264"
    assert command[command.index("-c:a") + 1] == "aac"
    assert command[-1] == "out/720p.mp4"
    assert "-nostdin" in command


def test_360p_command_is_640_by_360() -> None:
    text = " ".join(video_command("ffmpeg", "enc", info(), "in.mov", "o/360p.mp4", 360))
    assert "scale=640:360" in text and "pad=640:360" in text


def test_the_command_is_a_list_never_a_shell_string() -> None:
    command = video_command(
        "ffmpeg", "libx264", info(), "a b; rm -rf x.mov", "o.mp4", 720
    )
    assert "a b; rm -rf x.mov" in command


def test_audioless_source_maps_no_audio() -> None:
    command = video_command(
        "ffmpeg", "libx264", info(audio_codec=None), "in.mov", "o.mp4", 720
    )
    assert "-an" in command and "-c:a" not in command


def test_poster_is_one_frame_ten_percent_in() -> None:
    command = poster_command(
        "ffmpeg", info(duration_s=600.0), "in.mov", "out/poster.jpg"
    )
    assert command[command.index("-ss") + 1] == "60.00"
    assert command[command.index("-frames:v") + 1] == "1"
    assert command[-1] == "out/poster.jpg"


@pytest.mark.parametrize(("height", "rate"), [(720, "1500k"), (360, "600k")])
def test_each_size_has_a_set_video_bitrate(height: int, rate: str) -> None:
    command = video_command("ffmpeg", "enc", info(), "in.mov", "o.mp4", height)
    assert command[command.index("-b:v") + 1] == rate


@pytest.mark.parametrize(
    "changes",
    [
        {"pix_fmt": "yuv444p"},
        {"pix_fmt": ""},
        {"sample_aspect_ratio": "2:1"},
        {"rotation": -90},
    ],
)
def test_a_720p_h264_picture_a_browser_cannot_show_as_is_is_transcoded(
    changes: dict[str, object],
) -> None:
    source = info(width=1280, height=720, **changes)
    assert make_plan(source, lowres=False).main == "transcode"


@pytest.mark.parametrize("sar", ["1:1", "0:1", ""])
def test_square_or_unstated_pixels_are_remuxed(sar: str) -> None:
    source = info(width=1280, height=720, sample_aspect_ratio=sar)
    assert make_plan(source, lowres=False).main == "remux"


def test_parse_probe_reads_pixel_format_pixel_shape_and_rotation() -> None:
    found = parse_probe(probe_json(pix_fmt="yuv444p", sar="2:1", rotation=-90))
    assert (found.pix_fmt, found.sample_aspect_ratio, found.rotation) == (
        "yuv444p",
        "2:1",
        -90,
    )


def test_the_remux_command_copies_streams_into_a_faststart_mp4() -> None:
    command = remux_command("ffmpeg", info(), "in.mkv", "out/720p.mp4")
    assert command[command.index("-c") + 1] == "copy"
    assert command[command.index("-movflags") + 1] == "+faststart"
    assert command[command.index("-f") + 1] == "mp4"
    assert command[-1] == "out/720p.mp4"
    assert "-an" in remux_command("ffmpeg", info(audio_codec=None), "in.mkv", "o.mp4")
