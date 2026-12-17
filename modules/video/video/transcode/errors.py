class TranscodeError(Exception):
    """A failure whose text is safe to show: it names no path, command or ffmpeg output."""


class UnrestoredError(TranscodeError):
    """A save failed and an earlier output could not be put back; its folder must be kept."""
