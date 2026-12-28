"""FR-S-05, FR-S-01: the outline and the learner-view preview of a stored package (design section 6).

A mentor of the course or an administrator sees one week as a learner would, never a learner
(EXT-07). The session, the course links and the package store are small fakes (the same ones as
test_studio_packages_web.py), and the stored zip is the B8.2 sample course or a small zip made here,
so these tests need no database. Test data only: made-up issuer, users and courses.
"""

from __future__ import annotations

import io
import logging
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from studio import package_zip
from studio.config import Settings
from studio.logs import configure_logging
from studio.package_store import Package, PackageStoreError, Version
from studio.web import create_app

from test_studio_packages_web import (  # noqa: F401 - fixtures and fakes of the read routes
    EMPTY_PACKAGE,
    PACKAGE_A,
    PACKAGE_B,
    UNKNOWN,
    FakeLinks,
    FakePackages,
    FakeSessions,
    as_user,
)

SAMPLE = Path(__file__).resolve().parents[3] / "testdata/b8-2-sample-course/package"
COURSE = (SAMPLE / "course.yaml").read_bytes()


@pytest.fixture
def log_stream() -> Iterator[io.StringIO]:
    buffer = io.StringIO()
    configure_logging("INFO", stream=buffer)
    yield buffer
    logging.getLogger("studio").handlers.clear()


def zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as handle:
        for name, data in entries.items():
            handle.writestr(name, data)
    return buffer.getvalue()


def course_yaml(*activities: str, number: int = 1) -> bytes:
    lines = [
        "schema: learnops.course/v1",
        "course:",
        "  shortname: demo",
        "  fullname: Demo course",
        "  total_points: 100",
        "sections:",
        f"  - number: {number}",
        "    title: Week 1",
        "    activities:",
        *activities,
    ]
    return ("\n".join(lines) + "\n").encode()


def page(idnumber: str, body: str) -> str:
    return (
        f"      - type: page\n        idnumber: {idnumber}\n"
        f"        title: Guide {idnumber}\n        body: {body}"
    )


class ZipPackages(FakePackages):
    """Like the fake store of the read routes, but `export` copies a real zip."""

    def __init__(self, content: bytes) -> None:
        super().__init__()
        self.content = content

    def export(self, found: Package, destination: Path) -> Version:
        self.calls.append(("export", found.id))
        self.destinations.append(destination)
        if self.export_error:
            raise self.export_error
        assert found.current is not None
        destination.write_bytes(self.content)
        return found.current


@pytest.fixture
def sample_zip(tmp_path: Path) -> bytes:
    archive = tmp_path / "sample.zip"
    package_zip.export_zip(SAMPLE, archive)
    return archive.read_bytes()


def client_for(
    content: bytes, links: FakeLinks, log_stream: io.StringIO
) -> tuple[TestClient, ZipPackages]:
    packages = ZipPackages(content)
    app = create_app(
        Settings.from_env({}),
        sessions=FakeSessions(),
        course_links=links,
        packages=packages,
    )
    return TestClient(app, raise_server_exceptions=False), packages


@pytest.fixture
def sample(
    sample_zip: bytes, log_stream: io.StringIO
) -> tuple[TestClient, ZipPackages]:
    return client_for(sample_zip, FakeLinks(), log_stream)


OUTLINE = f"/api/packages/{PACKAGE_A}/outline"
PREVIEW = f"/api/packages/{PACKAGE_A}/preview/4"
ROUTES = [OUTLINE, PREVIEW]


def mentor(client: TestClient) -> TestClient:
    return as_user(client, "mentor-a")


# --- who may use the routes (FR-S-10, SEC-02, EXT-07) -------------------------------------------


@pytest.mark.parametrize("path", ROUTES)
def test_without_a_session_the_routes_answer_401(
    sample: tuple[TestClient, ZipPackages], path: str
) -> None:
    client, packages = sample
    response = client.get(path)
    assert response.status_code == 401
    assert packages.calls == []


@pytest.mark.parametrize("path", ROUTES)
def test_a_learner_is_refused_before_anything_is_read(
    sample: tuple[TestClient, ZipPackages], path: str
) -> None:
    client, packages = sample
    response = as_user(client, "learner").get(path)
    assert response.status_code == 403
    assert response.json()["error"] == "not_allowed"
    assert packages.calls == []


