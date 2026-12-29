"""OPS-01, OPS-10: one `docker compose up` starts Grading's web service and its workers, with health checks."""

from pathlib import Path
from typing import Any

import pytest
import yaml

from grading import check_jobs, excerpts
from grading.excerpts import load_excerpt_settings
from grading.jobs import queue
from grading.jobs.queue import load_queue_settings
from grading.similarity import settings as similarity
from grading.web.config import WebSettings
from grading.worker import KINDS
from moodle_ws.http_transport import load_limits

REPO = Path(__file__).resolve().parents[3]
WEB = "grading-web"
WORKERS = {
    "fetch": "grading-worker-fetch",
    "http_check": "grading-worker-http-check",
    "write": "grading-worker-write",
    "draft": "grading-worker-draft",
    "similarity": "grading-worker-similarity",
}

# A number setting refuses an empty value (test_job_queue_settings.py), so Compose passes the code's default.
NUMBER_DEFAULTS = {
    name: default
    for table in (
        queue._SETTINGS,
        excerpts._SETTINGS,
        similarity._WHOLE,
        check_jobs._SETTINGS,
    )
    for name, (default, _low, _high) in table.items()
} | dict(similarity._THRESHOLDS)


def services(path: str = "compose.yaml") -> dict[str, dict[str, Any]]:
    data = yaml.safe_load((REPO / path).read_text(encoding="utf-8"))
    return dict(data["services"])


def env(name: str) -> dict[str, str]:
    value = services()[name]["environment"]
    assert isinstance(value, dict)
    return {str(k): str(v) for k, v in value.items()}


def test_there_is_a_worker_service_for_every_job_kind() -> None:
    assert set(WORKERS) == set(KINDS)
    found = services()
    for name in [WEB, *WORKERS.values()]:
        assert found[name]["build"] == {
            "context": ".",
            "dockerfile": "modules/grading/Dockerfile",
        }, name


def test_each_worker_runs_its_own_kind_and_checks_its_own_heartbeat() -> None:
    found = services()
    for kind, name in WORKERS.items():
        assert found[name]["command"] == ["python", "-m", "grading.worker", kind]
        assert found[name]["healthcheck"]["test"] == [
            "CMD",
            "python",
            "-m",
            "grading.worker_health",
            kind,
        ]


def test_only_the_web_service_publishes_a_port_and_only_on_localhost() -> None:
    found = services()
    assert found[WEB]["ports"] == ["127.0.0.1:${GRADING_WEB_PORT:-8030}:8030"]
    for name in WORKERS.values():
        assert "ports" not in found[name], name


def test_the_web_health_check_asks_the_port_the_service_listens_on() -> None:
    test = services()[WEB]["healthcheck"]["test"]
    assert "http://127.0.0.1:8030/health" in " ".join(test)
    # The container keeps the default port: the host side alone follows GRADING_WEB_PORT.
    assert "GRADING_WEB_PORT" not in env(WEB)


def test_the_draft_worker_is_off_unless_its_profile_is_asked_for() -> None:
    found = services()
    assert found[WORKERS["draft"]]["profiles"] == ["model"]
    for name in [WEB, *(n for k, n in WORKERS.items() if k != "draft")]:
        assert "profiles" not in found[name], name


def test_every_service_has_the_database_and_restarts() -> None:
    found = services()
    for name in [WEB, *WORKERS.values()]:
        assert env(name)["GRADING_DATABASE_URL"] == "${GRADING_DATABASE_URL:-}", name
        assert found[name]["restart"] == "unless-stopped", name


def test_moodle_settings_go_only_to_the_workers_that_call_moodle() -> None:
    for name in [WEB, WORKERS["http_check"], WORKERS["draft"], WORKERS["similarity"]]:
        assert not any(k.startswith("MOODLE") for k in env(name)), name
    for name in [WORKERS["fetch"], WORKERS["write"]]:
        assert {"MOODLE53_URL", "MOODLE53_WS_TOKEN"} <= set(env(name)), name


def test_model_settings_go_only_to_the_draft_worker() -> None:
    for name in [WEB, *(n for k, n in WORKERS.items() if k != "draft")]:
        assert not any(k.startswith("MODEL") for k in env(name)), name
    assert "MODEL_PROVIDER" in env(WORKERS["draft"])


def test_the_draft_worker_gets_every_setting_a_hosted_run_needs() -> None:
    """Compose passes only listed variables: a hosted run without these is refused, or never starts."""
    assert {
        "MODEL_HOSTED_VENDOR",
        "MODEL_HOSTED_API_KEY",
        "MODEL_BUDGET_USD",
        "MODEL_PRICE_INPUT_USD_PER_M",
        "MODEL_PRICE_OUTPUT_USD_PER_M",
    } <= set(env(WORKERS["draft"]))


