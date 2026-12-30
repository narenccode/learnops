"""FR-V-14 (part): the review routes and their service are in the web app only when
`FEATURE_CHECKPOINTS=true` (EXT-05), and Compose passes the flag to `video-web`."""

from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient
from gateway_session import SESSION_COOKIE

from video import web
from video.checkpoints import drafting
from video.checkpoints.service import PostgresCheckpoints
from video.config import Settings

from test_checkpoint_routes import BASE, ID, MENTOR, Lessons, Service, Sessions

REPO = Path(__file__).resolve().parents[4]


def app_client(monkeypatch: pytest.MonkeyPatch, flag: str | None) -> TestClient:
    if flag is None:
        monkeypatch.delenv("FEATURE_CHECKPOINTS", raising=False)
    else:
        monkeypatch.setenv("FEATURE_CHECKPOINTS", flag)
    monkeypatch.setattr(web, "_postgres_checkpoints", lambda env: Service())
    app = web.create_app(
        Settings.from_env({}), status=(Sessions(MENTOR), Lessons(), BASE)
    )
    made = TestClient(app, base_url="https://testserver")
    made.cookies.set(SESSION_COOKIE, "abc")
    return made


@pytest.mark.parametrize("flag", [None, "", "false", "yes", "1", "on"])
def test_without_the_flag_there_are_no_checkpoint_routes(
    monkeypatch: pytest.MonkeyPatch, flag: str | None
) -> None:
    answer = app_client(monkeypatch, flag).get(f"/lessons/{ID}/checkpoints")
    assert answer.status_code == 404


@pytest.mark.parametrize("flag", ["true", "TRUE", " true "])
def test_with_the_flag_the_routes_use_the_service_built_from_the_environment(
    monkeypatch: pytest.MonkeyPatch, flag: str
) -> None:
    answer = app_client(monkeypatch, flag).get(f"/lessons/{ID}/checkpoints")
    assert answer.status_code == 200 and answer.json() == {
        "checkpoints": [],
        "download": False,
    }


@pytest.mark.parametrize("value", ["true", "TRUE", " true ", "false", "yes", "", "1"])
def test_the_web_app_and_the_command_agree_on_what_turns_the_flag_on(
    value: str,
) -> None:
    env = {"FEATURE_CHECKPOINTS": value}
    assert web._checkpoints_on(env) == drafting.enabled(env)


def test_the_service_is_built_without_connecting_or_opening_the_media_folder(
    tmp_path: Path,
) -> None:
    env = {
        "VIDEO_DATABASE_URL": "postgresql://db.invalid/x",
        "MEDIA_ROOT": str(tmp_path / "not-created"),
    }
    service: Any = web._postgres_checkpoints(env)
    assert isinstance(service, PostgresCheckpoints)
    assert not (tmp_path / "not-created").exists()


def test_compose_passes_the_flag_to_the_web_service_off_by_default() -> None:
    document = yaml.safe_load((REPO / "compose.yaml").read_text(encoding="utf-8"))
    env = document["services"]["video-web"]["environment"]
    assert env.get("FEATURE_CHECKPOINTS") == "${FEATURE_CHECKPOINTS:-false}"
