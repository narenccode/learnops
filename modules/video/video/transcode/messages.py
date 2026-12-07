"""Every user-facing string of the transcode step in one place (PRD UI-05).

None of them quotes a path, a command line or ffmpeg's own text: that text can hold a file name.
"""

ERR_PROBE = "The file could not be read as a video. Choose a different recording."
ERR_NO_VIDEO = "The file has no video track. Choose a different recording."
ERR_NO_DURATION = "The video has no length. Choose a different recording."
ERR_FFMPEG_START = "ffmpeg could not be started. Check FFMPEG_PATH and try again."
ERR_TIMEOUT = "Converting took too long and was stopped. Try again, or raise FFMPEG_TIMEOUT_SECONDS."
ERR_EMPTY_COMMAND = "No program was named, so nothing was run. Report this as a fault."
ERR_BAD_TIME_LIMIT = (
    "The time limit must be above 0 seconds. Check FFMPEG_TIMEOUT_SECONDS."
)
