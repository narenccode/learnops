"""The ffmpeg command lines. Each is a list of arguments, so no file name is ever read by a shell."""

from .limits import INPUT_LIMITS
from .probe import MediaInfo

SIZES = {720: (1280, 720), 360: (640, 360)}
POSTER_AT = 0.1  # 10% in: skips a black intro frame
# PROPOSED: OpenH264 needs a bitrate. Picture quality at these values is NOT VERIFIED.
VIDEO_BITRATE = {720: "1500k", 360: "600k"}


def video_command(
    ffmpeg: str, encoder: str, info: MediaInfo, source: str, dest: str, height: int
) -> list[str]:
    width, high = SIZES[height]
    # Fit inside the frame and pad, so the size is exactly the one B6.2 names for any source.
    fit = (
        f"scale={width}:{high}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{high}:(ow-iw)/2:(oh-ih)/2,setsar=1"
    )
    command = [
        ffmpeg, "-nostdin", "-y", "-v", "error", *INPUT_LIMITS, "-i", source,
        "-map", "0:v:0", "-vf", fit,
        "-c:v", encoder, "-b:v", VIDEO_BITRATE[height], "-pix_fmt", "yuv420p",
    ]  # fmt: skip
    if info.audio_codec:
        command += ["-map", "0:a:0", "-c:a", "aac", "-b:a", "128k"]
    else:
        command += ["-an"]
    return [*command, "-movflags", "+faststart", dest]


def remux_command(ffmpeg: str, info: MediaInfo, source: str, dest: str) -> list[str]:
    """Copy the streams unchanged into an MP4 with its index at the front."""
    sound = ["-map", "0:a:0"] if info.audio_codec else ["-an"]
    return [
        ffmpeg, "-nostdin", "-y", "-v", "error", *INPUT_LIMITS, "-i", source,
        "-map", "0:v:0", *sound, "-c", "copy",
        "-movflags", "+faststart", "-f", "mp4", dest,
    ]  # fmt: skip


def poster_command(ffmpeg: str, info: MediaInfo, source: str, dest: str) -> list[str]:
    return [
        ffmpeg, "-nostdin", "-y", "-v", "error", *INPUT_LIMITS,
        "-ss", f"{info.duration_s * POSTER_AT:.2f}", "-i", source,
        "-frames:v", "1", "-q:v", "3", dest,
    ]  # fmt: skip
