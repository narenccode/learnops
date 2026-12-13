"""The gateway's container keeps the rules of the machine it runs on (SEC-01, OPS-04).

These read the files; the image itself is built by hand (libs/lti/README.md).
"""

from __future__ import annotations

import json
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
