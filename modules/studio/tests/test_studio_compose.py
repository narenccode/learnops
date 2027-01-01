"""OPS-01: the Compose file gives Studio's two services what they need to save and build packages."""

from pathlib import Path
from typing import Any

import yaml

REPO = Path(__file__).resolve().parents[3]
COMPOSE = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
FOLDER = "/srv/learnops-studio"


def service(name: str) -> dict[str, Any]:
    found: dict[str, Any] = COMPOSE["services"][name]
    return found


def test_web_and_worker_share_the_database_the_storage_folder_and_the_settings() -> (
    None
):
    web, worker = (
        service("studio-web")["environment"],
        service("studio-worker")["environment"],
    )
    for name in (
        "STUDIO_DATABASE_URL",
        "STUDIO_STORAGE_STORAGE",
        "STUDIO_STORAGE_ROOT",
        "STUDIO_PROTECTED_IDNUMBERS",
        "STUDIO_PROTECTED_SECTION",
        "STUDIO_MAX_UNZIPPED_MB",
        "STUDIO_MAX_ZIP_ENTRIES",
    ):
        assert web[name] == worker[name], name
    assert web["STUDIO_STORAGE_ROOT"] == FOLDER
    for name in ("studio-web", "studio-worker"):
        assert service(name)["volumes"] == [f"studio-packages:{FOLDER}"]
    assert "studio-packages" in COMPOSE["volumes"]


def test_the_practice_switch_reaches_both_services_and_is_off_unless_set() -> None:
    """FR-S-12: the worker builds the `.mbz`, so a switch set in `.env` must reach it (PR 724 review)."""
    web, worker = (
        service("studio-web")["environment"],
        service("studio-worker")["environment"],
    )
    for environment in (web, worker):
        assert (
            environment["STUDIO_PRACTICE_ENABLED"]
            == "${STUDIO_PRACTICE_ENABLED:-false}"
        )


def test_the_practice_settings_reach_both_services_with_their_defaults() -> None:
    """FR-S-12 (slice 3b): both services read the settings, so a value in `.env` must reach both."""
    for name in ("studio-web", "studio-worker"):
        environment = service(name)["environment"]
        assert (
            environment["STUDIO_PRACTICE_QUESTIONS"]
            == "${STUDIO_PRACTICE_QUESTIONS:-3}"
        )
        assert (
            environment["STUDIO_PRACTICE_RETENTION_DAYS"]
            == "${STUDIO_PRACTICE_RETENTION_DAYS:-30}"
        )


def test_only_the_worker_gets_the_model_settings_and_none_has_a_value_written_in() -> (
    None
):
    web, worker = (
        service("studio-web")["environment"],
        service("studio-worker")["environment"],
    )
    names = ("MODEL_PROVIDER", "MODEL_NAME", "MODEL_LOCAL_URL", "MODEL_TIMEOUT_S")
    for name in names:
        assert worker[name] == f"${{{name}:-}}"  # empty unless the site sets it
        assert name not in web  # the web service never calls a model


def test_each_service_gets_its_own_settings() -> None:
    web, worker = (
        service("studio-web")["environment"],
        service("studio-worker")["environment"],
    )
    assert {
        "STUDIO_LTI_GATEWAY_URL",
        "GATEWAY_BASE_URL",
        "STUDIO_MAX_UPLOAD_MB",
    } <= set(web)
    assert {"STUDIO_WORKER_LEASE_SECONDS", "STUDIO_BUILD_TIMEZONE"} <= set(worker)


def test_no_value_is_written_into_the_file_for_an_address() -> None:
    web = service("studio-web")["environment"]
    for name in ("STUDIO_DATABASE_URL", "STUDIO_LTI_GATEWAY_URL", "GATEWAY_BASE_URL"):
        assert web[name] == f"${{{name}:-}}"


def test_the_image_makes_the_storage_folder_for_the_user_that_runs_it() -> None:
    dockerfile = (REPO / "modules/studio/Dockerfile").read_text(encoding="utf-8")
    assert f"mkdir -p {FOLDER}" in dockerfile and f"chown studio {FOLDER}" in dockerfile
