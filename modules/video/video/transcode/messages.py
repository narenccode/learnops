"""Every user-facing string of the transcode step in one place (PRD UI-05).

None of them quotes a path, a command line or ffmpeg's own text: that text can hold a file name.
"""

PROGRAM_HELP = "Make 720p.mp4, optional 360p.mp4 and poster.jpg from an uploaded video."
HELP_SOURCE = "The uploaded video file."
HELP_OUT = "The lesson folder the three files are written into."
HELP_DRY_RUN = "Show what would be made; run no encode and write nothing."
HELP_CHECK = "Read-only: exit 0 if every expected file is present, 1 if not."
HELP_CONFIG = (
    "A file of NAME=value lines that takes the place of environment variables."
)

ERROR = "Error: {message}"
ERR_UNEXPECTED = (
    "The step stopped on an unexpected {kind}. Nothing was changed; try again."
)
ERR_BOTH_MODES = "Use either --dry-run or --check, not both."
ERR_NEED_ENCODER = (
    "FFMPEG_H264_ENCODER is not set. Set it to the H.264 encoder of the approved ffmpeg build "
    "(design question Q10), then run the step again."
)
ERR_BAD_ENCODER = (
    "FFMPEG_H264_ENCODER may only hold letters, digits, underscores and hyphens."
)
ERR_BAD_FLAG = "{name} must be true or false."
ERR_BAD_TIMEOUT = "FFMPEG_TIMEOUT_SECONDS must be a whole number of seconds above 0."
ERR_BAD_CONFIG_LINE = (
    "The --config file has a line that is not NAME=value. Fix it and run again."
)
ERR_UNKNOWN_SETTING = (
    "The --config file sets {name}, which this step does not use. Remove the line."
)
ERR_CONFIG_UNREADABLE = (
    "The --config file could not be read. Check the path and run again."
)

ERR_NO_SOURCE = "The uploaded video was not found. Upload it again, then run the step."
ERR_PROBE = "The file could not be read as a video. Choose a different recording."
ERR_NO_VIDEO = "The file has no video track. Choose a different recording."
ERR_NO_DURATION = "The video has no length. Choose a different recording."
ERR_FFMPEG_START = "ffmpeg could not be started. Check FFMPEG_PATH and try again."
ERR_TIMEOUT = "Converting took too long and was stopped. Try again, or raise FFMPEG_TIMEOUT_SECONDS."
ERR_ENCODE = "Converting the video to {name} failed. The lesson folder was not changed; try again."
ERR_POSTER = (
    "No poster picture could be made. The lesson folder was not changed; try again."
)
ERR_OUTPUT_WRONG = "The converted {name} is not the expected video. The lesson folder was not changed; try again."
ERR_WRITE = "The result could not be saved into the lesson folder. Check the free space and try again."

OUT_WROTE = "Wrote {names}."
OUT_WOULD = "Would write {names} (dry run: nothing was run or written)."
OUT_PRESENT = "All expected files are present: {names}."
OUT_MISSING = "Missing or empty: {names}. Run the step to make them."
