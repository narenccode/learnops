"""The role-test runner and `checker roles` (FR-C-06), with a fake browser: no Moodle, no Chromium."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from checker import roles
from checker.accounts import ACCOUNTS, write_record
from checker.cli import main
from checker.expectations import ROLES, SCREENS, load_expectations
from checker.roles import PROFILES, PageView, Profile, ViewFailed

ADDRESS = "http://secret-lab.invalid"
NEVER_SHOWN = "fixture-never-printed"


def write_expectations(tmp_path: Path) -> Path:
    """Each role sees its own text and must not see a text of its own that others show."""
    entries = [
        {
            "role": role,
            "must_see": [f"Seen-{role}"],
            "must_not_see": [f"Hidden-{role}"],
        }
        for role in ROLES
    ]
    path = tmp_path / "expectations.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "schema": "learnops.role-expectations/v1",
                "course": "FILE-COURSE",
                "expectations": entries,
            }
        ),
        encoding="utf-8",
    )
    return path


def good_page(role: str) -> PageView:
    # The page of each role carries the forbidden text of the previous role, so every forbidden
    # text is shown to someone and the checks prove something.
    previous = ROLES[(ROLES.index(role) - 1) % len(ROLES)]
    text = f"Seen-{role}"
    return PageView(visible=text, full=f"{text} Hidden-{previous}", screenshot=b"png")


class FakeBrowser:
    def __init__(
        self, script: Callable[[str, Profile, int], PageView | ViewFailed] | None = None
    ) -> None:
        self.script = script
        self.calls: list[tuple[str, str, str]] = []
        self.closed = False

    def view(self, role: str, profile: Profile, course: str) -> PageView:
        attempt = sum(1 for c in self.calls if c[:2] == (role, profile.name)) + 1
        self.calls.append((role, profile.name, course))
        answer = (
            good_page(role)
            if self.script is None
            else self.script(role, profile, attempt)
        )
        if isinstance(answer, ViewFailed):
            raise answer
        return answer

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def lab(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    record = {
        a.role: {"username": a.username, "password": NEVER_SHOWN} for a in ACCOUNTS
    }
    accounts_file = tmp_path / "private" / "accounts.yaml"
    write_record(accounts_file, record)
    artefacts = tmp_path / "artefacts"
    monkeypatch.setenv("CHECKER_MOODLE53_URL", ADDRESS)
    monkeypatch.setenv("CHECKER_TEST_ACCOUNTS_FILE", str(accounts_file))
    monkeypatch.setenv("CHECKER_ARTEFACT_DIR", str(artefacts))
    state: dict[str, Any] = {
        "expectations": write_expectations(tmp_path),
        "artefacts": artefacts,
        "browser": FakeBrowser(),
        "opened_with": None,
    }

    def open_browser(address: str, accounts: dict[str, tuple[str, str]]) -> FakeBrowser:
        state["opened_with"] = (address, accounts)
        browser: FakeBrowser = state["browser"]
        return browser

    monkeypatch.setattr(roles, "open_browser", open_browser)
    return state


def run(lab: dict[str, Any], *extra: str) -> int:
    return main(["roles", "--expectations", str(lab["expectations"]), *extra])


def only_run(lab: dict[str, Any]) -> Path:
    (folder,) = (lab["artefacts"] / "role-runs").iterdir()
    return folder


def results(lab: dict[str, Any]) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(
        (only_run(lab) / "results.json").read_text(encoding="utf-8")
    )
    return loaded


def test_the_screen_sizes_are_the_three_profiles_of_ui_02() -> None:
    sizes = [(p.name, p.screen, p.width, p.height, p.scale) for p in PROFILES]
    assert sizes == [
        ("phone", "phone", 375, 812, 1.0),
        ("laptop 100%", "laptop", 1366, 768, 1.0),
        ("laptop 125%", "laptop", 1093, 614, 1.25),
        ("laptop 150%", "laptop", 911, 512, 1.5),
        ("half-screen", "half-screen", 683, 768, 1.0),
    ]
    assert {p.screen for p in PROFILES} == set(SCREENS)


def test_a_passing_run_tests_every_role_on_every_size(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab) == 0

    browser: FakeBrowser = lab["browser"]
    assert len(browser.calls) == len(ROLES) * len(PROFILES) == 25
    assert {c[2] for c in browser.calls} == {"FILE-COURSE"}
    assert browser.closed
    saved = results(lab)
    assert saved["course"] == "FILE-COURSE"
    assert saved["site"] == "moodle53" and saved["moodle_version"] == "5.3"
    assert [c["status"] for c in saved["matrix"]] == ["pass"] * 25
    assert not list(only_run(lab).glob("*.png"))
    out = capsys.readouterr().out
    assert "25 checks: 25 passed, 0 failed, 0 errors, 0 not proven" in out


def test_the_course_option_wins_over_the_file(lab: dict[str, Any]) -> None:
    assert run(lab, "--course", "TMP-R1-roles") == 0
    assert {c[2] for c in lab["browser"].calls} == {"TMP-R1-roles"}
    assert results(lab)["course"] == "TMP-R1-roles"


def test_the_browser_gets_the_recorded_accounts_and_the_address(
    lab: dict[str, Any],
) -> None:
    run(lab)
    address, accounts = lab["opened_with"]
    assert address == ADDRESS
    assert accounts == {a.role: (a.username, NEVER_SHOWN) for a in ACCOUNTS}


def test_a_missing_visible_text_fails_that_cell_with_a_screenshot(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        if (role, profile.name) == ("learner", "phone"):
            return PageView("nothing here", "nothing here", b"shot")
        return good_page(role)

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 1

    failed = [c for c in results(lab)["matrix"] if c["status"] != "pass"]
    assert [(c["role"], c["profile"]) for c in failed] == [("learner", "phone")]
    assert failed[0]["attempts"] == 2
    assert "Seen-learner" in failed[0]["problems"][0]
    assert (only_run(lab) / failed[0]["screenshot"]).read_bytes() == b"shot"
    assert "learner, phone" in capsys.readouterr().out


def test_a_forbidden_text_in_a_hidden_menu_still_fails(lab: dict[str, Any]) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        page = good_page(role)
        if role == "mentor":
            # not visible, but in the page (a collapsed menu): must still be found
            return PageView(page.visible, page.full + " Hidden-mentor", b"shot")
        return page

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 1
    failed = [c for c in results(lab)["matrix"] if c["status"] == "fail"]
    assert {c["role"] for c in failed} == {"mentor"} and len(failed) == 5
    assert "Hidden-mentor" in failed[0]["problems"][0]


def test_a_flaky_step_is_retried_once_and_can_then_pass(lab: dict[str, Any]) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        if role == "visitor" and attempt == 1:
            return ViewFailed("browser step 'open the course page' failed", b"x")
        return good_page(role)

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 0
    visitor = [c for c in results(lab)["matrix"] if c["role"] == "visitor"]
    assert [c["attempts"] for c in visitor] == [2] * 5
    assert len(lab["browser"].calls) == 25 + 5


def test_a_wrong_first_answer_is_retried_too(lab: dict[str, Any]) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        if role == "learner" and attempt == 1:
            return PageView("loading", "loading", b"x")
        return good_page(role)

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 0


def test_a_step_that_fails_twice_is_an_error_with_a_screenshot(
    lab: dict[str, Any],
) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        if (role, profile.name) == ("administrator", "laptop 150%"):
            return ViewFailed(
                "browser step 'read the page' failed (TimeoutError)", b"p"
            )
        return good_page(role)

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 1
    (error,) = [c for c in results(lab)["matrix"] if c["status"] == "error"]
    assert error["problems"] == ["browser step 'read the page' failed (TimeoutError)"]
    assert error["attempts"] == 2
    assert (only_run(lab) / error["screenshot"]).read_bytes() == b"p"


def test_a_forbidden_text_that_no_page_ever_showed_is_not_proven(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        page = good_page(role)
        return PageView(page.visible, page.visible, b"x")  # nobody shows a hidden text

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 1
    assert sorted(results(lab)["not_proven"]) == sorted(f"Hidden-{r}" for r in ROLES)
    assert "Not proven" in capsys.readouterr().out


def test_neither_the_output_nor_the_files_hold_the_address_or_a_password(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        if role == "mentor":
            return PageView("x", "x", b"shot")
        return good_page(role)

    lab["browser"] = FakeBrowser(script)
    run(lab)
    shown = capsys.readouterr()
    everything = shown.out + shown.err
    for file in only_run(lab).glob("*.json"):
        everything += file.read_text(encoding="utf-8")
    assert "secret-lab" not in everything and NEVER_SHOWN not in everything
    assert "plain http" in shown.out


def test_the_artefact_folder_must_be_set_and_outside_the_repository(
    lab: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("CHECKER_ARTEFACT_DIR", str(Path(__file__).resolve().parent))
    assert run(lab) == 2
    assert "inside the repository" in capsys.readouterr().err
    monkeypatch.delenv("CHECKER_ARTEFACT_DIR")
    assert run(lab) == 2
    assert "CHECKER_ARTEFACT_DIR" in capsys.readouterr().err
    assert lab["opened_with"] is None


def test_a_missing_account_stops_the_run_before_a_browser_opens(
    lab: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    other = tmp_path / "other.yaml"
    write_record(
        other, {"learner": {"username": "learnops-test-learner", "password": "x"}}
    )
    monkeypatch.setenv("CHECKER_TEST_ACCOUNTS_FILE", str(other))
    assert run(lab) == 2
    assert "learnops-test-mentor" in capsys.readouterr().err
    assert lab["opened_with"] is None


def test_an_invalid_expectations_file_stops_the_run(
    lab: dict[str, Any], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text("schema: nope\n", encoding="utf-8")
    assert main(["roles", "--expectations", str(bad)]) == 2
    assert "bad.yaml" in capsys.readouterr().err
    assert lab["opened_with"] is None


def test_the_expectations_option_is_required(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["roles", "--dry-run"]) == 2
    assert "expectations" in capsys.readouterr().err


def test_dry_run_says_what_it_would_do_and_opens_nothing(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(lab, "--dry-run") == 0
    out = capsys.readouterr().out
    assert out.startswith("Dry run:") and "not built yet" not in out
    assert "5 screen sizes" in out
    assert "the course FILE-COURSE" not in out  # the plan does not read the file
    assert "course named in the expectations file" in out
    assert lab["opened_with"] is None and not lab["artefacts"].exists()


def test_check_reads_the_file_and_the_record_and_opens_no_browser(
    lab: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(roles, "site_answers", lambda address: True)
    assert run(lab, "--check") == 0
    out = capsys.readouterr().out
    assert "learnops-test-learner: recorded" in out and "answers" in out
    assert lab["opened_with"] is None

    monkeypatch.setattr(roles, "site_answers", lambda address: False)
    assert run(lab, "--check") == 1
    out = capsys.readouterr().out
    assert "does not answer" in out and "secret-lab" not in out


def test_a_stored_run_can_be_deleted_by_its_id(
    lab: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    run(lab)
    run_id = only_run(lab).name
    capsys.readouterr()

    assert main(["runs", "delete", run_id, "--dry-run"]) == 0
    assert only_run(lab).exists()
    assert main(["runs", "delete", run_id, "--check"]) == 1
    assert main(["runs", "delete", run_id]) == 0
    assert not (lab["artefacts"] / "role-runs" / run_id).exists()
    assert main(["runs", "delete", run_id, "--check"]) == 0
    assert main(["runs", "delete", run_id]) == 2


@pytest.mark.parametrize(
    "bad", ["..", "../x", "roles-1", "roles-20261209T101500Z-ZZZZZZ/.."]
)
def test_only_a_run_id_is_accepted_so_nothing_else_can_be_deleted(
    lab: dict[str, Any], bad: str, capsys: pytest.CaptureFixture[str]
) -> None:
    keep = lab["artefacts"] / "role-runs" / "keep"
    keep.mkdir(parents=True)
    assert main(["runs", "delete", bad]) == 2
    assert keep.exists()
    assert "roles-" in capsys.readouterr().err


def test_the_shipped_sample_file_gives_the_runner_a_cell_for_every_size() -> None:
    sample = (
        Path(__file__).resolve().parents[1] / "expectations" / "b8-2-sample-course.yaml"
    )
    cells = load_expectations(sample).cells
    assert all((r, p.screen) in cells for r in ROLES for p in PROFILES)


def test_a_text_only_in_a_closed_menu_does_not_satisfy_must_see(
    lab: dict[str, Any],
) -> None:
    def script(role: str, profile: Profile, attempt: int) -> PageView | ViewFailed:
        page = good_page(role)
        if (role, profile.name) == ("learner", "phone"):
            # in the page text, but not visible: a person on a phone cannot see it
            return PageView("menu", page.full, b"shot")
        return page

    lab["browser"] = FakeBrowser(script)
    assert run(lab) == 1
    failed = [c for c in results(lab)["matrix"] if c["status"] == "fail"]
    assert [(c["role"], c["profile"]) for c in failed] == [("learner", "phone")]
    assert "Seen-learner" in failed[0]["problems"][0]


def test_a_wrong_lab_ca_file_is_named_in_check_and_not_called_a_silent_site(
    lab: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    empty = tmp_path / "empty.pem"
    empty.write_text("", encoding="utf-8")
    for wrong in (tmp_path / "secret-folder" / "none.pem", empty):
        monkeypatch.setenv("CHECKER_LAB_CA_FILE", str(wrong))
        assert run(lab, "--check") == 2
        shown = capsys.readouterr()
        assert "CHECKER_LAB_CA_FILE" in shown.err
        assert "does not answer" not in shown.out + shown.err
        assert "secret-folder" not in shown.err and "empty.pem" not in shown.err
