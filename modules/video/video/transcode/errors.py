class TranscodeError(Exception):
    """A failure whose text is safe to show: it names no path, command or ffmpeg output."""
