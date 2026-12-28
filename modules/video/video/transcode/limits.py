"""What ffmpeg and ffprobe may open when they read an upload (FR-V-03, design section 9).

An uploaded file is not trusted. ffmpeg can open network addresses and can read a playlist that names
other files, so every call that reads an upload says: local files only (`file`), and only the MP4/MOV
and Matroska/WebM families (the demuxer names are `mov` and `matroska`, which also cover `mp4` and
`webm`). The options go before `-i`, because they apply to the input that follows. They are one shared
constant so that no command is left without them.
"""

INPUT_LIMITS: tuple[str, ...] = (
    "-protocol_whitelist",
    "file",
    "-format_whitelist",
    "mov,matroska,webm",
)
