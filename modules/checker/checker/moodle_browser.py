"""Moodle's own pages, driven with Playwright, for the test-account script (FR-C-06).

Moodle is used as a person would use it and is never changed (PRD A7 rule 1). The administrator
signs in by hand in a visible window; the script never sees or stores that password. The test
accounts are signed in headless, each in a fresh context.
"""

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

from . import lab_tls, messages
from .accounts import Account
from .errors import UsageError

SIGN_IN_WAIT_MS = 600_000
STEP_WAIT_MS = 60_000
NEW_USER = "/user/editadvanced.php?id=-1"
FIND_USER_ID = """() => {
  if (window.M && M.cfg && M.cfg.userId > 1) return M.cfg.userId;
  const link = document.querySelector("a[href*='/user/profile.php?id=']");
  return link ? Number(new URL(link.href).searchParams.get("id")) : null;
}"""

NET_CODE = re.compile(r"net::(ERR_[A-Z0-9_]+)")


def error_kind(error: Exception) -> str:
    """The error class, and Chromium's own error code if it gave one. Never the address."""
    found = NET_CODE.search(str(error))
    name = type(error).__name__
    return f"{name}, {found.group(1)}" if found else name


LOAD_GRACE_MS = 10_000


def open_page(page: Any, url: str) -> None:
    """Open a page and wait for its content, then give the rest a short grace.

    Over https the lab sometimes leaves one resource hanging for more than 30 seconds. Moodle's
    own text is in the page itself, so a page that never reports "load" is still read.
    """
    page.goto(url, wait_until="domcontentloaded")
    try:
        page.wait_for_load_state("load", timeout=LOAD_GRACE_MS)
    except Exception as error:
        if type(error).__name__ != "TimeoutError":
            raise


class BrowserSite:
    def __init__(
        self,
        address: str,
        *,
        headed: bool = True,
        sign_in_admin: Callable[[Any], None] | None = None,
    ) -> None:
        try:
            from playwright.sync_api import (  # type: ignore[import-not-found, unused-ignore]
                sync_playwright,
            )
        except ImportError:
            raise UsageError(messages.ACCOUNTS_NO_PLAYWRIGHT) from None
        self._base = address.rstrip("/")
        self._headed = headed
        self._sign_in_admin = sign_in_admin or self._wait_for_person
        self._playwright = sync_playwright().start()
        self._quiet: Any = None
        self._window: Any = None
        self._admin: Any = None
        self._step = ""

    @contextmanager
    def _steps(self) -> Iterator[None]:
        # A Playwright error quotes the lab address, so only the step and the class are passed on.
        try:
            yield
        except UsageError:
            raise
        except Exception as error:
            raise UsageError(
                messages.ACCOUNTS_STEP_FAILED.format(
                    step=self._step, kind=error_kind(error)
                )
            ) from None

    def close(self) -> None:
        for browser in (self._quiet, self._window):
            if browser is not None:
                browser.close()
        self._playwright.stop()

    def _launch(self, *, headless: bool) -> Any:
        try:
            return self._playwright.chromium.launch(
                headless=headless, args=lab_tls.chromium_args(self._base)
            )
        except Exception as error:
            raise UsageError(
                messages.ACCOUNTS_NO_BROWSER.format(kind=type(error).__name__)
            ) from None

    def require_admin(self) -> None:
        with self._steps():
            self._admin_page()

    def sign_in(self, username: str, password: str) -> int | None:
        if self._quiet is None:
            self._quiet = self._launch(headless=True)
        context = self._quiet.new_context()
        try:
            return self._sign_in(context, username, password)
        finally:
            context.close()

    def _sign_in(self, context: Any, username: str, password: str) -> int | None:
        with self._steps():
            self._step = "open the login page"
            page = context.new_page()
            page.set_default_timeout(STEP_WAIT_MS)
            open_page(page, f"{self._base}/login/index.php")
            self._step = "fill the username"
            page.fill("#username", username)
            self._step = "fill the password"
            page.fill("#password", password)
            self._step = "press Log in and wait for the next page"
            # The page after the login may never finish loading everything (a slow or blocked
            # resource), so the page content is enough.
            with page.expect_navigation(wait_until="domcontentloaded"):
                page.click("#loginbtn")
            if "/login/index.php" in page.url:
                return None
            user_id = page.evaluate(FIND_USER_ID)
            if not user_id:
                raise UsageError(messages.ACCOUNTS_NO_USER_ID.format(name=username))
            return int(user_id)

    def create_user(self, account: Account, password: str) -> bool:
        with self._steps():
            page = self._admin_page()
            open_page(page, self._base + NEW_USER)
            self._step = "fill the username"
            page.fill("#id_username", account.username)
            # Moodle hides the password box until its "edit" control is pressed.
            self._step = "open the password box"
            page.click("[data-passwordunmask='edit']")
            page.fill("#id_newpassword", password)
            self._step = "fill the names and email"
            page.fill("#id_firstname", account.first_name)
            page.fill("#id_lastname", account.last_name)
            page.fill("#id_email", account.email)
            with page.expect_navigation(wait_until="domcontentloaded"):
                self._step = "press Create user"
                page.click("#id_submitbutton")
            if "/user/editadvanced.php" not in page.url:
                return True
            if page.locator("#id_error_username").is_visible():
                return False
            raise UsageError(
                messages.ACCOUNTS_FORM_REFUSED.format(name=account.username)
            )

    def delete_user(self, user_id: int, full_name: str) -> None:
        with self._steps():
            page = self._admin_page()
            open_page(page, self._base + NEW_USER)
            self._step = "open the delete page"
            key = page.evaluate("() => M.cfg.sesskey")
            open_page(
                page, f"{self._base}/admin/user.php?delete={int(user_id)}&sesskey={key}"
            )
            # Press only the confirmation form for this very id, and only if the page names the
            # account: a user list also shows the name and has delete controls.
            self._step = "confirm the deletion"
            form = page.locator(
                f"form:has(input[name='delete'][value='{int(user_id)}'])"
                ":has(input[name='confirm'])"
            )
            if form.count() != 1 or full_name not in page.inner_text("[role='main']"):
                raise UsageError(
                    messages.ACCOUNTS_NO_CONFIRMATION.format(name=full_name)
                )
            with page.expect_navigation(wait_until="domcontentloaded"):
                # A button with no type attribute also submits.
                form.locator(
                    "button:not([type='button']):not([type='reset']), input[type='submit']"
                ).click()

    def _admin_page(self) -> Any:
        if self._admin is None:
            self._step = "sign in as administrator"
            self._window = self._launch(headless=not self._headed)
            page = self._window.new_context().new_page()
            page.set_default_timeout(STEP_WAIT_MS)
            open_page(page, f"{self._base}/login/index.php")
            self._sign_in_admin(page)
            open_page(page, self._base + NEW_USER)
            if page.locator("#id_username").count() != 1:
                raise UsageError(messages.ACCOUNTS_NOT_ADMIN)
            self._admin = page
        return self._admin

    def _wait_for_person(self, page: Any) -> None:
        print(messages.ACCOUNTS_SIGN_IN_NOW, flush=True)
        page.wait_for_url(lambda url: "/login/" not in url, timeout=SIGN_IN_WAIT_MS)
