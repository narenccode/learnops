"""OPS-01: the Grading image holds the package and every shared library it imports, and runs as a user."""

from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DOCKERFILE = (REPO / "modules/grading/Dockerfile").read_text(encoding="utf-8")


def test_every_shared_library_the_module_imports_is_in_the_image() -> None:
    libraries = {
        p.name for p in (REPO / "libs").iterdir() if (p / "__init__.py").is_file()
    }
    imported = set()
    for source in (REPO / "modules/grading/grading").rglob("*.py"):
        for line in source.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if len(words) > 1 and words[0] in ("from", "import"):
                imported.add(words[1].split(".")[0])
    found = imported & libraries
    assert {"moodle_ws", "model_interface", "contracts", "audit_log"} <= found
    for name in sorted(found):
        assert f"COPY libs/{name} ./{name}" in DOCKERFILE, name


def test_the_libraries_each_library_imports_are_in_the_image_too() -> None:
    """gateway_session imports lti: a library missing from the image fails only at run time."""
    copied = [
        line.split()[1].removeprefix("libs/")
        for line in DOCKERFILE.splitlines()
        if line.startswith("COPY libs/")
    ]
    libraries = {
        p.name for p in (REPO / "libs").iterdir() if (p / "__init__.py").is_file()
    }
    for name in copied:
        for source in (REPO / "libs" / name).rglob("*.py"):
            if "tests" in source.parts:
                continue
            for line in source.read_text(encoding="utf-8").splitlines():
                words = line.split()
                if len(words) > 1 and words[0] in ("from", "import"):
                    other = words[1].split(".")[0]
                    if other in libraries:
                        assert other in copied, f"{name} imports {other}"


def test_the_contract_schemas_are_where_the_libraries_look_for_them() -> None:
    # The libraries look two folders above their own file: /app/contracts/x.py -> /contracts.
    assert "WORKDIR /app" in DOCKERFILE
    assert "COPY contracts /contracts" in DOCKERFILE


def test_the_package_is_copied_whole_so_the_prompt_files_come_with_it() -> None:
    assert "COPY modules/grading/grading ./grading" in DOCKERFILE
    assert (REPO / "modules/grading/grading/prompts").is_dir()


def test_everything_is_copied_before_the_user_is_dropped() -> None:
    user = DOCKERFILE.index("USER learnops")
    last_copy = max(
        i for i, line in enumerate(DOCKERFILE.splitlines()) if line.startswith("COPY ")
    )
    assert DOCKERFILE.splitlines().index("USER learnops") > last_copy
    assert "useradd --system" in DOCKERFILE[:user]


def test_the_python_base_is_the_bookworm_one_the_lab_network_accepts() -> None:
    bases = [
        line.split()[1]
        for line in DOCKERFILE.splitlines()
        if line.startswith("FROM python")
    ]
    assert bases == ["python:3.12-slim-bookworm"]


def test_the_review_pages_are_built_in_a_node_stage_from_the_lock_file_without_install_scripts() -> (
    None
):
    """FR-G-05: without this stage `/app/` served nothing, because GRADING_STATIC_DIR stayed empty."""
    assert "FROM node:22-slim AS pages" in DOCKERFILE
    assert "npm ci --ignore-scripts" in DOCKERFILE
    assert "COPY --from=pages /pages/dist /srv/grading-pages" in DOCKERFILE
    assert "GRADING_STATIC_DIR=/srv/grading-pages" in DOCKERFILE


def test_the_node_stage_is_not_the_one_the_image_runs() -> None:
    """The final image holds the built files, not Node: the last FROM is the Python one."""
    froms = [line for line in DOCKERFILE.splitlines() if line.startswith("FROM ")]
    assert froms[-1] == "FROM python:3.12-slim-bookworm"
    assert "FROM node:22-slim AS pages" in froms


def test_the_web_service_is_the_default_command_on_its_own_port() -> None:
    assert 'CMD ["python", "-m", "grading.web"]' in DOCKERFILE
    assert "EXPOSE 8030" in DOCKERFILE
