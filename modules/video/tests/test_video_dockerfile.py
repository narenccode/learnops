"""OPS-01: the Video image holds the shared libraries the module imports (storage adapter and key rules)."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOCKERFILE = (REPO / "modules/video/Dockerfile").read_text(encoding="utf-8")


def test_the_image_copies_the_shared_storage_adapter_and_its_key_rules() -> None:
    assert "COPY libs/media_storage ./media_storage" in DOCKERFILE
    assert "COPY libs/media_paths ./media_paths" in DOCKERFILE
    assert "COPY libs/audit_log ./audit_log" in DOCKERFILE
    assert "COPY libs/gateway_session ./gateway_session" in DOCKERFILE
    assert "COPY libs/lti ./lti" in DOCKERFILE


def test_the_libraries_are_copied_before_the_user_is_dropped() -> None:
    assert DOCKERFILE.index("COPY libs/media_storage") < DOCKERFILE.index(
        "USER learnops"
    )


def test_every_shared_library_the_module_imports_is_in_the_image() -> None:
    libraries = {
        p.name for p in (REPO / "libs").iterdir() if (p / "__init__.py").is_file()
    }
    imported = set()
    for source in (REPO / "modules/video/video").rglob("*.py"):
        for line in source.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if len(words) > 1 and words[0] in ("from", "import"):
                imported.add(words[1].split(".")[0])
    assert imported & libraries
    for name in sorted(imported & libraries):
        assert f"COPY libs/{name} ./{name}" in DOCKERFILE, name


def test_the_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts() -> (
    None
):
    assert "FROM node:22-slim AS pages" in DOCKERFILE
    assert "npm ci --ignore-scripts" in DOCKERFILE
    assert "COPY --from=pages /pages/dist /srv/video-pages" in DOCKERFILE
    assert "VIDEO_STATIC_DIR=/srv/video-pages" in DOCKERFILE


def test_node_is_not_in_the_final_image() -> None:
    final = DOCKERFILE.split("FROM python:3.12-slim")[1]
    assert "node" not in final.lower().replace("node_modules", "")


def test_dockerignore_keeps_host_node_modules_and_builds_out_of_the_image_context() -> (
    None
):
    """If someone has run `npm ci` on their machine, `COPY modules/video/frontend ./` must not bring those
    host files (other platform's binaries) over the ones installed in the Node stage."""
    lines = {
        line.strip()
        for line in (REPO / ".dockerignore").read_text(encoding="utf-8").splitlines()
    }
    assert "**/node_modules" in lines
    assert "**/dist" in lines
