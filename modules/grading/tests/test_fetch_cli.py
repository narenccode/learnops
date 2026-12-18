"""FR-G-01, the `grading fetch` command (PRD OPS-05, C-05; design §6.2; decision 0020).

A scripted fake Moodle answers by function name, so nothing reaches a network. The answers are
fictional, in the shapes seen on the Moodle 5.3 lab on 7 December 2026.
"""

from __future__ import annotations

import io
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from contracts import Criterion, MarkingTable, render_marking_table_html
from grading.cli import main
from moodle_ws import FileNotFound, MoodleUnreachable, SiteSettings, TokenInvalid
from moodle_ws.http_transport import HttpTransport

ENV = {
    "MOODLE53_URL": "https://moodle53.lab.invalid",
    "MOODLE53_WS_TOKEN": "faketoken4tests",
}
SECRET_TEXT = "Report: a private reflection"
TABLE_TEXT = "The demo link opens the app."
TABLE = render_marking_table_html(
    MarkingTable(
        "table",
        (
            Criterion("Working demo", 6, TABLE_TEXT, ()),
            Criterion("Report", 4, "The report explains two choices.", ()),
        ),
        10,
    ),
    10,
).html
assert TABLE is not None


def assignment(id_: int, cmid: int, **change: Any) -> dict[str, Any]:
    row = {
        "id": id_,
        "cmid": cmid,
        "course": 6,
        "name": f"Week {id_}",
        "intro": f"<p>task</p>{TABLE}",
        "introformat": 1,
        "grade": 10,
        "markingworkflow": 1,
        "teamsubmission": 0,
        "configs": [
            {
                "plugin": "onlinetext",
                "subtype": "assignsubmission",
                "name": "enabled",
                "value": "1",
            }
        ],
    }
    return row | change


def submission(
    user: int, status: str = "submitted", state: str = "notmarked"
) -> dict[str, Any]:
    text = f"<p>Repository: https://example.org/r{user}</p><p>Demo: https://example.org/d{user}</p><p>{SECRET_TEXT}</p>"
    return {
        "id": user,
        "userid": user,
        "attemptnumber": 0,
        "status": status,
        "groupid": 0,
        "timemodified": 1795610928,
        "gradingstatus": state,
        "plugins": [
            {
                "type": "onlinetext",
                "editorfields": [{"name": "onlinetext", "text": text, "format": 1}],
            }
        ],
    }


class FakeMoodle:
    def __init__(
        self,
        failure: Exception | None = None,
        course_found: bool = True,
        rows: list[dict[str, Any]] | None = None,
    ) -> None:
        self.failure = failure
        self.course_found = course_found
        self.rows = (
            rows if rows is not None else [submission(21), submission(22, "new")]
        )
        self.functions: list[str] = []
        self.files: dict[str, bytes] = {}
        self.downloads: list[str] = []

    def download(
        self,
        settings: SiteSettings,
        path: str,
        max_bytes: int,
        expected_size: int | None = None,
    ) -> bytes:
        self.downloads.append(path)
        if path not in self.files:
            raise FileNotFound("not found")
        return self.files[path][:max_bytes]

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        self.functions.append(function)
        if self.failure is not None:
            raise self.failure
        if function == "core_course_get_courses_by_field":
            rows = (
                [{"id": 6, "shortname": "DEMO", "fullname": "Demo"}]
                if self.course_found
                else []
            )
            return {"courses": rows, "warnings": []}
        if function == "mod_assign_get_assignments":
            team = assignment(33, 85, teamsubmission=1)
            return {
                "courses": [{"id": 6, "assignments": [assignment(32, 84), team]}],
                "warnings": [],
            }
        assert function == "mod_assign_get_submissions"
        assert params == {"assignmentids": [32]}
        return {
            "assignments": [{"assignmentid": 32, "submissions": self.rows}],
            "warnings": [],
        }


def run(
    args: list[str], moodle: FakeMoodle | None = None, env: Mapping[str, str] = ENV
) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    fake = moodle or FakeMoodle()
    code = main(args, environ=env, transport=lambda: fake, out=out, err=err)
    return code, out.getvalue(), err.getvalue()


BASE = ["fetch", "--site", "moodle53", "--course-shortname", "DEMO"]


