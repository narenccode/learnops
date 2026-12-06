# Video transcode step (FR-V-03)

Makes `720p.mp4` (H.264/AAC, 1280x720), the optional `360p.mp4` (640x360) and `poster.jpg` from one
uploaded video. A source that already is 1280x720 H.264/AAC is copied, not encoded again.

**Status: tested against a fake ffmpeg only. NOT VERIFIED on a real ffmpeg, and not connected to the
job queue or a web page.** It must not be relied on before design question Q10 (the LGPL ffmpeg
build) is answered.

## Install
Needs ffmpeg and ffprobe. They run as separate programs and are not linked or added to
`requirements.txt`. Use the build the guide approves (Q10); `libx264` is GPL and is not approved.

## Configure
Environment variables (or `--config <file>` with `NAME=value` lines; the file wins over the
environment): `FFMPEG_H264_ENCODER` (required, no default), `FFMPEG_PATH`, `FFPROBE_PATH`,
`FFMPEG_TIMEOUT_SECONDS` (default 7200), `FEATURE_LOWRES_360P` (default `false`).

## Use
```
python -m video.transcode <source file> <lesson folder> [--dry-run] [--check] [--config FILE]
```
Run from `modules/video`. `--dry-run` runs no encode and writes nothing. `--check` only looks for
the expected files (exit 0 all there, 1 some missing). Errors exit 2.

## Undo
Delete the files it names (`720p.mp4`, `360p.mp4`, `poster.jpg`) from the lesson folder. Re-running is
safe: it replaces only those three files. `video remove <lesson>` will undo a whole lesson later.

## Limits
Local folders only; it moves into object storage through the storage adapter (FR-V-12) once the job
step wires the two together. It does not write `lesson.json` (FR-V-08 does, last).
