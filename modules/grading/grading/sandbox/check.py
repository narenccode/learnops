"""`--check`: what can be proved from inside containers on the sandbox host (design 9.2.4).

It starts short containers that run a fixed probe and no learner code. It cannot see the host's
firewall, so a failed lookup here does not show the query was dropped.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from docker.errors import DockerException, ImageNotFound
from requests.exceptions import RequestException

from grading.sandbox.docker_backend import LABEL, PROBE, USER

# As `sandbox-images/digests.txt` names them.
IMAGE_NAMES = ("learnops-clone-helper:latest", "learnops-check-python312:latest")
# Internal, metadata, IPv6 and a host that is not allowed (documentation addresses).
BLOCKED = (
    ("10.0.0.1", 22),
    ("169.254.169.254", 80),
    ("2001:db8::1", 443),
    ("192.0.2.1", 443),
)
LOOKUP = (
    "import socket,sys\n"
    "try:\n socket.getaddrinfo(sys.argv[1], 443)\n"
    "except OSError:\n sys.exit(0)\n"
    "sys.exit(1)\n"
)
PROBE_WAIT_S = 30  # a probe takes a few seconds
OTHER_NAME = "not-approved.example.test"


def listed_images(path: Path) -> dict[str, str]:
    """The approved list: one `name:tag digest` per line."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split() for line in lines if line.strip() and line[0] != "#")


def _fails(client: Any, image: str, network: str, script: str, *args: str) -> bool:
    """True when the probe could not reach its target. Anything else that goes wrong is False,
    including a probe that does not end. It carries the sandbox label, so the reaper removes one
    that is left behind."""
    try:
        probe = client.containers.run(
            image,
            entrypoint=["python", "-I", "-c", script, *args],
            network_mode=network,
            user=USER,
            read_only=True,
            cap_drop=["ALL"],
            security_opt=["no-new-privileges"],
            labels={LABEL: "1"},
            detach=True,
        )
    except (DockerException, RequestException):
        return False
    try:
        return bool(probe.wait(timeout=PROBE_WAIT_S)["StatusCode"] == 0)
    except (DockerException, RequestException):
        return False
    finally:
        with contextlib.suppress(DockerException, RequestException):
            probe.remove(force=True)


def clone_subnets(client: Any, network: str) -> list[str]:
    """The ranges Docker gave the clone network; empty when it cannot say."""
    try:
        attrs = client.networks.get(network).attrs
        return [str(c["Subnet"]) for c in attrs["IPAM"]["Config"] if c.get("Subnet")]
    except (DockerException, RequestException, KeyError, TypeError, AttributeError):
        return []


def run_checks(
    client: Any, images: Mapping[str, str], clone_network: str
) -> Iterator[tuple[str, bool]]:
    present: dict[str, str] = {}
    for name in IMAGE_NAMES:
        digest = images.get(name)
        ok = False
        if digest:
            try:
                client.images.get(digest)
                ok, present[name] = True, digest
            except ImageNotFound:
                pass
        yield f"image {name} is listed and on this host", ok
    image = present.get(IMAGE_NAMES[0])
    if image is None:
        yield "network probes ran", False
        return
    for network in (clone_network, "none"):
        for host, port in BLOCKED:
            yield (
                f"{network}: cannot connect to {host} port {port}",
                _fails(client, image, network, PROBE, host, str(port)),
            )
        yield (
            f"{network}: a name that is not approved does not resolve",
            _fails(client, image, network, LOOKUP, OTHER_NAME),
        )
