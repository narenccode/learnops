"""FR-G-02: `--run` is off by default, refuses unsafe settings and survives a failed job."""

from __future__ import annotations

import io
import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

pytest.importorskip("docker")

from grading.sandbox import service  # noqa: E402
from grading.sandbox.__main__ import main  # noqa: E402

DIGEST = "sha256:" + "a" * 64


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    listed = tmp_path / "digests.txt"
    listed.write_text(
        f"learnops-clone-helper:latest {DIGEST}\nlearnops-check-python312:latest {DIGEST}\n",
        encoding="utf-8",
    )
    return {
        "GRADING_SANDBOX_ENABLED": "true",
        "GRADING_SANDBOX_DATABASE_URL": "postgresql://u@db.example.test/d?sslmode=verify-full",
        "GRADING_SANDBOX_IMAGE_DIGESTS": str(listed),
        "GRADING_SANDBOX_CLONE_HOSTS": "git.example.test=192.0.2.7",
        "GRADING_SANDBOX_VOLUME_HELPER": "sudo -n /usr/local/sbin/learnops-workvolume",
    }


def test_good_settings_load(env: dict[str, str]) -> None:
    config = service.load(env)
    assert config.jobs.images == {"python312": DIGEST}
    assert config.docker.hosts == {"git.example.test": "192.0.2.7"}
    assert config.helper[:2] == ["sudo", "-n"]


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("GRADING_SANDBOX_ENABLED", ""),
        ("GRADING_SANDBOX_DATABASE_URL", "postgresql://u@db.example.test/d"),
        ("GRADING_SANDBOX_DATABASE_URL", "postgresql://u@db/d?sslmode=require"),
        ("GRADING_SANDBOX_DATABASE_URL", "postgresql://u@db/d?sslmode=verify-ca"),
        ("GRADING_SANDBOX_IMAGE_DIGESTS", "no-such-file"),
        ("GRADING_SANDBOX_CLONE_HOSTS", "git.example.test=not-an-address"),
        ("GRADING_SANDBOX_CLONE_HOSTS", ""),
        ("GRADING_SANDBOX_VOLUME_HELPER", ""),
        ("GRADING_SANDBOX_PIDS", "0"),
        ("GRADING_SANDBOX_REAPER_GRACE_S", "soon"),
        ("GRADING_SANDBOX_VOLUME_HELPER", 'sudo "unclosed'),
    ],
)
def test_a_missing_or_unsafe_setting_stops_the_start(
    env: dict[str, str], name: str, value: str
) -> None:
    out = io.StringIO()
    code = main(
        ["--run"],
        environ={**env, name: value},
        connect=lambda: pytest.fail("connected"),
        out=out,
    )
    assert code == 2 and name in out.getvalue()


def test_a_dry_run_connects_to_nothing(env: dict[str, str]) -> None:
    out = io.StringIO()
    code = main(
        ["--run", "--dry-run"],
        environ=env,
        connect=lambda: pytest.fail("docker"),
        database=lambda _: pytest.fail("database"),
        out=out,
    )
    assert code == 0 and "python312" in out.getvalue()
    assert "example.test" not in out.getvalue()


