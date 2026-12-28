"""The gateway's container keeps the rules of the machine it runs on (SEC-01, OPS-04).

These read the files; the image itself is built by hand (libs/lti/README.md).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

LTI = Path(__file__).resolve().parents[1]
DOCKERFILE = (LTI / "Dockerfile").read_text(encoding="utf-8")


def command() -> list[str]:
    [line] = [x for x in DOCKERFILE.splitlines() if x.startswith("CMD ")]
    return list(json.loads(line.removeprefix("CMD ")))


def value_of(option: str) -> str:
    arguments = command()
    return arguments[arguments.index(option) + 1]


def test_it_listens_on_loopback_and_believes_only_the_local_proxy() -> None:
    assert value_of("--host") == "127.0.0.1" and value_of("--port") == "8000"
    assert value_of("--forwarded-allow-ips") == "127.0.0.1"
    assert "--proxy-headers" in command()


def test_no_raw_access_log_and_not_root() -> None:
    assert "--no-access-log" in command()
    assert "\nUSER learnops\n" in DOCKERFILE


def test_compose_takes_the_settings_and_the_ca_from_outside_the_repository() -> None:
    service = yaml.safe_load(
        (LTI / "compose.gateway.yaml").read_text(encoding="utf-8")
    )["services"]["lti-gateway"]
    assert service["network_mode"] == "host" and "ports" not in service
    assert "GATEWAY_ENV_FILE" in service["env_file"]
    assert service["environment"] == {"SSL_CERT_FILE": "/run/certs/moodle-ca.crt"}
    [mount] = service["volumes"]
    assert "GATEWAY_CA_FILE" in mount and mount.endswith(":/run/certs/moodle-ca.crt:ro")


def test_the_image_holds_what_the_gateway_imports(tmp_path: Path) -> None:
    """The course-link writer imports `moodle_ws` only when it is turned on, so a missing library
    would not show at start-up. Lay the files out as the COPY lines say and import from them."""
    assert "\nWORKDIR /app\n" in DOCKERFILE
    assert "\nRUN pip install --no-cache-dir -r requirements.txt\n" in DOCKERFILE
    app = tmp_path / "app"
    app.mkdir()
    for line in DOCKERFILE.splitlines():
        words = line.split()
        if len(words) == 3 and words[0] == "COPY" and words[1] != "requirements.txt":
            shutil.copytree(
                LTI.parents[1] / words[1],
                app / words[2],
                ignore=shutil.ignore_patterns("__pycache__", "tests"),
            )
    code = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "import lti.gateway.app, lti.gateway.course_link, moodle_ws\n"
        "assert all(m.__file__.startswith(sys.argv[1]) for m in (lti, moodle_ws))\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(app)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr[-800:]
