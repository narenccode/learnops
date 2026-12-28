"""FR-G-02: the clone-helper image is what design 9.2.3 asks for (static checks; T45 scans a build)."""

import re
from pathlib import Path

GRADING = Path(__file__).resolve().parents[1]
DOCKERFILE = (GRADING / "sandbox-images/clone.Dockerfile").read_text(encoding="utf-8")
LINES = DOCKERFILE.splitlines()


def _listed() -> dict[str, str]:
    text = (GRADING / "sandbox-images/digests.txt").read_text(encoding="utf-8")
    pairs = (line.split() for line in text.splitlines() if line and line[0] != "#")
    return {name: digest for name, digest in pairs}


def test_the_base_is_pinned_by_the_listed_digest() -> None:
    bases = [line.split()[1] for line in LINES if line.startswith("FROM ")]
    name, _, digest = bases[0].partition("@")
    assert len(bases) == 1
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
    assert _listed()[name] == digest


def test_only_the_clone_helper_is_copied_in() -> None:
    copied = [
        word
        for line in LINES
        if line.startswith("COPY ")
        for word in line.split()[1:-1]
    ]
    assert copied == [
        "requirements-dev.txt",
        "modules/grading/grading/__init__.py",
        "modules/grading/grading/sandbox/__init__.py",
        "modules/grading/grading/sandbox/clone_helper.py",
    ]


def test_the_packages_come_from_the_pinned_requirements() -> None:
    assert "'^(dulwich|urllib3)=='" in DOCKERFILE
    assert "--no-deps" in DOCKERFILE


def test_no_package_manager_or_setuid_file_stays_and_the_user_is_not_root() -> None:
    assert "pip uninstall -y pip" in DOCKERFILE
    assert "/usr/bin/apt" in DOCKERFILE and "/usr/bin/dpkg" in DOCKERFILE
    assert "-perm /6000" in DOCKERFILE
    assert [line for line in LINES if line.startswith("USER ")] == ["USER 10001:10001"]
