"""FR-V-03 (part only): the ffmpeg helper, i.e. one program runner and the ffprobe reader.

Captions, slide index and the manifest step can use it. The transcode step itself is not here yet.
ffmpeg and ffprobe are started as separate programs, never linked (design Q10). NOT VERIFIED on a
real ffmpeg build: tested with a fake runner only.
"""
