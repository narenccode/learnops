# Video transcode step (FR-V-03)

Makes `720p.mp4` (H.264/AAC, 1280x720), the optional `360p.mp4` (640x360) and `poster.jpg` from one
uploaded video. A source that already is 1280x720 H.264 (yuv420p, square pixels, not rotated) with AAC audio is not
encoded again: its streams are copied into a new MP4 with faststart.

**Status: tested against a fake ffmpeg only. NOT VERIFIED on a real ffmpeg, and not connected to the
job queue or a web page.** It must not be relied on before design question Q10 (the LGPL ffmpeg
build) is answered.

## Install
Needs ffmpeg and ffprobe. They run as separate programs and are not linked or added to
`requirements.txt`. Use the build the guide approves (decision 0026, in the Docker image); `libx264` is GPL and is not approved.

## Configure
Environment variables: `FFMPEG_H264_ENCODER` (required, no default), `FFMPEG_PATH`, `FFPROBE_PATH`,
`FFMPEG_TIMEOUT_SECONDS` (default 7200), `FEATURE_LOWRES_360P` (default `false`).

`--config <file>` is a YAML file with `source`, `out-dir`, `dry-run` and `check`; the command line
wins over it (decision 0020). A repeated or unknown key is refused.

The video bitrate is 1500 kbit/s for 720p and 600 kbit/s for 360p (**PROPOSED**; picture quality not
verified). The frame is exactly 1280x720 (or 640x360): other shapes get black bars.

## Use
```
python -m video.transcode <source file> <lesson folder> [--dry-run] [--check] [--config FILE]
```
Run from `modules/video`. `--dry-run` runs no encode and writes nothing. `--check` only looks for
the expected files (exit 0 all there, 1 some missing). Errors exit 2.

## Checks and failures
Each output must be H.264 at its size, with AAC audio when the source has audio and none when it has none.
The three files are moved in one by one. If a move fails, the earlier files are put back; if they cannot be,
they stay in `previous/` inside the `.tmp-transcode-*` folder of the lesson folder and the message says so.
A machine that stops between two moves cannot roll back: look in the same place.

## Undo
Delete the files it names (`720p.mp4`, `360p.mp4`, `poster.jpg`) from the lesson folder. Re-running is
safe: it replaces only those three files. `video remove <lesson>` will undo a whole lesson later.

## Limits
A published lesson (`lesson.json` in the folder) is refused. No audit entry is written yet (OPS-06): the
writer (`libs/audit_log`) exists but this command does not call it.
Local folders only; it moves into object storage through the storage adapter (FR-V-12) once the job
step wires the two together. It does not write `lesson.json` (FR-V-08 does, last).

## Recordings without sound

A source with no audio track is refused before anything is made: captions and chapters need speech, and the
lesson file needs AAC audio.
