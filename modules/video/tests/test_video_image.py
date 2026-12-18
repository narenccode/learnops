"""OPS-10: the built image can start the worker's modules and run a job step.

Builds the image, so it runs only when asked: set DOCKER_IMAGE_TESTS=1 (needs Docker).
"""

import os
import subprocess
from pathlib import Path

import pytest
from video.jobs.pipeline import PIPELINE

REPO = Path(__file__).resolve().parents[3]
TAG = "learnops-video:image-test"

pytestmark = pytest.mark.skipif(
    os.environ.get("DOCKER_IMAGE_TESTS") != "1", reason="DOCKER_IMAGE_TESTS is not 1"
)


def docker(*args: str, stdin: str | None = None) -> str:
    done = subprocess.run(
        ["docker", *args], cwd=REPO, input=stdin, capture_output=True, text=True,
        encoding="utf-8", timeout=900, check=False,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr[-3000:]
    return done.stdout


def test_the_image_starts_the_worker_and_runs_its_steps() -> None:
    docker("build", "-q", "-f", "modules/video/Dockerfile", "-t", TAG, ".")
    # The worker module and everything its poll imports.
    docker(
        "run",
        "--rm",
        TAG,
        "python",
        "-c",
        "import video.worker, video.jobs.poll, video.jobs.runner, video.jobs.store, psycopg",
    )
    check = (REPO / "modules/video/tests/image_check.py").read_text(encoding="utf-8")
    out = docker(
        "run", "--rm", "-i", "--network", "none",
        "-e", "MEDIA_STORAGE=local", "-e", "MEDIA_ROOT=/tmp/media",
        "-e", "MODEL_PROVIDER=fake", "-e", "MODEL_ALLOW_FAKE=true", "-e", "LEARNOPS_ENV=test",
        "-e", "FEATURE_SUMMARIES=true", TAG, "python", "-", stdin=check,
    )  # fmt: skip
    steps = [line for line in out.splitlines() if line.startswith("STEP ")]
    # One line per pipeline step; counted from PIPELINE so a new step cannot break this test again.
    assert len(steps) == len(PIPELINE), out
    # A missing library or schema shows as an import error or a step's "unexpected error".
    assert not [line for line in steps if "unexpected" in line], out
    assert "No module named" not in out and "/contracts" not in out, out
    assert '"title": "Hello"' in out, out


def test_the_image_has_the_lgpl_ffmpeg_and_refuses_other_inputs() -> None:
    """FR-V-03, decision 0026: no GPL or non-free option, both encoders, the licence text, and the input limit
    refuses a container outside the allowed families (generated clips only, nothing real)."""
    docker("build", "-q", "-f", "modules/video/Dockerfile", "-t", TAG, ".")
    script = """
set -e
ffmpeg -version | head -1
if ffmpeg -version | grep -q -E -e '--enable-(gpl|nonfree)'; then echo GPL-OPTION; fi
ffmpeg -encoders 2>/dev/null | grep -E ' (libopenh264|aac) '
test -s /usr/share/doc/video-ffmpeg/LICENSE.txt && echo LICENCE-PRESENT
cd /tmp
ffmpeg -nostdin -v error -y -f lavfi -i testsrc=size=320x240:rate=5:duration=1 -c:v mpeg4 a.avi
ffmpeg -nostdin -v error -y -f lavfi -i testsrc=size=320x240:rate=5:duration=1 -c:v libopenh264 a.mp4
L='-protocol_whitelist file -format_whitelist mov,matroska,webm'
ffprobe -v error $L a.mp4 && echo MP4-ALLOWED
ffprobe -v error $L a.avi 2>/dev/null || echo AVI-REFUSED
"""
    # `sh -c`, not stdin: a Windows host would turn the line ends of piped text into CR LF.
    out = docker("run", "--rm", "--network", "none", TAG, "sh", "-c", script)
    assert "ffmpeg version n8.1.3" in out
    assert "GPL-OPTION" not in out
    assert "libopenh264" in out and " aac " in out
    assert "LICENCE-PRESENT" in out
    assert "MP4-ALLOWED" in out
    assert "AVI-REFUSED" in out
