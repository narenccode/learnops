"""The hook service answers tusd over HTTP and refuses what is not a hook call."""

from pathlib import Path

from fastapi.testclient import TestClient

from media_storage.local import LocalStore
from upload_fakes import BASE, LESSON, FakeUploads, Sessions
from video.uploads import hooks
from video.uploads.checks import UploadLimits
from video.uploads.hooks_web import create_app


def client(tmp_path: Path) -> TestClient:
    built = hooks.Hooks(
        Sessions(), FakeUploads(), LocalStore(tmp_path), UploadLimits(), BASE
    )
    return TestClient(create_app(built))


def test_a_call_without_a_session_is_refused_in_tusds_shape(tmp_path: Path) -> None:
    body = {
        "Type": "pre-create",
        "Event": {"Upload": {"Size": 5, "MetaData": {"lesson": LESSON}}},
    }
    answer = client(tmp_path).post("/hooks", json=body)
    assert answer.status_code == 200
    assert answer.json()["RejectUpload"] is True
    assert answer.json()["HTTPResponse"]["StatusCode"] == 401


def test_a_body_that_is_not_json_or_not_an_object_is_a_400(tmp_path: Path) -> None:
    assert client(tmp_path).post("/hooks", content=b"nope").status_code == 400
    assert client(tmp_path).post("/hooks", json=[1]).status_code == 400


def test_an_unknown_hook_type_is_carried_on_and_health_answers(tmp_path: Path) -> None:
    assert client(tmp_path).post("/hooks", json={"Type": "pre-finish"}).json() == {}
    assert client(tmp_path).get("/health").status_code == 200
