"""The harness's restore, enrol and delete steps against small imitation pages (FR-C-08).

Not evidence about real Moodle. Skipped where Playwright or its Chromium is not installed,
which includes CI today.
"""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from checker.errors import UsageError
from checker.integration import RestoreRejected, StepFailed

pytest.importorskip("playwright.sync_api")

NEXT = '<input type="submit" id="id_submitbutton" value="Next">'
EMAIL = "learnops-test-learner@example.invalid"
# Each restore page posts to the next one.
PICKER = """<form method="post" action="/step/confirm">
<input type="button" name="backupfilechoose" value="Choose a file..."
 onclick="document.getElementById('dialog').hidden = false">
<div id="dialog" hidden><input type="file" name="repo_upload_file">
<button type="button" class="fp-upload-btn"
 onclick="document.getElementById('name').innerHTML = '<a href=#>sample.mbz</a>'">
Upload this file</button></div>
<div class="filepicker-filename" id="name"></div>{next}</form>"""
STEPS = {
    "confirm": '<form method="post" action="/backup/restore.php">'
    '<button type="submit">Continue</button></form>',
    "destination": '<form method="post" action="/step/settings">'
    '<input type="radio" name="target" value="2">'
    '<input type="radio" name="targetid" value="5">'
    '<input type="submit" value="Continue"></form>',
    "settings": f'<form method="post" action="/step/schema">{NEXT}</form>',
    # Names that the labels, not the name pattern, have to find.
    "schema": '<form method="post" action="/step/review">'
    '<label for="a">Course name</label><input id="a" name="first">'
    '<label for="b">Course short name</label>'
    f'<input id="b" name="setting_course_course_shortname">{NEXT}</form>',
    "review": f'<form method="post" action="/step/process">{NEXT}</form>',
    # As on Moodle 5.3: a link, not a button, ends the restore.
    "process": '<div role="main"><a class="btn" href="/course/view.php?id=42">'
    "Continue</a></div>",
}


class Moodle(ThreadingHTTPServer):
    seen: list[str]
    shortname: str
    deleted: list[str]
    enrolled: list[str]


class Handler(BaseHTTPRequestHandler):
    server: Moodle

    def log_message(self, *args: Any) -> None:
        pass

    def _reply(self, body: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body.encode())

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/backup/restorefile.php":
            self._reply(PICKER.format(next=NEXT))
        elif url.path == "/enrol/instances.php":
            self._reply('<a href="/enrol/manual/manage.php?enrolid=9">Enrol users</a>')
        elif url.path == "/enrol/manual/manage.php":
            self._reply(
                '<form method="post" action="/enrol/manual/manage.php?enrolid=9">'
                '<input id="addselect_searchtext">'
                f'<select id="addselect" name="addselect" multiple><option value="3">T ({EMAIL})</option>'
                '</select><select id="menuroleid" name="menuroleid"><option value="5">Student</option>'
                '<option value="3">Teacher</option></select>'
                '<select id="removeselect"></select>'
                '<input type="submit" id="add" value="Add"></form>'
            )
        elif url.path == "/course/view.php":
            exists = query.get("name") == self.server.shortname
            course_id = 42 if exists else 1
            self._reply(
                f"<script>window.M = {{cfg: {{courseId: {course_id}}}}};</script>"
            )
        elif url.path == "/course/delete.php":
            self._reply(
                f'<div role="main">Delete {self.server.shortname}?'
                '<form method="post" action="/course/delete.php">'
                f'<input type="hidden" name="id" value="{query["id"]}">'
                '<input type="hidden" name="delete" value="abc">'
                "<button>Delete</button></form></div>"
            )
        elif url.path == "/user/editadvanced.php":
            self._reply('<input id="id_username">')
        else:
            self._reply("home")

    def do_POST(self) -> None:
        url = urlsplit(self.path)
        raw = self.rfile.read(int(self.headers["Content-Length"])).decode("latin-1")
        data = {k: v[0] for k, v in parse_qs(raw).items()}
        self.server.seen.append(url.path)
        if "setting_course_course_shortname" in data:
            self.server.shortname = data["setting_course_course_shortname"]
        if url.path == "/step/confirm":
            self._reply(STEPS["confirm"])
        elif url.path == "/backup/restore.php":
            self._reply(STEPS["destination"])
        elif url.path.startswith("/step/"):
            self._reply(STEPS[url.path.removeprefix("/step/")])
        elif url.path == "/enrol/manual/manage.php":
            self.server.enrolled.append(f"{data['addselect']}:{data['menuroleid']}")
            self._reply(
                f'<select id="removeselect"><option>T ({EMAIL})</option></select>'
            )
        elif url.path == "/course/delete.php":
            self.server.deleted.append(data["id"])
            self._reply("deleted")
        else:
            self._reply("course")


