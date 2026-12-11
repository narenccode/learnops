"""The browser side of the role tests against small imitation pages (FR-C-06).

Not evidence about real Moodle. Skipped where Playwright or its Chromium is not installed,
which includes CI today.
"""

import threading
from collections.abc import Iterator
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from checker.errors import UsageError
from checker.roles import PROFILES, ViewFailed

pytest.importorskip("playwright.sync_api")

LOGIN = """<h1>Log in</h1><form method="post" action="/login/index.php">
<input id="username" name="username"><input id="password" name="password" type="password">
<button id="loginbtn">Log in</button></form>"""
COURSE = """<h1>Course {name}</h1><p>Week 1 task</p><p id="size"></p>
<div style="display:none">Hidden menu text</div>{extra}
<script>var note = "Script only text";
document.getElementById("size").textContent =
  innerWidth + "x" + innerHeight + "@" + devicePixelRatio;</script>"""
PEOPLE = {
    "learner": ("fixture-1", ""),
    "mentor": ("fixture-2", ""),
    "boss": ("fixture-3", "<p>Site administration</p>"),
}


class Moodle(ThreadingHTTPServer):
    logins: list[str]


class Handler(BaseHTTPRequestHandler):
    server: Moodle

    def log_message(self, *args: Any) -> None:
        pass

    def _user(self) -> str | None:
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        return cookie["u"].value if "u" in cookie else None

    def _reply(self, body: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body.encode())

    def _go(self, where: str, headers: dict[str, str] | None = None) -> None:
        self.send_response(303)
        self.send_header("Location", where)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()

    def do_GET(self) -> None:
        url = urlsplit(self.path)
        user = self._user()
        cfg = "<script>window.M = {cfg: {userId: %d}};</script>" % (7 if user else 0)
        if url.path == "/login/index.php":
            self._reply(cfg + LOGIN)
        elif url.path == "/course/view.php":
            if user is None:
                self._go("/login/index.php")
                return
            extra = PEOPLE[user][1]
            name = parse_qs(url.query)["name"][0]
            self._reply(cfg + COURSE.format(name=name, extra=extra))
        elif url.path == "/user/editadvanced.php":
            admin = user == "boss"
            self._reply(cfg + ('<input id="id_username">' if admin else "no"))
        else:
            self._reply(cfg + "home")

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        data = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        name, given = data["username"], data["password"]
        if name in PEOPLE and PEOPLE[name][0] == given:
            self.server.logins.append(name)
            self._go("/home", {"Set-Cookie": f"u={name}; Path=/"})
        else:
            self._reply(LOGIN)


@pytest.fixture
def moodle() -> Iterator[Moodle]:
    server = Moodle(("127.0.0.1", 0), Handler)
    server.logins = []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def sign_in_boss(page: Any) -> None:
    page.fill("#username", "boss")
    page.fill("#password", PEOPLE["boss"][0])
    with page.expect_navigation():
        page.click("#loginbtn")


@pytest.fixture
def site(moodle: Moodle) -> Iterator[Any]:
    from checker.role_browser import RoleSite

    browser = RoleSite(
        f"http://127.0.0.1:{moodle.server_port}",
        headed=False,
        sign_in_admin=sign_in_boss,
    )
    try:
        browser.prepare(
            {
                "learner": ("learner", PEOPLE["learner"][0]),
                "mentor": ("mentor", PEOPLE["mentor"][0]),
            }
        )
    except UsageError as error:
        browser.close()
        if "could not start" in str(error):
            pytest.skip("Chromium for Playwright is not installed")
        raise
    yield browser
    browser.close()


def test_each_role_signs_in_once_and_the_visitor_never(
    site: Any, moodle: Moodle
) -> None:
    for role in ("learner", "mentor", "administrator", "visitor"):
        for profile in PROFILES:
            site.view(role, profile, "SAMPLE")
    assert sorted(moodle.logins) == ["boss", "learner", "mentor"]


def test_every_role_sees_its_own_course_page_and_the_visitor_is_sent_to_log_in(
    site: Any,
) -> None:
    laptop = PROFILES[1]
    assert "Week 1 task" in site.view("learner", laptop, "SAMPLE").visible
    assert "Site administration" not in site.view("mentor", laptop, "SAMPLE").full
    assert "Site administration" in site.view("administrator", laptop, "SAMPLE").visible
    visitor = site.view("visitor", laptop, "SAMPLE")
    assert "Log in" in visitor.visible and "Week 1 task" not in visitor.full


def test_the_window_has_the_size_and_scale_of_the_profile(site: Any) -> None:
    for profile in PROFILES:
        seen = site.view("learner", profile, "SAMPLE").visible
        assert f"{profile.width}x{profile.height}@{profile.scale:g}" in seen


def test_hidden_text_is_in_the_full_text_only_and_scripts_are_not_text(
    site: Any,
) -> None:
    page = site.view("learner", PROFILES[0], "SAMPLE")
    assert "Hidden menu text" in page.full and "Hidden menu text" not in page.visible
    assert "Script only text" not in page.full
    assert page.screenshot.startswith(b"\x89PNG")


def test_a_course_name_is_sent_as_one_safe_value(site: Any) -> None:
    page = site.view("learner", PROFILES[0], "A&b=c d")
    assert "Course A&b=c d" in page.visible


def test_an_account_that_cannot_sign_in_is_named_without_its_password(
    moodle: Moodle,
) -> None:
    from checker.role_browser import RoleSite

    browser = RoleSite(
        f"http://127.0.0.1:{moodle.server_port}", sign_in_admin=sign_in_boss
    )
    try:
        with pytest.raises(UsageError) as caught:
            browser.prepare({"learner": ("learner", "wrong-value-1")})
        if "could not start" in str(caught.value):
            pytest.skip("Chromium for Playwright is not installed")
        assert "learner" in str(caught.value)
        assert "wrong-value-1" not in str(caught.value)
    finally:
        browser.close()


def test_a_failing_step_is_named_without_the_address(site: Any) -> None:
    site._base = "http://127.0.0.1:1"
    with pytest.raises(ViewFailed) as caught:
        site.view("learner", PROFILES[0], "SAMPLE")
    assert "open the course page" in caught.value.reason
    assert "127.0.0.1" not in caught.value.reason