def test_dry_run_lists_what_a_fetch_would_take() -> None:
    moodle = FakeMoodle()
    code, out, err = run([*BASE, "--dry-run"], moodle)
    assert (code, err) == (0, "")
    assert "nothing is stored" in out.lower()
    assert "cmid 84" in out and "to grade" in out
    assert "cmid 85" in out and "team submission" in out
    assert "learner 21" in out and "learner 22" in out
    assert "marking table: 2 criteria, 10 points" in out
    assert moodle.functions == [
        "core_course_get_courses_by_field",
        "mod_assign_get_assignments",
        "mod_assign_get_submissions",
    ]


def test_the_output_never_holds_submission_text_or_links() -> None:
    _, out, _ = run([*BASE, "--dry-run"])
    assert (
        SECRET_TEXT not in out and "example.org" not in out and "faketoken" not in out
    )
    assert TABLE_TEXT not in out  # the table's text is Moodle's, not ours to print


class Tables(FakeMoodle):
    """Assignment 32 with the description given; the others as in FakeMoodle."""

    def __init__(self, intro: str, grade: int = 10) -> None:
        super().__init__()
        self.intro, self.grade = intro, grade

    def call(
        self, settings: SiteSettings, function: str, params: Mapping[str, Any]
    ) -> Any:
        if function == "mod_assign_get_submissions":
            self.functions.append(function)
            raise AssertionError("an assignment that is not to grade is never read")
        answer = super().call(settings, function, params)
        if function == "mod_assign_get_assignments":
            first = answer["courses"][0]["assignments"][0]
            first["intro"], first["grade"] = self.intro, self.grade
        return answer


@pytest.mark.parametrize(
    ("intro", "grade", "lines"),
    [
        (
            "<p>task</p>",
            10,
            ["skipped, its description has no marking table. Fix the marking table"],
        ),
        (
            str(TABLE).replace("<td>6</td>", "<td>six</td>"),
            10,
            [
                "skipped, its marking table could not be read",
                "marking table: not in the exact form (bad_points, criterion row 1). Fix the",
            ],
        ),
        (
            str(TABLE),
            20,
            [
                "skipped, its marking table's total is not the assignment's maximum grade",
                "marking table: 2 criteria, 10 points; the assignment's maximum grade in Moodle "
                "is 20. Fix the marking table",
            ],
        ),
    ],
)
def test_an_assignment_without_a_good_table_is_listed_with_why_and_not_read(
    intro: str, grade: int, lines: list[str]
) -> None:
    moodle = Tables(intro, grade)
    code, out, err = run([*BASE, "--dry-run"], moodle)
    assert (code, err) == (0, "")
    assert "2 assignments, 0 to grade, 0 submissions to grade" in out
    for line in lines:
        assert line in out
    assert "mod_assign_get_submissions" not in moodle.functions
    assert "six" not in out and TABLE_TEXT not in out


def test_check_is_ok_when_the_reads_answer() -> None:
    code, out, _ = run([*BASE, "--check"])
    assert code == 0 and "ok" in out.lower()


def test_check_reports_a_missing_course_as_a_problem() -> None:
    code, _, err = run([*BASE, "--check"], FakeMoodle(course_found=False))
    assert code == 1 and "DEMO" not in err  # the shortname given is not repeated
    assert "not found" in err.lower()


def test_dry_run_with_a_missing_course_is_an_error() -> None:
    assert run([*BASE, "--dry-run"], FakeMoodle(course_found=False))[0] == 2


def test_without_a_database_a_normal_run_is_refused_before_contacting_moodle() -> None:
    moodle = FakeMoodle()
    code, _, err = run(BASE, moodle)
    assert code == 2 and "database" in err.lower() and "--dry-run" in err
    assert moodle.functions == []


@pytest.mark.parametrize("failure", [MoodleUnreachable("x"), TokenInvalid("x")])
def test_a_moodle_failure_is_exit_2_with_the_librarys_message(
    failure: Exception,
) -> None:
    code, _, err = run([*BASE, "--check"], FakeMoodle(failure=failure))
    assert code == 2 and "faketoken" not in err and "Traceback" not in err


def test_missing_settings_are_exit_2_and_name_the_variable() -> None:
    code, _, err = run([*BASE, "--check"], env={})
    assert code == 2 and "MOODLE53_URL" in err


