"""The fixed test-account script (FR-C-06, PRD C2.5, OPS-05; design §6.3), against a fake site."""

import os
import stat
from pathlib import Path

import pytest

from checker import accounts
from checker.accounts import ACCOUNTS, Account

ADDRESS = "http://moodle.lab.invalid"


class FakeSite:
    def __init__(self) -> None:
        self.users: dict[
            str, tuple[int, str, str]
        ] = {}  # name -> id, password, full name
        self.created: list[str] = []
        self.deleted: list[str] = []
        self.fail_on_create: Exception | None = None
        self.fail_on_admin: BaseException | None = None
        self.admin_requests = 0
        self._next_id = 100

    def sign_in(self, username: str, password: str) -> int | None:
        user = self.users.get(username)
        return user[0] if user and user[1] == password else None

    def require_admin(self) -> None:
        self.admin_requests += 1
        if self.fail_on_admin:
            raise self.fail_on_admin

    def create_user(self, account: Account, password: str) -> bool:
        if self.fail_on_create:
            raise self.fail_on_create
        if account.username in self.users:
            return False
        self._next_id += 1
        self.users[account.username] = (self._next_id, password, account.full_name)
        self.created.append(account.username)
        return True

    def delete_user(self, user_id: int, full_name: str) -> None:
        name = next(n for n, u in self.users.items() if u[0] == user_id)
        assert self.users[name][2] == full_name
        del self.users[name]
        self.deleted.append(name)

    def close(self) -> None:
        pass


@pytest.fixture
def site(monkeypatch: pytest.MonkeyPatch) -> FakeSite:
    fake = FakeSite()
    monkeypatch.setattr(accounts, "open_site", lambda address: fake)
    return fake


@pytest.fixture
def record(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "accounts.yaml"
    monkeypatch.setenv("CHECKER_MOODLE53_URL", ADDRESS)
    monkeypatch.setenv("CHECKER_TEST_ACCOUNTS_FILE", str(path))
    return path


def passwords(record: Path) -> list[str]:
    return [entry["password"] for entry in accounts.read_record(record).values()]


def test_the_three_roles_that_need_an_account() -> None:
    assert [a.role for a in ACCOUNTS] == ["learner", "mentor", "non_member"]
    assert all(a.username.startswith("learnops-test-") for a in ACCOUNTS)
    assert all(a.email.endswith("@example.invalid") for a in ACCOUNTS)


def test_dry_run_touches_nothing(
    site: FakeSite, record: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert accounts.main(["--dry-run"]) == 0
    out = capsys.readouterr().out
    assert all(a.username in out for a in ACCOUNTS)
    assert not record.exists() and not site.created


def test_create_records_the_accounts_in_a_private_file(
    site: FakeSite, record: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert accounts.main([]) == 0
    assert site.created == [a.username for a in ACCOUNTS]
    if os.name == "posix":  # Windows has no such mode bits (README, 'Test accounts').
        assert stat.S_IMODE(record.stat().st_mode) == 0o600
    out = capsys.readouterr()
    assert not any(secret in out.out + out.err for secret in passwords(record))
    assert len(set(passwords(record))) == 3


def test_a_second_run_creates_nothing(site: FakeSite, record: Path) -> None:
    accounts.main([])
    before = record.read_text()
    assert accounts.main([]) == 0
    assert len(site.created) == 3
    assert record.read_text() == before


def test_an_account_the_script_did_not_make_is_never_taken_over(
    site: FakeSite, record: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site.users[ACCOUNTS[0].username] = (7, "someone-elses", "Someone Else")
    assert accounts.main([]) == 2
    assert "not made by this script" in capsys.readouterr().err
    assert not record.exists()
    assert site.users[ACCOUNTS[0].username][1] == "someone-elses"


def test_a_crash_keeps_the_record_and_hides_the_address(
    site: FakeSite, record: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    site.fail_on_create = RuntimeError(f"timeout at {ADDRESS}/user/editadvanced.php")
    assert accounts.main([]) == 2
    err = capsys.readouterr().err
    assert "RuntimeError" in err and "lab.invalid" not in err
    # Written before the site was asked, so a half-made account can still be removed.
    assert list(accounts.read_record(record)) == ["learner"]


@pytest.mark.parametrize("failure", [RuntimeError("timeout"), KeyboardInterrupt()])
def test_a_failed_administrator_sign_in_records_nothing(
    site: FakeSite, record: Path, failure: BaseException
) -> None:
    site.fail_on_admin = failure
    assert accounts.main([]) == 2
    assert not record.exists() and not site.created
    assert accounts.main(["--remove", "--check"]) == 0


def test_no_administrator_is_asked_for_when_nothing_is_to_be_made(
    site: FakeSite, record: Path
) -> None:
    accounts.main([])
    site.admin_requests = 0
    assert accounts.main([]) == 0
    assert site.admin_requests == 0


def test_check_is_read_only(site: FakeSite, record: Path) -> None:
    assert accounts.main(["--check"]) == 1
    assert not record.exists()
    accounts.main([])
    assert accounts.main(["--check"]) == 0
    del site.users[ACCOUNTS[2].username]
    assert accounts.main(["--check"]) == 1
    assert len(site.created) == 3


def test_remove_deletes_only_what_it_made(site: FakeSite, record: Path) -> None:
    site.users["a-real-person"] = (7, "x", "A Person")
    accounts.main([])
    assert accounts.main(["--remove", "--check"]) == 1
    assert accounts.main(["--remove"]) == 0
    assert site.deleted == [a.username for a in ACCOUNTS]
    assert list(site.users) == ["a-real-person"]
    assert not record.exists()
    assert accounts.main(["--remove", "--check"]) == 0


def test_remove_leaves_an_account_whose_password_no_longer_works(
    site: FakeSite, record: Path
) -> None:
    accounts.main([])
    name = ACCOUNTS[1].username
    site.users[name] = (site.users[name][0], "changed", site.users[name][2])
    assert accounts.main(["--remove"]) == 1
    assert name in site.users
    assert list(accounts.read_record(record)) == ["mentor"]


def test_remove_dry_run_changes_nothing(site: FakeSite, record: Path) -> None:
    accounts.main([])
    assert accounts.main(["--remove", "--dry-run"]) == 0
    assert not site.deleted and record.exists()


@pytest.mark.parametrize(
    "address", ["", "moodle.lab.invalid", "http://admin:pw@moodle.lab.invalid"]
)
def test_a_bad_or_missing_address_is_refused_without_being_shown(
    site: FakeSite,
    record: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    address: str,
) -> None:
    monkeypatch.setenv("CHECKER_MOODLE53_URL", address)
    assert accounts.main([]) == 2
    err = capsys.readouterr().err
    assert "CHECKER_MOODLE53_URL" in err and "lab.invalid" not in err


def test_the_record_may_not_be_inside_the_repository(
    site: FakeSite, record: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    inside = Path(accounts.__file__).resolve().parent / "accounts.yaml"
    monkeypatch.setenv("CHECKER_TEST_ACCOUNTS_FILE", str(inside))
    assert accounts.main([]) == 2
    assert not inside.exists() and not site.created


def test_dry_run_and_check_together_are_refused(site: FakeSite, record: Path) -> None:
    assert accounts.main(["--dry-run", "--check"]) == 2


def test_config_can_switch_a_mode_on(
    site: FakeSite, record: Path, tmp_path: Path
) -> None:
    config = tmp_path / "c.yaml"
    config.write_text("dry-run: true\n")
    assert accounts.main(["--config", str(config)]) == 0
    assert not site.created
