"""Run the transcode step: encode into a temporary folder, check each result, then move the files
into the lesson folder one by one with an atomic rename (PRD C4.5, C4.8).

Re-running overwrites only `720p.mp4`, `360p.mp4` and `poster.jpg`. A failure leaves whatever was in
the lesson folder exactly as it was: if one move fails, the earlier files are put back. A machine
that stops between two moves cannot run that rollback; the earlier files are then still in the
temporary folder.
"""

import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

from . import messages
from .config import TranscodeSettings
from .errors import TranscodeError, UnrestoredError
from .ffmpeg import poster_command, remux_command, video_command
from .plan import LOW_HEIGHT, MAIN_HEIGHT, make_plan
from .probe import MediaInfo, probe
from .runner import Runner

MAIN, LOW, POSTER = "720p.mp4", "360p.mp4", "poster.jpg"


@dataclass(frozen=True)
class TranscodeResult:
    written: tuple[str, ...]
    dry_run: bool


def expected_names(lowres: bool) -> tuple[str, ...]:
    return tuple(sorted([MAIN, POSTER] + ([LOW] if lowres else [])))


def _make_video(
    runner: Runner,
    settings: TranscodeSettings,
    info: MediaInfo,
    source: Path,
    dest: Path,
    height: int,
) -> None:
    command = video_command(
        settings.ffmpeg, settings.encoder, info, str(source), str(dest), height
    )
    result = runner.run(command)
    if result.returncode != 0:
        raise TranscodeError(messages.ERR_ENCODE.format(name=dest.name))


def _check_output(
    runner: Runner,
    settings: TranscodeSettings,
    path: Path,
    height: int,
    has_audio: bool,
) -> None:
    if not path.is_file() or path.stat().st_size == 0:
        raise TranscodeError(messages.ERR_OUTPUT_WRONG.format(name=path.name))
    found = probe(runner, settings.ffprobe, path)
    wide = height * 16 // 9
    wanted = (wide, height, "h264", "aac" if has_audio else None)
    if (found.width, found.height, found.video_codec, found.audio_codec) != wanted:
        raise TranscodeError(messages.ERR_OUTPUT_WRONG.format(name=path.name))


def _commit(work: Path, out_dir: Path, names: tuple[str, ...]) -> None:
    """Move the new files into the lesson folder. If one move fails, put the earlier files back."""
    previous = work / "previous"
    previous.mkdir()
    started: list[str] = []
    try:
        for name in names:
            started.append(name)
            if (out_dir / name).is_file():
                os.replace(out_dir / name, previous / name)
            os.replace(work / name, out_dir / name)
    except BaseException as error:
        _roll_back(work, out_dir, started)
        if isinstance(error, OSError):
            raise TranscodeError(messages.ERR_WRITE) from None
        raise


def _roll_back(work: Path, out_dir: Path, started: list[str]) -> None:
    previous = work / "previous"
    lost = False
    for name in reversed(started):
        try:
            if (previous / name).exists():
                os.replace(previous / name, out_dir / name)
            elif not (work / name).exists():  # it was moved in and replaced nothing
                (out_dir / name).unlink(missing_ok=True)
        except OSError:
            lost = True
    if lost:
        raise UnrestoredError(messages.ERR_RESTORE)


def run_transcode(
    runner: Runner,
    settings: TranscodeSettings,
    source: Path,
    out_dir: Path,
    dry_run: bool = False,
) -> TranscodeResult:
    # Replacing a published video needs the re-processing flow, which is not built.
    if (out_dir / "lesson.json").exists():
        raise TranscodeError(messages.ERR_PUBLISHED)
    if not source.is_file():
        raise TranscodeError(messages.ERR_NO_SOURCE)
    info = probe(runner, settings.ffprobe, source)
    if info.audio_codec is None:  # every later step needs speech
        raise TranscodeError(messages.ERR_NO_AUDIO)
    plan = make_plan(info, settings.lowres_360p)
    names = expected_names(plan.lowres)
    if dry_run:
        return TranscodeResult(names, True)

    out_dir.mkdir(parents=True, exist_ok=True)
    # Inside the lesson folder, so the final rename never crosses a file system (it stays atomic).
    work = Path(tempfile.mkdtemp(prefix=".tmp-transcode-", dir=out_dir))
    has_audio = info.audio_codec is not None
    keep_work = False
    try:
        main = work / MAIN
        if plan.main == "remux":
            command = remux_command(settings.ffmpeg, info, str(source), str(main))
            if runner.run(command).returncode != 0:
                raise TranscodeError(messages.ERR_ENCODE.format(name=main.name))
        else:
            _make_video(runner, settings, info, source, main, MAIN_HEIGHT)
        _check_output(runner, settings, main, MAIN_HEIGHT, has_audio)
        if plan.lowres:
            low = work / LOW
            _make_video(runner, settings, info, source, low, LOW_HEIGHT)
            _check_output(runner, settings, low, LOW_HEIGHT, has_audio)
        poster = work / POSTER
        result = runner.run(
            poster_command(settings.ffmpeg, info, str(source), str(poster))
        )
        if result.returncode != 0 or not poster.is_file() or poster.stat().st_size == 0:
            raise TranscodeError(messages.ERR_POSTER)
        _commit(work, out_dir, names)
    except UnrestoredError:
        keep_work = True  # an earlier file exists only in there
        raise
    finally:
        if not keep_work:
            shutil.rmtree(work, ignore_errors=True)
    return TranscodeResult(names, False)
