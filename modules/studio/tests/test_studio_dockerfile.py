"""OPS-01: the Studio image holds every shared library the module imports, and the schemas they read."""

import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOCKERFILE = (REPO / "modules/studio/Dockerfile").read_text(encoding="utf-8")


def test_the_image_copies_the_shared_storage_adapter_and_its_key_rules() -> None:
    assert "COPY libs/media_storage ./media_storage" in DOCKERFILE
    assert "COPY libs/media_paths ./media_paths" in DOCKERFILE


def test_the_libraries_are_copied_before_the_user_is_dropped() -> None:
    assert DOCKERFILE.index("COPY libs/media_storage") < DOCKERFILE.index("USER studio")


def test_every_shared_library_the_module_imports_is_in_the_image() -> None:
    libraries = {
        p.name for p in (REPO / "libs").iterdir() if (p / "__init__.py").is_file()
    }
    imported = set()
    for source in (REPO / "modules/studio/studio").rglob("*.py"):
        for line in source.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if len(words) > 1 and words[0] in ("from", "import"):
                imported.add(words[1].split(".")[0])
    assert imported & libraries
    for name in sorted(imported & libraries):
        assert f"COPY libs/{name} ./{name}" in DOCKERFILE, name


def _image_files(root: Path) -> Path:
    """The files the image would hold, laid out as its COPY lines say (build context: the repository
    root). A relative target is under /app, the working folder; an absolute one is under `root`."""
    app = root / "app"
    app.mkdir()
    final_stage = DOCKERFILE.split("\nFROM ")[
        -1
    ]  # the stage that runs; the Node stage is not in it
    for line in final_stage.splitlines():
        words = line.split()
        if len(words) != 3 or words[0] != "COPY" or words[1] == "requirements.txt":
            continue
        _, source, target = words
        destination = (
            root / target.lstrip("/") if target.startswith("/") else app / target
        )
        shutil.copytree(
            REPO / source,
            destination,
            ignore=shutil.ignore_patterns("__pycache__", "tests"),
        )
    return app


def test_the_store_imports_and_finds_its_schemas_from_only_the_files_the_image_copies(
    tmp_path: Path,
) -> None:
    # `contracts` reads its schemas from two folders above its own file: /contracts in the image.
    app = _image_files(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    code = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "import studio.package_store, studio.package_zip\n"
        "from pathlib import Path\n"
        "from contracts import validate_package\n"
        "from contracts.source import DirectorySource\n"
        "report = validate_package(DirectorySource(Path(sys.argv[2])))\n"
        "print('checked', len(report.errors) > 0)\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(app), str(empty)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert result.stdout.strip() == "checked True"  # an empty folder is not a package


def test_the_web_service_imports_from_only_the_files_the_image_copies(
    tmp_path: Path,
) -> None:
    """`studio.web` loads the gateway client, the CSRF check (all of `lti`) and the audit writer."""
    app = _image_files(tmp_path)
    code = (
        "import sys; sys.path.insert(0, sys.argv[1])\n"
        "import studio.web, studio.packages_web, studio.db\n"
        "import lti.gateway.csrf, audit_log\n"
        "print('imported')\n"
    )
    result = subprocess.run(
        [sys.executable, "-I", "-c", code, str(app)],
        capture_output=True,
        text=True,
        cwd=tmp_path,
    )
    assert result.returncode == 0, result.stderr[-800:]
    assert result.stdout.strip() == "imported"


def test_the_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts() -> (
    None
):
    assert "FROM node:22-slim AS pages" in DOCKERFILE
    assert "npm ci --ignore-scripts" in DOCKERFILE
    assert "COPY --from=pages /pages/dist /srv/studio-pages" in DOCKERFILE
    assert "STUDIO_STATIC_DIR=/srv/studio-pages" in DOCKERFILE


def test_node_is_not_in_the_final_image() -> None:
    final = DOCKERFILE.split("\nFROM ")[-1]  # the last stage is the image that runs
    assert "node" not in final.lower().replace("node_modules", "")


def test_dockerignore_keeps_host_node_modules_and_builds_out_of_the_image_context() -> (
    None
):
    """If someone has run `npm ci` on their machine, `COPY modules/studio/frontend ./` must not bring those
    host files (other platform's binaries) over the ones installed in the Node stage."""
    lines = {
        line.strip()
        for line in (REPO / ".dockerignore").read_text(encoding="utf-8").splitlines()
    }
    assert "**/node_modules" in lines
    assert "**/dist" in lines


def test_the_image_copies_the_model_interface_and_its_prompts() -> None:
    """The practice tasks (FR-S-12) load their prompts from the library's own folder, so one COPY carries both."""
    assert "COPY libs/model_interface ./model_interface" in DOCKERFILE
    assert (
        REPO / "libs/model_interface/prompts/studio_practice_branching/v1.md"
    ).is_file()
