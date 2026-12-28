"""The sandbox clone helper (FR-G-02; grading design 9.2.2 step 3).

Only fictional repositories, built here and served on 127.0.0.1 with a throwaway certificate.
Nothing from a cloned repository is ever run.
"""

from __future__ import annotations

import datetime
import ipaddress
import json
import ssl
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from dulwich import porcelain
from dulwich.repo import Repo
from dulwich.server import DictBackend
from dulwich.web import make_wsgi_chain

from grading.sandbox import clone_helper
from grading.sandbox.clone_helper import CloneLimits, check_url, clone_repository

IDENTITY = b"Test Student <student@example.test>"
LIMITS = CloneLimits(timeout_s=60, max_bytes=5 * 1024 * 1024)

WsgiApp = Callable[[dict[str, Any], Callable[..., Any]], Any]


@dataclass
class Server:
    host: str
    ca_file: Path
    head: str
    app: list[WsgiApp]

    def url(self, path: str = "/repo.git") -> str:
        return f"https://{self.host}{path}"


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass


def _certificate(folder: Path) -> tuple[Path, Path]:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "clone test")])
    now = datetime.datetime.now(datetime.UTC)
    day = datetime.timedelta(days=1)
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - day)
        .not_valid_after(now + day)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    cert_file = folder / "cert.pem"
    key_file = folder / "key.pem"
    cert_file.write_bytes(certificate.public_bytes(serialization.Encoding.PEM))
    key_file.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    return cert_file, key_file


def _commit(repo: Path, name: str, content: bytes) -> str:
    (repo / name).write_bytes(content)
    porcelain.add(repo, paths=[str(repo / name)])
    return porcelain.commit(
        repo, b"add " + name.encode(), author=IDENTITY, committer=IDENTITY
    ).decode()


@pytest.fixture
def server(tmp_path: Path) -> Iterator[Server]:
    source = tmp_path / "source"
    porcelain.init(source)
    _commit(source, "first.txt", b"first\n")
    head = _commit(source, "README.md", b"# Fictional project\n")

    cert_file, key_file = _certificate(tmp_path)
    repo = Repo(str(source))
    git_app: WsgiApp = make_wsgi_chain(DictBackend({"/repo.git": repo}))
    current = [git_app]
    httpd = make_server(
        "127.0.0.1",
        0,
        lambda env, start: current[0](env, start),
        handler_class=_QuietHandler,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert_file, key_file)
    httpd.socket = context.wrap_socket(httpd.socket, server_side=True)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield Server(f"127.0.0.1:{httpd.server_port}", cert_file, head, current)
    finally:
        httpd.shutdown()
        httpd.server_close()
        repo.close()


def _clone(
    server: Server, target: Path, limits: CloneLimits = LIMITS, path: str = "/repo.git"
) -> clone_helper.CloneResult:
    return clone_repository(
        server.url(path),
        target,
        allowed_hosts=[server.host],
        limits=limits,
        ca_file=server.ca_file,
    )


def test_clones_only_the_latest_commit(server: Server, tmp_path: Path) -> None:
    target = tmp_path / "work"

    result = _clone(server, target)

    assert (result.ok, result.reason, result.commit) == (True, None, server.head)
    assert (target / "README.md").read_bytes() == b"# Fictional project\n"
    with Repo(str(target)) as cloned:
        assert len(cloned.get_shallow()) == 1


@pytest.mark.parametrize(
    "url",
    [
        "http://git.example.test/a.git",
        "ssh://git.example.test/a.git",
        "git://git.example.test/a.git",
        "file:///etc",
        "git@git.example.test:a.git",
        "/srv/repo",
        "https://user@git.example.test/a.git",
        "https://user:pw@git.example.test/a.git",
        "https://git.example.test/a.git?x=1",
        "https://git.example.test/a b.git",
        "https://git.example.test\\@evil.example.test/a.git",
        "https://git.example.test:notaport/a.git",
        "https:///a.git",
    ],
)
def test_refuses_urls_that_are_not_plain_https(url: str) -> None:
    assert check_url(url, ["git.example.test"]) == "url_not_allowed"


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example.test/a.git",
        "https://git.example.test.evil.example.test/a.git",
        "https://git.example.test:8443/a.git",
    ],
)
def test_refuses_hosts_that_are_not_listed(url: str) -> None:
    assert check_url(url, ["git.example.test"]) == "host_not_allowed"


