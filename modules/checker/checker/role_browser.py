"""A signed-in browser per role, for the role tests (FR-C-06). Moodle is only read.

Each test account signs in once; the administrator signs in by hand in a visible window. The
sign-in state is kept in memory for the run and never written to disk. Every size then gets its
own fresh browser context with that state.
"""

from collections.abc import Mapping
from typing import Any
from urllib.parse import quote

from . import messages
from .errors import UsageError
from .moodle_browser import STEP_WAIT_MS, BrowserSite, error_kind, open_page
from .roles import PageView, Profile, ViewFailed

# What a person sees: collapsed menus and hidden elements are left out.
VISIBLE_TEXT = "() => document.body.innerText"
# All text in the page, hidden parts included, so a forbidden text cannot hide in a closed menu.
# Scripts and styles are dropped: their strings are not content.
FULL_TEXT = """() => {
  const copy = document.body.cloneNode(true);
  copy.querySelectorAll('script, style, noscript, template').forEach((e) => e.remove());
  return copy.textContent;
}"""


class RoleSite(BrowserSite):
    def __init__(self, *args: Any, **options: Any) -> None:
        super().__init__(*args, **options)
        self._states: dict[str, Any] = {}

    def prepare(self, accounts: Mapping[str, tuple[str, str]]) -> None:
        """Sign in every role once. Raises UsageError naming the account that cannot."""
        for role, (username, password) in accounts.items():
            self._states[role] = self._login_state(username, password)
        with self._steps():
            self._admin_page()
            self._states["administrator"] = self._admin.context.storage_state()

    def _login_state(self, username: str, password: str) -> Any:
        browser = self._quiet_browser()
        context = browser.new_context()
        try:
            if self._sign_in(context, username, password) is None:
                raise UsageError(messages.ROLES_CANNOT_SIGN_IN.format(name=username))
            return context.storage_state()
        finally:
            context.close()

    def _quiet_browser(self) -> Any:
        if self._quiet is None:
            self._quiet = self._launch(headless=True)
        return self._quiet

    def view(self, role: str, profile: Profile, course: str) -> PageView:
        context = self._quiet_browser().new_context(
            storage_state=self._states.get(role),  # a visitor has none
            viewport={"width": profile.width, "height": profile.height},
            device_scale_factor=profile.scale,
        )
        page = None
        try:
            self._step = "open the course page"
            page = context.new_page()
            page.set_default_timeout(STEP_WAIT_MS)
            open_page(
                page, f"{self._base}/course/view.php?name={quote(course, safe='')}"
            )
            self._step = "read the page"
            visible = page.evaluate(VISIBLE_TEXT)
            full = page.evaluate(FULL_TEXT)
            self._step = "take the screenshot"
            return PageView(visible, full, page.screenshot())
        except Exception as error:
            # A Playwright error quotes the lab address: only the step and the class go on.
            reason = messages.ROLES_STEP_FAILED.format(
                step=self._step, kind=error_kind(error)
            )
            raise ViewFailed(reason, _screenshot(page)) from None
        finally:
            context.close()


def _screenshot(page: Any) -> bytes | None:
    if page is None:
        return None
    try:
        shot: bytes = page.screenshot()
        return shot
    except Exception:
        return None
