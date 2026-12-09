"""The one place a program is started. Tests replace it with a fake (see tests/transcode)."""

import subprocess
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from . import messages
from .errors import TranscodeError


@dataclass(frozen=True)
class RunResult:
    returncode: int
    stdout: str
    stderr: str


class Runner(Protocol):
    def run(self, command: Sequence[str]) -> RunResult: ...


class SubprocessRunner:
    """Starts the program with a list of arguments (never a shell string) and a time limit."""

    def __init__(self, timeout_seconds: int) -> None:
        if timeout_seconds <= 0:
            raise TranscodeError(messages.ERR_BAD_TIME_LIMIT)
        self.timeout_seconds = timeout_seconds

    def run(self, command: Sequence[str]) -> RunResult:
        if not command:
            raise TranscodeError(messages.ERR_EMPTY_COMMAND)
        try:
            done = subprocess.run(  # noqa: S603 - fixed program, argument list, no shell
                list(command),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=self.timeout_seconds,
                stdin=subprocess.DEVNULL,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise TranscodeError(messages.ERR_TIMEOUT) from None
        except OSError:
            raise TranscodeError(messages.ERR_FFMPEG_START) from None
        return RunResult(done.returncode, done.stdout, done.stderr)