@pytest.mark.parametrize(
    "url", ["https://git.example.test/a.git", "https://GIT.example.test:443/a.git"]
)
def test_accepts_a_listed_host(url: str) -> None:
    assert check_url(url, ["git.example.test"]) is None


def test_a_refused_url_creates_nothing(server: Server, tmp_path: Path) -> None:
    target = tmp_path / "work"

    result = clone_repository(
        server.url(), target, allowed_hosts=["git.example.test"], limits=LIMITS
    )

    assert (result.ok, result.reason) == (False, "host_not_allowed")
    assert not target.exists()


@pytest.mark.parametrize(
    "location", ["http://127.0.0.1:1", "https://evil.example.test"]
)
def test_does_not_follow_redirects(
    server: Server, tmp_path: Path, location: str
) -> None:
    def redirect(env: dict[str, Any], start: Callable[..., Any]) -> list[bytes]:
        start(
            "302 Found",
            [("Location", location + env["PATH_INFO"] + "?" + env["QUERY_STRING"])],
        )
        return [b""]

    server.app[0] = redirect

    result = _clone(server, tmp_path / "work")

    assert (result.ok, result.reason) == (False, "clone_failed")
    assert not (tmp_path / "work").exists()


def test_an_unknown_certificate_is_refused(server: Server, tmp_path: Path) -> None:
    result = clone_repository(
        server.url(), tmp_path / "work", allowed_hosts=[server.host], limits=LIMITS
    )

    assert (result.ok, result.reason) == (False, "clone_failed")


def test_a_missing_repository_fails(server: Server, tmp_path: Path) -> None:
    result = _clone(server, tmp_path / "work", path="/nothing.git")

    assert (result.ok, result.reason) == (False, "clone_failed")
    assert not (tmp_path / "work").exists()


def test_a_slow_server_is_stopped(server: Server, tmp_path: Path) -> None:
    def slow(env: dict[str, Any], start: Callable[..., Any]) -> list[bytes]:
        time.sleep(5)
        start("404 Not Found", [])
        return [b""]

    server.app[0] = slow

    result = _clone(server, tmp_path / "work", CloneLimits(timeout_s=1, max_bytes=1024))

    assert (result.ok, result.reason) == (False, "clone_timeout")
    assert not (tmp_path / "work").exists()


def test_an_oversized_repository_is_refused_and_removed(
    server: Server, tmp_path: Path
) -> None:
    result = _clone(server, tmp_path / "work", CloneLimits(timeout_s=60, max_bytes=100))

    assert (result.ok, result.reason) == (False, "repo_too_large")
    assert not (tmp_path / "work").exists()


def test_an_existing_target_is_left_alone(server: Server, tmp_path: Path) -> None:
    target = tmp_path / "work"
    target.mkdir()
    (target / "keep.txt").write_text("keep")

    result = _clone(server, target)

    assert (result.ok, result.reason) == (False, "clone_failed")
    assert (target / "keep.txt").read_text() == "keep"