def test_no_service_can_turn_on_the_fake_model_or_plain_http() -> None:
    for name in [WEB, *WORKERS.values()]:
        names = set(env(name))
        assert not names & {
            "LEARNOPS_ENV",
            "MODEL_ALLOW_FAKE",
            "MOODLE_WS_UNSAFE_ALLOW_PLAIN_HTTP_LAB_ONLY",
        }, name


def test_every_value_only_passes_a_variable_through_and_writes_no_secret() -> None:
    for name in [WEB, *WORKERS.values()]:
        for key, value in env(name).items():
            if key == "GRADING_LOG_LEVEL":
                assert value == "${GRADING_LOG_LEVEL:-INFO}"
            elif key in NUMBER_DEFAULTS:
                assert value == "${" + key + f":-{NUMBER_DEFAULTS[key]}}}", (name, key)
            else:
                assert value == "${" + key + ":-}", (name, key)


def test_every_variable_is_documented_in_the_env_example() -> None:
    documented = {
        line.split("=", 1)[0].lstrip("# ").strip()
        for line in (REPO / ".env.example").read_text(encoding="utf-8").splitlines()
        if "=" in line
    }
    for name in [WEB, *WORKERS.values()]:
        for key in env(name):
            assert key in documented, (name, key)
    assert "GRADING_MOODLE_CA_FILE" in documented


@pytest.mark.parametrize("name", [WEB, *WORKERS.values()])
def test_a_setting_left_out_of_env_starts_with_its_default(name: str) -> None:
    """Compose passes an unset `${NAME:-}` as an empty string: every loader must read it as 'not set'."""
    empty = {key: "" for key in env(name) if key not in NUMBER_DEFAULTS}
    empty |= {
        key: str(NUMBER_DEFAULTS[key]) for key in env(name) if key in NUMBER_DEFAULTS
    }
    if name == WEB:
        empty["GRADING_LOG_LEVEL"] = "INFO"
        WebSettings.from_env(empty)
    load_queue_settings(empty)
    if name == WORKERS["fetch"]:
        load_excerpt_settings(empty)
    if "MOODLE_WS_TIMEOUT_S" in empty:
        load_limits(empty)


def test_the_lab_ca_add_on_touches_only_the_workers_that_call_moodle() -> None:
    extra = services("modules/grading/compose.lab-ca.yaml")
    assert set(extra) == {WORKERS["fetch"], WORKERS["write"]}
    for service in extra.values():
        assert service["environment"] == {"SSL_CERT_FILE": "/lab-ca.crt"}
        (volume,) = service["volumes"]
        assert volume.startswith("${GRADING_MOODLE_CA_FILE:?")
        assert volume.endswith(":/lab-ca.crt:ro")


def test_the_fetch_and_similarity_workers_fingerprint_with_the_same_method() -> None:
    method = {"GRADING_SIMILARITY_K", "GRADING_SIMILARITY_WINDOW"}
    fetch, compare = env(WORKERS["fetch"]), env(WORKERS["similarity"])
    assert method <= set(fetch) and method <= set(compare)
    assert {k: fetch[k] for k in method} == {k: compare[k] for k in method}
    assert set(similarity._WHOLE) | set(similarity._THRESHOLDS) <= set(compare)


def test_the_web_service_gets_the_public_prefix_and_no_worker_does() -> None:
    """Compose passes only the variables listed here, so a setting missing from this list never
    reaches the container: on the lab the /app redirect lost `/grading` for that reason."""
    assert env(WEB)["GRADING_PUBLIC_PREFIX"] == "${GRADING_PUBLIC_PREFIX:-}"
    for name in WORKERS.values():
        assert "GRADING_PUBLIC_PREFIX" not in env(name), name


def test_check_jobs_are_off_unless_set_and_the_wait_has_the_code_default() -> None:
    fetch = env("grading-worker-fetch")
    assert (
        fetch["GRADING_SANDBOX_CHECKS_ENABLED"] == "${GRADING_SANDBOX_CHECKS_ENABLED:-}"
    )
    wait = env("grading-worker-draft")["GRADING_SANDBOX_WAIT_S"]
    assert wait == "${GRADING_SANDBOX_WAIT_S:-3600}"


def test_the_check_configs_are_mounted_read_only() -> None:
    fetch = services("modules/grading/compose.checks.yaml")["grading-worker-fetch"]
    assert fetch["environment"] == {"GRADING_CHECKS_DIR": "/checks"}
    assert fetch["volumes"][0].endswith(":/checks:ro")
