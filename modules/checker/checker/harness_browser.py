"""The harness's steps on Moodle's own pages: restore, enrol, delete a course (FR-C-08).

Everything is done as the administrator would do it, in the window where they signed in; Moodle
is never changed in any other way (PRD A7 rule 1). A step that does not find its control stops,
names itself and keeps a screenshot.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from . import messages
from .integration import RestoreRejected, StepFailed
from .moodle_browser import STEP_WAIT_MS, error_kind, open_page
from .role_browser import RoleSite

NEXT = "#id_submitbutton"
COMPLETED = "[role='main'] a[href*='/course/view.php?id=']"
# The controls of a page where a step failed: names and kinds only, never what was typed into
# them (only a button's own caption).
CONTROLS = """() => [...document.querySelectorAll('input, select, textarea, button, a.btn')].map(e =>
  [e.tagName.toLowerCase(), e.type, e.name, e.id, e.offsetParent ? 'shown' : 'hidden',
   ['submit', 'button'].includes(e.type) ? (e.value || e.innerText).trim().slice(0, 40) : '']
  .join('|')).join('\\n')"""
SYSTEM_RESTORE = "/backup/restorefile.php?contextid=1"
# Moodle shows its own refusal of a backup as an error notification in the main region.
# Not yet seen on the real lab: until a deliberately broken backup shows the real page, anything
# this does not match counts as a harness fault and writes no build result.
MOODLE_ERROR = "[role='main'] .alert-danger, [role='main'] .notifyproblem"
COURSE_ID = "() => (window.M && M.cfg && M.cfg.courseId > 1) ? M.cfg.courseId : null"


class HarnessBrowser(RoleSite):
    def __init__(self, *args: Any, timeout_seconds: int = 1800, **options: Any) -> None:
        super().__init__(*args, **options)
        self._long_ms = timeout_seconds * 1000
        self._restoring = False

    @contextmanager
    def _page(self) -> Iterator[Any]:
        page = self._admin_page()
        try:
            yield page
        except StepFailed:
            raise
        except Exception as error:
            try:
                shot, controls = page.screenshot(), str(page.evaluate(CONTROLS))
            except Exception:
                shot, controls = None, ""
            # A Playwright error quotes the lab address: only the step and the class go on.
            reason = messages.ROLES_STEP_FAILED.format(
                step=self._step, kind=error_kind(error)
            )
            if self._restoring and _moodle_refused(page):
                raise RestoreRejected(
                    messages.RESTORE_REJECTED.format(step=self._step), shot, controls
                ) from None
            raise StepFailed(reason, shot, controls) from None

    def _press(self, page: Any, selector: str, step: str) -> None:
        self._step = step
        with page.expect_navigation(
            timeout=self._long_ms, wait_until="domcontentloaded"
        ):
            page.click(selector)

    def restore(self, backup: Path, shortname: str) -> int:
        self._restoring = False
        try:
            return self._restore(backup, shortname)
        finally:
            self._restoring = False

    def _restore(self, backup: Path, shortname: str) -> int:
        with self._page() as page:
            self._step = "open the restore page"
            open_page(page, self._base + SYSTEM_RESTORE)
            self._step = "open the file picker"
            page.click("input[name='backupfilechoose']")
            self._step = "choose the backup file"
            upload = page.locator("input[type='file'][name='repo_upload_file']")
            if upload.count() == 0:
                page.get_by_text("Upload a file").first.click()
            upload.set_input_files(str(backup))
            self._step = "upload the backup file"
            # Only from here has Moodle been sent the file: an error box on an earlier step
            # (a session or permission problem) says nothing about the backup.
            self._restoring = True
            page.click(".fp-upload-btn")
            page.wait_for_selector(".filepicker-filename a", timeout=self._long_ms)
            self._press(page, NEXT, "send the backup file")
            self._press(
                page,
                "form[action*='restore.php'] [type='submit']",
                "confirm the backup contents",
            )
            self._step = "choose a new course and a category"
            # 2 is Moodle's TARGET_NEW_COURSE: any other value could restore over a course.
            target = page.locator("form:has(input[name='target'][value='2'])")
            target.locator("input[name='target'][value='2']").check()
            target.locator("input[name='targetid']").first.check()
            self._press(
                page,
                "form:has(input[name='target'][value='2']) input[type='submit']",
                "continue to the settings",
            )
            self._press(page, NEXT, "keep the settings")
            for label, part in (
                ("Course name", "fullname"),
                ("Course short name", "shortname"),
            ):
                self._step = f"fill the {label.lower()}"
                by_name = page.locator(f"input[name*='{part}']:visible")
                page.get_by_label(label, exact=True).or_(by_name).first.fill(shortname)
            self._press(page, NEXT, "keep the contents list")
            self._press(page, NEXT, "perform the restore")
            # Moodle 5.3 ends with a link styled as a button; it is there once the restore is done.
            self._step = "wait for the restore to complete"
            page.locator(COMPLETED).first.wait_for(timeout=self._long_ms)
            # The id comes from the short name, so it cannot be another course's.
            course_id = self._course_id(page, shortname)
            if course_id is None:
                raise StepFailed(messages.INTEGRATION_NO_COURSE_ID)
            return course_id

    def enrol(self, course_id: int, email: str, role_name: str) -> None:
        with self._page() as page:
            self._step = "open the enrolment methods"
            open_page(page, f"{self._base}/enrol/instances.php?id={int(course_id)}")
            link = page.locator("a[href*='/enrol/manual/manage.php?enrolid=']").first
            self._step = "open manual enrolment"
            open_page(page, link.evaluate("a => a.href"))
            self._step = "find the account"
            page.fill("#addselect_searchtext", email)
            option = page.locator("#addselect option", has_text=email).first
            option.wait_for(state="attached", timeout=STEP_WAIT_MS)
            page.select_option("#addselect", option.get_attribute("value"))
            self._step = "choose the role"
            page.select_option("#menuroleid", label=role_name)
            self._press(page, "#add", "enrol the account")
            self._step = "see the account enrolled"
            page.locator("#removeselect option", has_text=email).first.wait_for(
                state="attached"
            )

    def find_course(self, shortname: str) -> int | None:
        with self._page() as page:
            return self._course_id(page, shortname)

    def _course_id(self, page: Any, shortname: str) -> int | None:
        self._step = "look for the course"
        open_page(
            page, f"{self._base}/course/view.php?name={quote(shortname, safe='')}"
        )
        found = page.evaluate(COURSE_ID)
        return int(found) if found else None

    def delete_course(self, course_id: int, shortname: str) -> None:
        with self._page() as page:
            self._step = "open the delete page"
            open_page(page, f"{self._base}/course/delete.php?id={int(course_id)}")
            form = (
                f"form:has(input[name='id'][value='{int(course_id)}'])"
                ":has(input[name='delete'])"
            )
            # Press only the form for this id, and only if the page names the harness's course.
            if page.locator(form).count() != 1 or shortname not in page.inner_text(
                "[role='main']"
            ):
                raise StepFailed(messages.INTEGRATION_WRONG_DELETE_PAGE)
            self._press(
                page,
                f"{form} button:not([type='button']):not([type='reset']), "
                f"{form} input[type='submit']",
                "confirm the deletion",
            )


def _moodle_refused(page: Any) -> bool:
    """Is Moodle's own error notification on the page? A page that cannot be read says no."""
    try:
        return bool(page.locator(MOODLE_ERROR).first.is_visible())
    except Exception:
        return False