def test_user_git_config_cannot_redirect_the_clone(
    server: Server, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text(
        f'[url "https://evil.example.test/"]\n\tinsteadOf = https://{server.host}/\n'
    )
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:1")

    assert _clone(server, tmp_path / "work").ok


def test_the_command_prints_one_json_result(
    server: Server, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = clone_helper.main(
        [
            server.url(),
            str(tmp_path / "work"),
            "--allow-host",
            server.host,
            "--ca-file",
            str(server.ca_file),
            "--timeout-s",
            "60",
            "--max-mb",
            "5",
        ]
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "ok": True,
        "reason": None,
        "commit": server.head,
    }


def test_the_command_exits_1_on_a_refused_url(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = clone_helper.main(
        [
            "http://git.example.test/a.git",
            str(tmp_path / "work"),
            "--allow-host",
            "git.example.test",
        ]
    )

    assert code == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "url_not_allowed"


def _command(server: Server, target: Path, *extra: str) -> list[str]:
    return [server.url(), str(target), "--allow-host", server.host, *extra]


@pytest.mark.parametrize("mode", ["--dry-run", "--check"])
def test_dry_run_and_check_create_nothing(
    server: Server, tmp_path: Path, capsys: pytest.CaptureFixture[str], mode: str
) -> None:
    target = tmp_path / "work"

    code = clone_helper.main(
        _command(server, target, mode, "--ca-file", str(server.ca_file))
    )

    assert code == 0
    assert json.loads(capsys.readouterr().out) == {
        "ok": True,
        "reason": None,
        "commit": None,
    }
    assert not target.exists()


def test_dry_run_does_not_contact_the_server(server: Server, tmp_path: Path) -> None:
    asked: list[str] = []

    def record(env: dict[str, Any], start: Callable[..., Any]) -> list[bytes]:
        asked.append(env["PATH_INFO"])
        start("404 Not Found", [])
        return [b""]

    server.app[0] = record

    assert clone_helper.main(_command(server, tmp_path / "work", "--dry-run")) == 0
    assert asked == []


def test_dry_run_refuses_what_a_clone_would_refuse(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = clone_helper.main(
        [
            "http://git.example.test/a.git",
            str(tmp_path / "work"),
            "--allow-host",
            "git.example.test",
            "--dry-run",
        ]
    )

    assert code == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "url_not_allowed"


@pytest.mark.parametrize("path", ["/nothing.git", "/repo.git"])
def test_check_fails_when_the_repository_cannot_be_reached_safely(
    server: Server, tmp_path: Path, path: str
) -> None:
    # A missing repository, and a certificate that is not trusted (no --ca-file).
    ca_file = server.ca_file if path == "/nothing.git" else None

    result = clone_helper.check_clone(
        server.url(path),
        tmp_path / "work",
        allowed_hosts=[server.host],
        limits=LIMITS,
        ca_file=ca_file,
    )

    assert (result.ok, result.reason) == (False, "clone_failed")


@pytest.mark.parametrize(
    "timeout_s", [float("nan"), float("inf"), float("-inf"), 0, -1]
)
def test_limits_that_would_switch_the_time_cap_off_are_refused(
    timeout_s: float,
) -> None:
    with pytest.raises(ValueError, match="time limit"):
        CloneLimits(timeout_s=timeout_s)


@pytest.mark.parametrize("max_bytes", [0, -1])
def test_a_size_limit_that_is_not_positive_is_refused(max_bytes: int) -> None:
    with pytest.raises(ValueError, match="size limit"):
        CloneLimits(max_bytes=max_bytes)


@pytest.mark.parametrize(
    "option",
    [
        "--timeout-s=nan",
        "--timeout-s=inf",
        "--timeout-s=-inf",
        "--timeout-s=0",
        "--timeout-s=-1",
        "--max-mb=0",
    ],
)
def test_the_command_refuses_invalid_limits_before_starting_a_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, option: str
) -> None:
    def no_process(*args: object) -> None:
        raise AssertionError("a child process was started")

    monkeypatch.setattr(clone_helper.multiprocessing, "get_context", no_process)
    target = tmp_path / "work"

    with pytest.raises(SystemExit) as stopped:
        clone_helper.main(
            [
                "https://git.example.test/a.git",
                str(target),
                "--allow-host",
                "git.example.test",
                option,
            ]
        )

    assert stopped.value.code == 2
    assert not target.exists()


def _config(tmp_path: Path, text: str) -> str:
    path = tmp_path / "clone.yaml"
    path.write_text(text, encoding="utf-8")
    return str(path)


def test_the_config_file_supplies_the_options(
    server: Server, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(
        tmp_path,
        f'allow-host: "git.example.test, {server.host}"\n'
        f"ca-file: '{server.ca_file.as_posix()}'\n"
        'timeout-s: "60"\nmax-mb: "5"\n',
    )

    code = clone_helper.main([server.url(), str(tmp_path / "work"), "--config", config])

    assert code == 0
    assert json.loads(capsys.readouterr().out)["commit"] == server.head


def test_the_command_line_wins_over_the_config_file(
    server: Server, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    config = _config(tmp_path, f'allow-host: "{server.host}"\ndry-run: true\n')

    code = clone_helper.main(
        [
            server.url(),
            str(tmp_path / "work"),
            "--config",
            config,
            "--allow-host",
            "other.test",
        ]
    )

    assert code == 1
    assert json.loads(capsys.readouterr().out)["reason"] == "host_not_allowed"
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize(
    "text",
    [
        "unknown: x",
        'allow-host: "a.test"\ntimeout-s: 60',
        'allow-host: "a.test"\ntimeout-s: "soon"',
        'allow-host: "a.test"\ntimeout-s: "nan"',
        'allow-host: "a.test"\ndry-run: true\ncheck: true',
        'allow-host: " , "',
    ],
)
def test_a_wrong_config_file_is_an_error(tmp_path: Path, text: str) -> None:
    argv = [
        "https://a.test/a.git",
        str(tmp_path / "work"),
        "--config",
        _config(tmp_path, text),
    ]

    with pytest.raises(SystemExit) as stopped:
        clone_helper.main(argv)

    assert stopped.value.code == 2
    assert not (tmp_path / "work").exists()


@pytest.mark.parametrize(
    ("in_file", "flags", "mode"),
    [
        ("dry-run", ["--check"], "check"),
        ("check", ["--dry-run"], "dry-run"),
        ("dry-run", ["--no-dry-run"], "clone"),
        ("check", ["--no-check"], "clone"),
        ("dry-run", [], "dry-run"),
        ("check", [], "check"),
    ],
)
def test_the_command_line_decides_the_mode_over_the_config_file(
    server: Server,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    in_file: str,
    flags: list[str],
    mode: str,
) -> None:
    ran: list[str] = []

    def record(name: str) -> Callable[..., clone_helper.CloneResult]:
        def run(*args: object, **kwargs: object) -> clone_helper.CloneResult:
            ran.append(name)
            return clone_helper.CloneResult(True)

        return run

    monkeypatch.setattr(clone_helper, "plan_clone", record("dry-run"))
    monkeypatch.setattr(clone_helper, "check_clone", record("check"))
    monkeypatch.setattr(clone_helper, "clone_repository", record("clone"))
    config = _config(tmp_path, f'allow-host: "{server.host}"\n{in_file}: true\n')

    code = clone_helper.main(
        [server.url(), str(tmp_path / "work"), "--config", config, *flags]
    )

    assert code == 0
    assert ran == [mode]


def test_clones_where_the_user_has_no_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The container's user has no passwd entry and no USER variable."""
    from dulwich import repo

    for name in ("USER", "LOGNAME", "LNAME", "USERNAME"):
        monkeypatch.delenv(name, raising=False)
    try:
        import pwd
    except ImportError:  # Windows has no passwd database
        pass
    else:

        def unknown(_: int) -> None:
            raise KeyError

        monkeypatch.setattr(pwd, "getpwuid", unknown)
    sent: list[object] = []

    class Cloned:
        def __enter__(self) -> "Cloned":
            return self

        def __exit__(self, *_: object) -> None: ...

        def head(self) -> bytes:
            return b"abc"

    def clone(*_: object, **__: object) -> Cloned:
        repo._get_default_identity()  # what writing the log entry asks for
        return Cloned()

    monkeypatch.setattr(clone_helper.porcelain, "clone", clone)
    pipe = SimpleNamespace(send=sent.append)
    clone_helper._clone_child("https://x.test/a", str(tmp_path / "r"), None, pipe)  # type: ignore[arg-type]
    assert sent == ["abc"]