# A throwaway self-signed certificate for `example.test`, made for this test; its key was not kept.
CERTIFICATE = """-----BEGIN CERTIFICATE-----
MIIDDzCCAfegAwIBAgIUO3gSNOxAHq7SCLck5KGZrTJocPUwDQYJKoZIhvcNAQEL
BQAwFzEVMBMGA1UEAwwMZXhhbXBsZS50ZXN0MB4XDTI2MTIyOTE4MzE0MFoXDTM2
MTIyNjE4MzE0MFowFzEVMBMGA1UEAwwMZXhhbXBsZS50ZXN0MIIBIjANBgkqhkiG
9w0BAQEFAAOCAQ8AMIIBCgKCAQEA2U0I8Qk3euX3fW5njQgYRm41WcswSj+VSCBx
H0l2iqUYXjuqShjqdtV1FHKP4EebmlrVRPi1exw1AhyXazJOc7r2M+UFNfo9kwuV
0D8TdwWyjQ4ALTjZPBqo+m67Qm0qPeeAEJ9fUThzAXoRjvybepAXUC192jolZWa6
KHdLlfrOkBZxcTV41XqsvcoPA7jb9e3B5JWalygTqlerrxci3z4jlB2xpJwd2iye
bDcZ19EW9urOWARAu7sWJsxUf9DSJbGV251x6IzrB8T0yVT+CrP3cUbFPuUjFE8W
2p8BCfjVPgSPKlZnsgleSxgsOUqTTfxGvkN2uV5XwqcCeboMZQIDAQABo1MwUTAd
BgNVHQ4EFgQUFKHtujHPJ+UetD26pkxBmON3Z7kwHwYDVR0jBBgwFoAUFKHtujHP
J+UetD26pkxBmON3Z7kwDwYDVR0TAQH/BAUwAwEB/zANBgkqhkiG9w0BAQsFAAOC
AQEA0EJsBDRDb5VLFdkF15bjBZxj8wvl20HKh+yN4v4YZZNujU7zebV7C3j7aCE1
3pP1iH2ESiAJr6arWlJKaN1trdTBhVoyiA6qIpWFfHqynfRm6VGDYJhzeHkcyThh
I5Owt6s7ibiQtLk2hLYzmSHWoxPI2WjaiaIyATcbn/AWl2oxPJtEtP1tLkx8dwuS
i/kw0LEk7hUwJjpm6OcWsYOJ1ipxDlDrOBNwFs7XPhuLOde9i27oeJUOYpfEhuno
k4+3jLrBQcBbHX5rQpxuQIQ4ZMkKnPaJLbX1IhiUU1Qwgdu3m1L1KYG1rFPYZldF
6naiIT5HM4vFi6Nk8qoFhkm2rQ==
-----END CERTIFICATE-----
"""
BROKEN = "-----BEGIN CERTIFICATE-----\nAAAA\n-----END CERTIFICATE-----\n"
OTHER_BLOCK = "-----BEGIN ANYTHING ELSE-----\nAAAA\n-----END ANYTHING ELSE-----\n"


@pytest.mark.parametrize(
    ("content", "accepted"),
    [
        (CERTIFICATE, True),
        ("\n" + CERTIFICATE + "\n" + CERTIFICATE, True),
        ("not a certificate", False),
        (CERTIFICATE + "some other text\n", False),
        (CERTIFICATE + "some other text\n" + CERTIFICATE, False),
        ("some other text\n" + CERTIFICATE, False),
        (BROKEN, False),
        (CERTIFICATE + BROKEN, False),
        (CERTIFICATE + OTHER_BLOCK, False),
        (None, False),  # no such file
    ],
)
def test_the_git_ca_file_holds_certificates_only(
    env: dict[str, str], tmp_path: Path, content: str | None, accepted: bool
) -> None:
    file = tmp_path / "git-ca.crt"
    if content is not None:
        file.write_text(content, encoding="ascii")
    settings = {**env, "GRADING_SANDBOX_CLONE_CA_FILE": str(file)}
    if accepted:
        assert service.load(settings).docker.ca_file == str(file)
    else:
        with pytest.raises(service.SettingError, match="CLONE_CA_FILE"):
            service.load(settings)


def test_a_private_key_in_the_git_ca_file_is_refused(
    env: dict[str, str], tmp_path: Path
) -> None:
    """A real key, made here and thrown away, so no key text is in the repository."""
    key = ec.generate_private_key(ec.SECP256R1()).private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    file = tmp_path / "git-ca.crt"
    for content in (CERTIFICATE + key.decode("ascii"), key.decode("ascii")):
        file.write_text(content, encoding="ascii")
        with pytest.raises(service.SettingError, match="CLONE_CA_FILE"):
            service.load({**env, "GRADING_SANDBOX_CLONE_CA_FILE": str(file)})


class Connection:
    closed = False

    def close(self) -> None:
        self.closed = True


def _serve(monkeypatch: pytest.MonkeyPatch, outcomes: list[Any]) -> list[Connection]:
    made: list[Connection] = []
    stop = threading.Event()

    def connect() -> Connection:
        made.append(Connection())
        return made[-1]

    def one(*_: object) -> str | None:
        outcome = outcomes.pop(0)
        if not outcomes:
            stop.set()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(service, "run_once", one)
    settings = service.Settings(images={})
    service.serve(connect, None, settings, lambda: None, stop, poll_s=0)  # type: ignore[arg-type]
    return made


