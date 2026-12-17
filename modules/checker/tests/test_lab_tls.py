"""Trust for the lab's certificate authority (CHECKER_LAB_CA_FILE), with a CA made for the test."""

import datetime
import ipaddress
import ssl
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest
from checker import lab_tls
from checker.errors import UsageError
from checker.roles import site_answers
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID


def _name(text: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])


def _sign(builder: x509.CertificateBuilder, key: Any) -> x509.Certificate:
    return builder.sign(key, hashes.SHA256())


@pytest.fixture(scope="module")
def pki(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Path]:
    folder = tmp_path_factory.mktemp("pki")
    now = datetime.datetime.now(datetime.UTC)
    ca_key, leaf_key = (
        ec.generate_private_key(ec.SECP256R1()),
        ec.generate_private_key(ec.SECP256R1()),
    )
    ca = _sign(
        x509.CertificateBuilder()
        .subject_name(_name("Test lab CA"))
        .issuer_name(_name("Test lab CA"))
        .public_key(ca_key.public_key())
        .serial_number(1)
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True),
        ca_key,
    )
    leaf = _sign(
        x509.CertificateBuilder()
        .subject_name(_name("127.0.0.1"))
        .issuer_name(ca.subject)
        .public_key(leaf_key.public_key())
        .serial_number(2)
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=2))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        ),
        ca_key,
    )
    pem = serialization.Encoding.PEM
    files = {
        "ca": folder / "ca.pem",
        "chain": folder / "chain.pem",
        "key": folder / "key.pem",
        "other": folder / "other.pem",
    }
    files["ca"].write_bytes(ca.public_bytes(pem))
    files["chain"].write_bytes(leaf.public_bytes(pem))
    files["key"].write_bytes(
        leaf_key.private_bytes(
            pem,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    other_key = ec.generate_private_key(ec.SECP256R1())
    other = _sign(
        x509.CertificateBuilder()
        .subject_name(_name("Another CA"))
        .issuer_name(_name("Another CA"))
        .public_key(other_key.public_key())
        .serial_number(3)
        .not_valid_before(now)
        .not_valid_after(now + datetime.timedelta(days=2)),
        other_key,
    )
    files["other"].write_bytes(other.public_bytes(pem))
    return files


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args: Any) -> None:
        pass

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(b"<p>hello</p>")


@pytest.fixture
def lab(pki: dict[str, Path]) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(pki["chain"], pki["key"])
    server.socket = context.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"https://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_without_a_ca_file_nothing_changes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(lab_tls.CA_VARIABLE, raising=False)
    assert lab_tls.ca_file() is None
    assert lab_tls.chromium_args() == []


def test_python_trusts_the_lab_ca_and_only_when_it_is_given(
    lab: str, pki: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(lab_tls.CA_VARIABLE, raising=False)
    assert site_answers(lab) is False
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(pki["ca"]))
    assert site_answers(lab) is True
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(pki["other"]))
    assert site_answers(lab) is False


def test_a_missing_or_empty_file_is_refused_without_its_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = tmp_path / "secret-folder" / "none.pem"
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(missing))
    with pytest.raises(UsageError) as caught:
        lab_tls.ssl_context()
    assert "secret-folder" not in str(caught.value)
    empty = tmp_path / "empty.pem"
    empty.write_text("not a certificate", encoding="utf-8")
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(empty))
    for call in (lab_tls.ssl_context, lab_tls.chromium_args):
        with pytest.raises(UsageError) as bad:
            call()
        assert str(tmp_path) not in str(bad.value)


def test_chromium_is_told_the_key_hash_of_the_ca_and_of_the_checked_server(
    lab: str, pki: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(pki["ca"]))
    (flag,) = lab_tls.chromium_args()
    assert flag.startswith("--ignore-certificate-errors-spki-list=")
    assert len(flag.split("=", 1)[1]) == 44  # the CA's hash: one SHA-256 in base64
    (flag,) = lab_tls.chromium_args(lab)
    assert len(flag.split("=", 1)[1].split(",")) == 2  # and the server's


def test_a_server_the_ca_does_not_vouch_for_gets_no_pin(
    lab: str, pki: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(pki["other"]))
    (flag,) = lab_tls.chromium_args(lab)
    assert len(flag.split("=", 1)[1].split(",")) == 1


def test_a_browser_error_shows_chromiums_code_and_not_the_address() -> None:
    from checker.moodle_browser import error_kind

    error = RuntimeError(
        "Page.goto: net::ERR_CERT_AUTHORITY_INVALID at https://lab.invalid/x"
    )
    assert error_kind(error) == "RuntimeError, ERR_CERT_AUTHORITY_INVALID"
    assert error_kind(ValueError("no code in https://lab.invalid")) == "ValueError"


def _browse(address: str) -> str:
    pytest.importorskip("playwright.sync_api")
    from checker.moodle_browser import BrowserSite

    site = BrowserSite(address, headed=False, sign_in_admin=lambda page: None)
    try:
        try:
            browser = site._launch(headless=True)
        except UsageError as error:
            pytest.skip(str(error))
        try:
            page = browser.new_context().new_page()
            page.goto(address, timeout=10_000)
            return str(page.inner_text("body"))
        finally:
            browser.close()
    finally:
        site.close()


def test_chromium_opens_the_lab_with_the_ca_and_refuses_it_without(
    lab: str, pki: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(lab_tls.CA_VARIABLE, str(pki["ca"]))
    assert _browse(lab) == "hello"
    monkeypatch.delenv(lab_tls.CA_VARIABLE)
    with pytest.raises(Exception, match="ERR_CERT"):
        _browse(lab)
