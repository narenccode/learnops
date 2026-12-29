"""FR-G-02: the course check image is what design 9.2.3 asks for (static checks; T45 scans a build)."""

import re
from pathlib import Path

from grading.sandbox.fixed_helpers import FILE_HELPER, FINGERPRINT_HELPER

GRADING = Path(__file__).resolve().parents[1]
DOCKERFILE = (GRADING / "sandbox-images/check-python312.Dockerfile").read_text(
    encoding="utf-8"
)
# Continued lines are joined, so each instruction is one line.
LINES = DOCKERFILE.replace("\\\n", " ").splitlines()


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


def test_only_the_two_helpers_and_what_they_import_are_copied_in() -> None:
    copied = [
        word
        for line in LINES
        if line.startswith("COPY ")
        for word in line.split()[1:-1]
    ]
    assert copied == [
        "modules/grading/grading/__init__.py",
        "modules/grading/grading/sandbox/__init__.py",
        "modules/grading/grading/sandbox/file_check_helper.py",
        "modules/grading/grading/sandbox/fingerprint_helper.py",
        "modules/grading/grading/similarity/__init__.py",
        "modules/grading/grading/similarity/fingerprint.py",
        "modules/grading/grading/similarity/code_fingerprint.py",
    ]


def test_every_helper_the_worker_runs_is_in_the_image() -> None:
    for name in (FILE_HELPER, FINGERPRINT_HELPER):
        assert name.replace(".", "/") + ".py" in DOCKERFILE


def test_the_helper_is_installed_where_isolated_mode_finds_it() -> None:
    targets = [line.split()[-1] for line in LINES if line.startswith("COPY ")]
    assert all("/site-packages/grading/" in target for target in targets)


def test_nothing_is_installed() -> None:
    assert not re.search(r"\b(pip|apt|apt-get) install\b", DOCKERFILE)


def test_no_package_manager_or_setuid_file_stays_and_the_user_is_not_root() -> None:
    assert "pip uninstall -y pip" in DOCKERFILE
    assert "/usr/bin/apt" in DOCKERFILE and "/usr/bin/dpkg" in DOCKERFILE
    assert "-perm /6000" in DOCKERFILE
    assert [line for line in LINES if line.startswith("USER ")] == ["USER 10001:10001"]