def test_a_failed_job_drops_the_connection_and_the_loop_goes_on(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    made = _serve(monkeypatch, [RuntimeError("docker"), "ok", None])
    assert len(made) == 2 and made[0].closed and not made[1].closed


def test_once_says_whether_the_job_failed(monkeypatch: pytest.MonkeyPatch) -> None:
    for outcome, code in ((None, 0), (RuntimeError("x"), 1)):

        def one(*_: object, result: Any = outcome) -> Any:
            if result:
                raise result

        monkeypatch.setattr(service, "run_once", one)
        got = service.serve(
            Connection,
            None,  # type: ignore[arg-type]
            service.Settings(images={}),
            lambda: None,
            threading.Event(),
            once=True,
        )
        assert got == code


def test_the_reaper_before_a_job_also_prunes_old_folders() -> None:
    pruned: list[tuple[int, bool]] = []
    empty = SimpleNamespace(list=lambda **_: [])
    volumes = SimpleNamespace(
        delete=lambda job: True,
        prune=lambda age, *, dry_run: pruned.append((age, dry_run)),
    )
    client = SimpleNamespace(containers=empty, volumes=empty)
    service.reap_with(client, 720, volumes, 2e9)  # type: ignore[arg-type]
    assert pruned == [(720, False)]


def test_a_server_cloned_by_address_needs_no_name(env: dict[str, str]) -> None:
    settings = {
        **env,
        "GRADING_SANDBOX_CLONE_HOSTS": "192.0.2.7,git.example.test=192.0.2.8",
    }
    assert service.load(settings).docker.hosts == {
        "192.0.2.7": "192.0.2.7",
        "git.example.test": "192.0.2.8",
    }


def test_the_repository_image_list_loads(env: dict[str, str]) -> None:
    listed = Path(__file__).resolve().parents[1] / "sandbox-images/digests.txt"
    config = service.load({**env, "GRADING_SANDBOX_IMAGE_DIGESTS": str(listed)})
    assert list(config.jobs.images) == ["python312"]
    assert config.docker.clone_image.startswith("sha256:")


def test_a_dry_run_works_while_jobs_are_off(env: dict[str, str]) -> None:
    out = io.StringIO()
    code = main(
        ["--run", "--dry-run"],
        environ={**env, "GRADING_SANDBOX_ENABLED": "false"},
        connect=lambda: pytest.fail("connected"),
        out=out,
    )
    assert code == 0


def test_a_check_claims_nothing_and_works_while_jobs_are_off(
    env: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(service, "serve", lambda *_, **__: pytest.fail("served"))
    monkeypatch.setattr("grading.sandbox.__main__._checks", lambda *_: 0)
    code = main(
        ["--run", "--check"],
        environ={**env, "GRADING_SANDBOX_ENABLED": "false"},
        connect=lambda: SimpleNamespace(ping=lambda: True),
        database=lambda _: SimpleNamespace(close=lambda: None),
        out=io.StringIO(),
    )
    assert code == 0


class Volumes:
    def __init__(self) -> None:
        self.pruned: list[int] = []

    def delete(self, job_id: str) -> bool:
        return True

    def prune(self, older_than_s: int, *, dry_run: bool) -> None:
        self.pruned.append(older_than_s)


@pytest.mark.parametrize("removable", [True, False])
def test_the_start_removes_what_is_left_whatever_its_age(
    monkeypatch: pytest.MonkeyPatch, removable: bool
) -> None:
    ages: list[float] = []

    def left(client: object, age: float, *_: object) -> list[str]:
        ages.append(age)
        return ["a", "b"]

    monkeypatch.setattr(service.reaper, "expired", left)
    monkeypatch.setattr(service.reaper, "remove", lambda _: removable)
    volumes = Volumes()
    assert service.clean_start(None, volumes, 0.0) is removable  # type: ignore[arg-type]
    assert ages == [-1] and volumes.pruned == [600]


@pytest.mark.parametrize(("lock", "clean", "code"), [(None, True, 2), (7, False, 1)])
def test_no_job_is_taken_beside_another_worker_or_over_leftovers(
    env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    lock: int | None,
    clean: bool,
    code: int,
) -> None:
    cleaned: list[bool] = []
    monkeypatch.setattr(service, "lock_host", lambda _: lock)
    monkeypatch.setattr(
        service, "clean_start", lambda *_: cleaned.append(True) or clean
    )
    monkeypatch.setattr(service, "serve", lambda *_, **__: pytest.fail("served"))
    got = main(
        ["--run"],
        environ=env,
        connect=lambda: SimpleNamespace(ping=lambda: True),
        out=io.StringIO(),
    )
    assert got == code and cleaned == ([] if lock is None else [True])


def test_only_one_worker_can_hold_the_host_lock(tmp_path: Path) -> None:
    pytest.importorskip("fcntl")  # Linux only; runs in CI
    path = str(tmp_path / "worker.lock")
    assert service.lock_host(path) is not None
    assert service.lock_host(path) is None