@pytest.mark.parametrize(
    "args",
    [
        [*BASE, "--dry-run", "--check"],
        ["fetch", "--course-shortname", "DEMO", "--check"],
        ["fetch", "--site", "moodle53", "--check"],
        ["fetch", "--site", "moodle99", "--course-shortname", "DEMO", "--check"],
        ["fetch", "--site", "moodle53", "--course-shortname", " ", "--check"],
        ["fetch", "--sit", "moodle53", "--course-shortname", "DEMO", "--check"],
        ["unknown"],
        [],
    ],
)
def test_bad_usage_is_exit_2(args: list[str]) -> None:
    moodle = FakeMoodle()
    assert run(args, moodle)[0] == 2
    assert moodle.functions == []


def test_the_config_file_supplies_values_and_the_command_line_wins(
    tmp_path: Path,
) -> None:
    config = tmp_path / "fetch.yaml"
    config.write_text(
        "site: moodle53\ncourse-shortname: OTHER\ncheck: true\n", encoding="utf-8"
    )
    moodle = FakeMoodle()
    code, _, _ = run(
        ["fetch", "--config", str(config), "--course-shortname", "DEMO"], moodle
    )
    assert code == 0
    assert moodle.functions[0] == "core_course_get_courses_by_field"


@pytest.mark.parametrize(
    "text",
    [
        "token: abc\n",
        "check: yes please\n",
        "- a list\n",
        "site: [1]\n",
        "check: true\ncheck: false\n",
        "site: moodle53: x\n",
    ],
)
def test_a_bad_config_file_is_refused_without_echoing_it(
    tmp_path: Path, text: str
) -> None:
    config = tmp_path / "fetch.yaml"
    config.write_text(text, encoding="utf-8")
    code, _, err = run(["fetch", "--config", str(config)])
    assert code == 2 and "abc" not in err and "please" not in err


def test_a_missing_config_file_is_exit_2(tmp_path: Path) -> None:
    assert run(["fetch", "--config", str(tmp_path / "none.yaml")])[0] == 2


def test_control_characters_in_moodle_names_are_not_printed() -> None:
    class Evil(FakeMoodle):
        def call(
            self, settings: SiteSettings, function: str, params: Mapping[str, Any]
        ) -> Any:
            answer = super().call(settings, function, params)
            if function == "mod_assign_get_assignments":
                answer["courses"][0]["assignments"][0]["name"] = (
                    "Week\x1b[31m red\nline"
                )
            return answer

    _, out, _ = run([*BASE, "--dry-run"], Evil())
    assert "\x1b" not in out and "Week" in out


def test_released_and_ready_for_release_work_is_listed_but_not_to_grade() -> None:
    """Review on #397: three submitted learners in notmarked, readyforrelease and released."""
    rows = [
        submission(21),
        submission(23, state="readyforrelease"),
        submission(24, state="released"),
    ]
    code, out, _ = run([*BASE, "--dry-run"], FakeMoodle(rows=rows))
    assert code == 0
    assert "1 submissions to grade" in out
    assert "learner 21, attempt 0: to grade" in out
    assert "learner 23, attempt 0: not graded, already ready for release" in out
    assert "learner 24, attempt 0: not graded, already released" in out
    code, out, _ = run([*BASE, "--check"], FakeMoodle(rows=rows))
    assert code == 0 and "1 submissions to grade" in out


def test_a_name_the_output_cannot_encode_does_not_stop_the_run() -> None:
    """Review on #397: Windows, output redirected, cp1252; an arrow in a Moodle name."""

    class Arrow(FakeMoodle):
        def call(
            self, settings: SiteSettings, function: str, params: Mapping[str, Any]
        ) -> Any:
            answer = super().call(settings, function, params)
            if function == "mod_assign_get_assignments":
                answer["courses"][0]["assignments"][0]["name"] = "Week 1 \u2192 RAG"
            return answer

    raw = io.BytesIO()
    out = io.TextIOWrapper(raw, encoding="cp1252")
    err = io.StringIO()
    fake = Arrow()
    code = main(
        [*BASE, "--dry-run"], environ=ENV, transport=lambda: fake, out=out, err=err
    )
    out.flush()
    assert (code, err.getvalue()) == (0, "")
    text = raw.getvalue().decode("cp1252")
    assert '"Week 1 ? RAG"' in text
    assert "Suspended learners are not listed" in text  # the run reached its end


# --- the report file (B1.5 rule 4) -----------------------------------------------------------

REPORT_TEXT = "I chose a queue because the private jobs are slow."
FILE_PATH = (
    "webservice/pluginfile.php/99/assignsubmission_file/submission_files/7/report.md"
)