@pytest.fixture
def moodle() -> Iterator[Moodle]:
    server = Moodle(("127.0.0.1", 0), Handler)
    server.seen, server.deleted, server.enrolled, server.shortname = [], [], [], ""
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def site(moodle: Moodle) -> Iterator[Any]:
    from checker.harness_browser import HarnessBrowser

    browser = HarnessBrowser(
        f"http://127.0.0.1:{moodle.server_port}",
        timeout_seconds=10,
        headed=False,
        sign_in_admin=lambda page: None,
    )
    try:
        browser.require_admin()
    except UsageError as error:
        browser.close()
        if "could not start" in str(error):
            pytest.skip("Chromium for Playwright is not installed")
        raise
    yield browser
    browser.close()


def test_restore_goes_through_the_pages_and_returns_the_new_course_id(
    site: Any, moodle: Moodle, tmp_path: Path
) -> None:
    backup = tmp_path / "sample.mbz"
    backup.write_bytes(b"imitation")
    assert site.restore(backup, "TMP-R1-h-x") == 42
    assert moodle.shortname == "TMP-R1-h-x"
    assert moodle.seen[-1] == "/step/process"


def test_enrol_picks_the_account_and_the_named_role(site: Any, moodle: Moodle) -> None:
    site.enrol(42, EMAIL, "Teacher")
    assert moodle.enrolled == ["3:3"]


def test_find_course_knows_a_missing_course(site: Any, moodle: Moodle) -> None:
    moodle.shortname = "TMP-R1-h-x"
    assert site.find_course("TMP-R1-h-x") == 42
    assert site.find_course("TMP-R1-h-other") is None


def test_delete_presses_only_when_the_page_names_the_harness_course(
    site: Any, moodle: Moodle
) -> None:
    moodle.shortname = "A mentor's course"
    with pytest.raises(StepFailed):
        site.delete_course(7, "TMP-R1-h-x")
    assert moodle.deleted == []
    moodle.shortname = "TMP-R1-h-x"
    site.delete_course(42, "TMP-R1-h-x")
    assert moodle.deleted == ["42"]


def test_a_missing_control_stops_with_the_step_and_a_screenshot_but_no_address(
    site: Any, tmp_path: Path
) -> None:
    with pytest.raises(StepFailed) as caught:
        site.restore(tmp_path / "missing.mbz", "TMP-R1-h-x")
    assert "choose the backup file" in str(caught.value)
    assert "127.0.0.1" not in str(caught.value)
    assert caught.value.screenshot is not None
    assert "repo_upload_file" in caught.value.controls
    assert "127.0.0.1" not in caught.value.controls


def test_an_error_box_before_the_backup_is_sent_is_not_a_rejection(
    site: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Moodle has not seen the file yet (for example a session or permission error).
    error = (
        '<div role="main"><div class="alert alert-danger">Session expired.</div></div>'
    )
    monkeypatch.setitem(globals(), "PICKER", PICKER + error)
    with pytest.raises(StepFailed) as caught:
        site.restore(tmp_path / "missing.mbz", "TMP-R1-h-x")
    assert not isinstance(caught.value, RestoreRejected)
    assert "choose the backup file" in str(caught.value)


def test_moodles_own_error_page_is_a_rejection_but_a_silent_page_is_not(
    site: Any, moodle: Moodle, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backup = tmp_path / "bad.mbz"
    backup.write_bytes(b"imitation")
    monkeypatch.setitem(
        STEPS,
        "process",
        '<div role="main"><div class="alert alert-danger">The backup is not valid.</div></div>',
    )
    with pytest.raises(RestoreRejected) as caught:
        site.restore(backup, "TMP-R1-h-x")
    assert "127.0.0.1" not in str(caught.value)

    monkeypatch.setitem(STEPS, "process", '<div role="main">Still working</div>')
    with pytest.raises(StepFailed) as other:
        site.restore(backup, "TMP-R1-h-x")
    assert not isinstance(other.value, RestoreRejected)
