"""The browser steps against small imitation pages (FR-C-06). Not evidence about real Moodle.

Skipped where Playwright or its Chromium is not installed, which includes CI today.
"""

import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from checker.accounts import ACCOUNTS
from checker.errors import UsageError

pytest.importorskip("playwright.sync_api")

LOGIN = """<form method="post" action="/login/index.php"><input id="username" name="username">
<input id="password" name="password" type="password"><button id="loginbtn">Log in</button></form>"""
CFG = "<script>window.M = {{cfg: {{sesskey: 'k', userId: {id}}}}};</script>"
NEW_USER = """<form method="post" action="/user/editadvanced.php?id=-1">{error}
<input id="id_username" name="username">
<a href="#" data-passwordunmask="edit" onclick="id_newpassword.hidden=false">edit</a>
<input id="id_newpassword" name="newpassword" hidden>
<input id="id_firstname" name="firstname"><input id="id_lastname" name="lastname">
<input id="id_email" name="email"><button id="id_submitbutton">Create user</button></form>"""


class Moodle(ThreadingHTTPServer):
    users: dict[str, tuple[int, str, str]]
    confirmation = True


class Handler(BaseHTTPRequestHandler):
    server: Moodle

    def log_message(self, *args: Any) -> None:
        pass

    def _page(self, body: str, user_id: int = 2) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write((CFG.format(id=user_id) + body).encode())

    def _go(self, where: str) -> None:
        self.send_response(303)
        self.send_header("Location", where)
        self.end_headers()

    def do_GET(self) -> None:
        path, query = urlsplit(self.path).path, parse_qs(urlsplit(self.path).query)
        if path == "/login/index.php":
            self._page(LOGIN, 0)
        elif path == "/user/editadvanced.php":
            self._page(NEW_USER.format(error=""))
        elif path == "/home":
            self._page("home", int(query["id"][0]))
        elif path == "/admin/user.php" and "delete" in query:
            user_id = int(query["delete"][0])
            name = next(u[2] for u in self.server.users.values() if u[0] == user_id)
            form = (
                f'<form method="post" action="/admin/user.php">'
                f'<input type="hidden" name="delete" value="{user_id}">'
                f'<input type="hidden" name="confirm" value="x"><button>Delete</button></form>'
            )
            self._page(
                f'<div role="main">{name} {form if self.server.confirmation else ""}</div>'
            )
        else:
            self._page("users")

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        data = {k: v[0] for k, v in parse_qs(self.rfile.read(length).decode()).items()}
        path = urlsplit(self.path).path
        if path == "/login/index.php":
            user = self.server.users.get(data["username"])
            if user and user[1] == data["password"]:
                self._go(f"/home?id={user[0]}")
            else:
                self._page(LOGIN, 0)
        elif path == "/user/editadvanced.php":
            if data["username"] in self.server.users:
                self._page(
                    NEW_USER.format(error='<div id="id_error_username">taken</div>')
                )
                return
            full = f"{data['firstname']} {data['lastname']}"
            self.server.users[data["username"]] = (
                10 + len(self.server.users),
                data["newpassword"],
                full,
            )
            self._go("/admin/user.php")
        else:
            gone = int(data["delete"])
            self.server.users = {
                n: u for n, u in self.server.users.items() if u[0] != gone
            }
            self._go("/admin/user.php")


@pytest.fixture
def moodle() -> Iterator[Moodle]:
    server = Moodle(("127.0.0.1", 0), Handler)
    server.users = {}
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def site(moodle: Moodle) -> Iterator[Any]:
    from checker.moodle_browser import BrowserSite

    browser = BrowserSite(
        f"http://127.0.0.1:{moodle.server_port}",
        headed=False,
        sign_in_admin=lambda page: None,
    )
    try:
        browser.sign_in("nobody", "wrong")
    except UsageError as error:
        browser.close()
        if "could not start" in str(error):
            pytest.skip("Chromium for Playwright is not installed")
        raise
    yield browser
    browser.close()


def test_create_sign_in_and_delete(site: Any, moodle: Moodle) -> None:
    learner = ACCOUNTS[0]
    assert site.create_user(learner, "pw-1") is True
    assert site.create_user(learner, "pw-2") is False
    user_id = site.sign_in(learner.username, "pw-1")
    assert user_id == moodle.users[learner.username][0]
    assert site.sign_in(learner.username, "wrong") is None
    site.delete_user(user_id, learner.full_name)
    assert moodle.users == {}


def test_nothing_is_pressed_without_a_confirmation_form(
    site: Any, moodle: Moodle
) -> None:
    learner = ACCOUNTS[0]
    site.create_user(learner, "pw-1")
    moodle.confirmation = False
    with pytest.raises(UsageError):
        site.delete_user(moodle.users[learner.username][0], learner.full_name)
    assert learner.username in moodle.users


def test_a_failing_step_is_named_without_the_address(site: Any, moodle: Moodle) -> None:
    site._admin_page().set_default_timeout(500)
    moodle.users = {}
    site._base = "http://127.0.0.1:1"
    with pytest.raises(UsageError) as caught:
        site.create_user(ACCOUNTS[0], "pw-1")
    assert "failed" in str(caught.value)
    assert "127.0.0.1" not in str(caught.value) and "pw-1" not in str(caught.value)


def test_a_browser_that_cannot_start_says_how_to_install_it() -> None:
    from checker.moodle_browser import BrowserSite

    browser = BrowserSite("http://127.0.0.1:1", headed=False)
    browser._playwright.stop()

    def launch(**options: Any) -> None:
        raise RuntimeError("Executable does not exist")

    browser._playwright = SimpleNamespace(
        chromium=SimpleNamespace(launch=launch), stop=lambda: None
    )
    with pytest.raises(UsageError) as caught:
        browser.sign_in("nobody", "wrong")
    assert "playwright install chromium" in str(caught.value)
    browser.close()