@pytest.mark.parametrize("path", ROUTES)
def test_a_mentor_of_another_course_is_refused_before_the_zip_is_read(
    sample: tuple[TestClient, ZipPackages], path: str
) -> None:
    client, packages = sample
    response = as_user(client, "mentor-b").get(path)
    assert response.status_code == 403
    assert ("export", PACKAGE_A) not in packages.calls


@pytest.mark.parametrize("path", ROUTES)
def test_an_administrator_reaches_any_course(
    sample: tuple[TestClient, ZipPackages], path: str
) -> None:
    client, _ = sample
    assert as_user(client, "admin").get(path).status_code == 200


@pytest.mark.parametrize("package_id", [UNKNOWN, "not-an-id", str(PACKAGE_A).upper()])
@pytest.mark.parametrize("tail", ["outline", "preview/4"])
def test_an_unknown_or_badly_written_id_answers_404(
    sample: tuple[TestClient, ZipPackages], package_id: str, tail: str
) -> None:
    client, packages = sample
    response = mentor(client).get(f"/api/packages/{package_id}/{tail}")
    assert response.status_code == 404
    assert response.json()["error"] == "not_found"
    assert ("export", PACKAGE_A) not in packages.calls


@pytest.mark.parametrize("tail", ["outline", "preview/4"])
def test_a_package_without_a_version_answers_404(
    sample: tuple[TestClient, ZipPackages], tail: str
) -> None:
    client, _ = sample
    response = mentor(client).get(f"/api/packages/{EMPTY_PACKAGE}/{tail}")
    assert response.status_code == 404


@pytest.mark.parametrize("path", ROUTES)
def test_the_answers_are_never_cached(
    sample: tuple[TestClient, ZipPackages], path: str
) -> None:
    client, _ = sample
    assert mentor(client).get(path).headers["Cache-Control"] == "no-store"