def with_report_file(
    user: int, name: str = "report.md", size: int | None = None
) -> dict[str, Any]:
    """A submission whose online text has no Report: section, and one uploaded file."""
    row = submission(user)
    row["plugins"][0]["editorfields"][0]["text"] = (
        f"<p>Repository: https://example.org/r{user}</p><p>Demo: https://example.org/d{user}</p>"
    )
    entry = {
        "filename": name,
        "filesize": len(REPORT_TEXT.encode()) if size is None else size,
        "mimetype": "text/markdown",
        "isexternalfile": False,
        "fileurl": f"{ENV['MOODLE53_URL']}/{FILE_PATH}",
    }
    row["plugins"].append(
        {"type": "file", "fileareas": [{"area": "submission_files", "files": [entry]}]}
    )
    return row


def test_dry_run_downloads_the_report_file_and_never_prints_it() -> None:
    moodle = FakeMoodle(rows=[with_report_file(21)])
    moodle.files[FILE_PATH] = REPORT_TEXT.encode()
    code, out, err = run([*BASE, "--dry-run"], moodle)
    assert (code, err) == (0, "")
    assert (
        "learner 21, attempt 0: to grade; repository found; demo found; report found"
        in out
    )
    assert moodle.downloads == [FILE_PATH]
    assert "private" not in out and "pluginfile" not in out and "faketoken" not in out


def test_check_downloads_nothing() -> None:
    moodle = FakeMoodle(rows=[with_report_file(21)])
    code, _, _ = run([*BASE, "--check"], moodle)
    assert code == 0 and moodle.downloads == []


def test_a_report_file_moodle_cannot_find_is_a_reason_not_a_stop() -> None:
    moodle = FakeMoodle(rows=[with_report_file(21)])
    code, out, _ = run([*BASE, "--dry-run"], moodle)
    assert code == 0
    assert "report report_file_not_found" in out


def test_a_file_of_another_length_than_moodle_listed_stops_the_fetch() -> None:
    """An error answer instead of the file (seen on the lab, 8 Dec 2026) is never read as text."""
    moodle = FakeMoodle(rows=[with_report_file(21, size=999)])
    moodle.files[FILE_PATH] = REPORT_TEXT.encode()
    code, out, err = run([*BASE, "--dry-run"], moodle)
    assert code == 2 and "private" not in out + err


def test_a_report_file_too_large_is_not_downloaded() -> None:
    moodle = FakeMoodle(rows=[with_report_file(21, size=2_000_000)])
    code, out, _ = run([*BASE, "--dry-run"], moodle)
    assert code == 0 and "report report_file_too_large" in out
    assert moodle.downloads == []


class _Answer:
    """One HTTP answer body, read the way HttpTransport reads it."""

    def __init__(self, body: bytes) -> None:
        self._body = body

    def read1(self, amt: int = -1, /) -> bytes:
        part, self._body = self._body[:amt], self._body[amt:]
        return part

    def __enter__(self) -> _Answer:
        return self

    def __exit__(self, *args: object) -> None:
        return None


def test_a_learners_report_that_looks_like_moodles_error_is_their_report() -> None:
    """Review on #403: with the real HTTP download, learner 21's report.md holding JSON such as
    {"errorcode": "invalidtoken"} stopped the fetch for the whole course with exit 2."""
    bodies = {21: b'{"errorcode": "invalidtoken"}', 22: REPORT_TEXT.encode()}

    class Http(FakeMoodle):
        def download(
            self,
            settings: SiteSettings,
            path: str,
            max_bytes: int,
            expected_size: int | None = None,
        ) -> bytes:
            user = 21 if "/21/" in path else 22
            transport = HttpTransport(lambda request, timeout: _Answer(bodies[user]))
            return transport.download(settings, path, max_bytes, expected_size)

    rows = []
    for user, body in bodies.items():
        row = with_report_file(user, size=len(body))
        entry = row["plugins"][1]["fileareas"][0]["files"][0]
        entry["fileurl"] = entry["fileurl"].replace("/7/", f"/{user}/")
        rows.append(row)
    code, out, err = run([*BASE, "--dry-run"], Http(rows=rows))
    assert (code, err) == (0, "")
    assert (
        "learner 21, attempt 0: to grade; repository found; demo found; report found"
        in out
    )
    assert (
        "learner 22, attempt 0: to grade; repository found; demo found; report found"
        in out
    )
    assert "errorcode" not in out