def test_the_other_courses_package_is_not_reached_with_the_wrong_launch(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, _ = sample
    response = mentor(client).get(f"/api/packages/{PACKAGE_B}/outline")
    assert response.status_code == 403


# --- the outline --------------------------------------------------------------------------------


def test_the_outline_lists_sections_and_activities_in_order(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, _ = sample
    body = mentor(client).get(OUTLINE).json()
    assert body["package_id"] == str(PACKAGE_A)
    first = body["sections"][0]
    assert first["number"] == 4
    assert first["idnumber"] == "wk-01"
    assert first["title"].startswith("Week 1")
    assert [a["idnumber"] for a in first["activities"]] == ["wk-01-guide", "wk-01-task"]
    assert [a["type"] for a in first["activities"]] == ["page", "assignment"]
    assert first["activities"][1]["points"] == 25
    numbers = [section["number"] for section in body["sections"]]
    assert numbers == sorted(numbers)
    assert len(numbers) >= 2


def test_the_outline_holds_no_body_text_or_file_names(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, _ = sample
    text = mentor(client).get(OUTLINE).text
    assert "weeks/01-guide.md" not in text
    assert "Publish your starter assistant" not in text


def test_the_outline_reads_only_course_yaml(
    sample: tuple[TestClient, ZipPackages], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = sample
    names = record_reads(monkeypatch)
    mentor(client).get(OUTLINE)
    assert names == ["course.yaml"]


# --- the preview --------------------------------------------------------------------------------


def test_a_week_is_rendered_as_a_learner_sees_it(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, _ = sample
    response = mentor(client).get(PREVIEW)
    assert response.status_code == 200
    body = response.json()
    assert body["section"]["number"] == 4
    guide, task = body["activities"]
    assert (guide["idnumber"], guide["type"]) == ("wk-01-guide", "page")
    assert guide["html"].strip() != ""
    assert guide["problems"] == [] and guide["removed"] == []
    assert (task["idnumber"], task["type"]) == ("wk-01-task", "assignment")
    assert "<table" in task["html"]
    assert "Working demo" in task["html"]
    assert task["problems"] == []


def test_the_preview_reads_only_the_course_file_and_that_weeks_bodies(
    sample: tuple[TestClient, ZipPackages], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = sample
    names = record_reads(monkeypatch)
    mentor(client).get(PREVIEW)
    assert names == ["course.yaml", "weeks/01-guide.md", "weeks/01-task.md"]


@pytest.mark.parametrize("section", ["99", "0", "-1", "four", "4.0", "04x", "04", "٤"])
def test_a_section_that_is_not_in_the_package_answers_404(
    sample: tuple[TestClient, ZipPackages], section: str
) -> None:
    client, _ = sample
    response = mentor(client).get(f"/api/packages/{PACKAGE_A}/preview/{section}")
    assert response.status_code == 404
    assert response.json()["error"] == "section_not_found"


def test_script_in_a_body_is_removed_and_listed(
    log_stream: io.StringIO,
) -> None:
    content = zip_bytes(
        {
            "course.yaml": course_yaml(page("p1", "weeks/a.md")),
            "weeks/a.md": b"# Hi\n\n<script>alert(1)</script>Safe text\n",
        }
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    activity = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"][0]
    assert "<script" not in activity["html"]
    assert "Safe text" in activity["html"]
    assert activity["removed"]


def test_a_wrong_marking_table_is_a_problem_of_that_activity_only(
    log_stream: io.StringIO,
) -> None:
    task = (
        "      - type: assignment\n        idnumber: t1\n        title: Task\n"
        "        body: weeks/t.md\n        points: 25\n"
        "        submission: [onlinetext]\n        completion: submit"
    )
    content = zip_bytes(
        {
            "course.yaml": course_yaml(page("p1", "weeks/a.md"), task),
            "weeks/a.md": b"# Fine\n",
            "weeks/t.md": b"# Task\n\nNo marking table here.\n",
        }
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    response = mentor(client).get(PREVIEW.replace("/4", "/1"))
    assert response.status_code == 200
    guide, found = response.json()["activities"]
    assert guide["problems"] == []
    assert found["problems"]
    assert found["problems"][0]["message"]
    assert found["problems"][0]["fix_hint"]


def test_a_body_file_that_is_missing_is_a_problem_of_that_activity(
    log_stream: io.StringIO,
) -> None:
    content = zip_bytes(
        {
            "course.yaml": course_yaml(
                page("p1", "weeks/a.md"), page("p2", "weeks/gone.md")
            ),
            "weeks/a.md": b"# Fine\n",
        }
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    first, second = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"]
    assert first["html"].strip() != ""
    assert second["html"] == ""
    assert second["problems"][0]["code"] == "body_missing"
    assert "weeks/gone.md" in second["problems"][0]["message"]


def test_a_body_over_the_size_cap_is_a_problem_of_that_activity(
    log_stream: io.StringIO, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("studio.preview_web.MAX_BODY_BYTES", 100)
    content = zip_bytes(
        {
            "course.yaml": course_yaml(page("p1", "weeks/a.md")),
            "weeks/a.md": b"x" * 500,
        }
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    activity = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"][0]
    assert activity["html"] == ""
    assert activity["problems"][0]["code"] == "body_too_large"
    assert "100 bytes" in activity["problems"][0]["message"]


def test_an_activity_without_a_body_shows_its_title_only(
    log_stream: io.StringIO,
) -> None:
    label = "      - type: label\n        idnumber: l1\n        title: Week 1 notes"
    content = zip_bytes({"course.yaml": course_yaml(label)})
    client, _ = client_for(content, FakeLinks(), log_stream)
    activity = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"][0]
    assert activity["title"] == "Week 1 notes"
    assert activity["html"] == "" and activity["problems"] == []


def test_points_matter_only_for_an_assignment(log_stream: io.StringIO) -> None:
    guide = (
        "      - type: page\n        idnumber: p1\n        title: Guide\n"
        "        body: weeks/a.md\n        points: 10"
    )
    content = zip_bytes(
        {"course.yaml": course_yaml(guide), "weeks/a.md": b"# Just a page\n"}
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    activity = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"][0]
    assert activity["problems"] == []
    assert "Just a page" in activity["html"]


def test_a_body_that_is_not_utf8_text_is_a_problem_of_that_activity(
    log_stream: io.StringIO,
) -> None:
    content = zip_bytes(
        {
            "course.yaml": course_yaml(page("p1", "weeks/a.md")),
            "weeks/a.md": b"\xff\xfe\x00 not text",
        }
    )
    client, _ = client_for(content, FakeLinks(), log_stream)
    activity = mentor(client).get(PREVIEW.replace("/4", "/1")).json()["activities"][0]
    assert activity["html"] == ""
    assert activity["problems"][0]["code"] == "body_not_text"
    assert "weeks/a.md" in activity["problems"][0]["message"]


# --- a package that cannot be read --------------------------------------------------------------


@pytest.mark.parametrize("tail", ["outline", "preview/1"])
@pytest.mark.parametrize(
    "course",
    [
        b"sections: [unclosed",
        b"- just\n- a list\n",
        b"schema: learnops.course/v1\n",
        b"sections: not-a-list\n",
        b"sections:\n  - number: one\n    title: x\n    activities: []\n",
        b"sections:\n  - number: 1\n    title: x\n    activities: [oops]\n",
        b"\xff\xfe not text",
        b"sections: []\n",
        b"sections:\n  - number: 0\n    title: x\n    activities: []\n",
        b"sections:\n  - number: true\n    title: x\n    activities: []\n",
        b"sections:\n  - number: 1\n    title: x\n    idnumber: 5\n    activities: []\n",
        b"sections:\n  - number: 1\n    title: x\n    activities:\n"
        b"      - {type: page, idnumber: p, title: t, body: 5}\n",
        b"sections:\n  - number: 1\n    title: x\n    activities:\n"
        b"      - {type: page, idnumber: p, title: t, points: true}\n",
    ],
)
def test_a_course_file_that_cannot_be_read_answers_422_with_what_to_do(
    log_stream: io.StringIO, tail: str, course: bytes
) -> None:
    client, _ = client_for(zip_bytes({"course.yaml": course}), FakeLinks(), log_stream)
    response = mentor(client).get(f"/api/packages/{PACKAGE_A}/{tail}")
    assert response.status_code == 422
    body = response.json()
    assert body["error"] == "package_unreadable"
    assert body["message"]
    assert "Traceback" not in response.text


def test_a_stored_file_that_is_not_a_zip_answers_422(log_stream: io.StringIO) -> None:
    client, _ = client_for(b"not a zip", FakeLinks(), log_stream)
    response = mentor(client).get(OUTLINE)
    assert response.status_code == 422
    assert response.json()["error"] == "package_unreadable"


def test_the_preview_uses_the_limits_of_the_settings(sample_zip: bytes) -> None:
    """A package is checked with the limits its upload was accepted under, not with the defaults."""
    tight = Settings.from_env({"STUDIO_MAX_ZIP_ENTRIES": "3"})
    app = create_app(
        tight,
        sessions=FakeSessions(),
        course_links=FakeLinks(),
        packages=ZipPackages(sample_zip),
    )
    response = mentor(TestClient(app, raise_server_exceptions=False)).get(OUTLINE)
    assert response.status_code == 422
    assert response.json()["error"] == "package_unreadable"


def test_a_failing_store_answers_with_the_stores_status(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, packages = sample
    packages.export_error = PackageStoreError("storage_failed", "stored copy missing")
    response = mentor(client).get(OUTLINE)
    assert response.status_code == 503
    assert response.json()["error"] == "storage_failed"


def test_the_temporary_copy_is_removed_after_each_answer(
    sample: tuple[TestClient, ZipPackages],
) -> None:
    client, packages = sample
    mentor(client).get(OUTLINE)
    mentor(client).get(PREVIEW)
    assert packages.destinations
    for destination in packages.destinations:
        assert not destination.exists()
        assert not destination.parent.exists()


def test_a_log_line_names_the_route_but_not_the_content(
    sample: tuple[TestClient, ZipPackages], log_stream: io.StringIO
) -> None:
    client, _ = sample
    mentor(client).get(PREVIEW)
    text = log_stream.getvalue()
    assert "Publish your starter assistant" not in text
    assert "Working demo" not in text


# --- helpers ------------------------------------------------------------------------------------


def record_reads(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """The names read from the zip, in order."""
    names: list[str] = []
    original: Any = package_zip.PackageReader.read

    def spy(self: Any, name: str, *args: Any, **kwargs: Any) -> bytes:
        names.append(name)
        return original(self, name, *args, **kwargs)

    monkeypatch.setattr(package_zip.PackageReader, "read", spy)
    return names
