"""Trust for the lab's own certificate authority (the lab answers on https with a private CA).

`CHECKER_LAB_CA_FILE` names the CA file the guide gave out; it stays outside the repository and
is never printed. Python checks the lab's certificate against that file only. Chromium cannot
read a CA file from a flag, so it is told to ignore certificate errors for one public key (its
SPKI hash): the key of the certificate the lab sent, which Python has first checked against the
CA file, and the CA's own key in case a chain carries it. A server normally does not send the CA,
so the CA's key alone would not be enough. With no file set, nothing changes.
"""

import base64
import hashlib
import os
import socket
import ssl
from pathlib import Path
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.hazmat.primitives import serialization

from . import messages
from .errors import UsageError

CA_VARIABLE = "CHECKER_LAB_CA_FILE"


def ca_file() -> Path | None:
    value = os.environ.get(CA_VARIABLE, "")
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_file():
        raise UsageError(messages.TLS_NO_FILE.format(name=CA_VARIABLE))
    return path


def _authorities(path: Path) -> list[x509.Certificate]:
    try:
        found = x509.load_pem_x509_certificates(path.read_bytes())
    except (OSError, ValueError):
        found = []
    if not found:
        raise UsageError(messages.TLS_BAD_FILE.format(name=CA_VARIABLE))
    return found


def ssl_context() -> ssl.SSLContext:
    path = ca_file()
    if path is None:
        return ssl.create_default_context()
    _authorities(path)  # refuse a file that holds no certificate
    return ssl.create_default_context(cafile=str(path))


def _key_hash(certificate: x509.Certificate) -> str:
    key = certificate.public_key().public_bytes(
        serialization.Encoding.DER,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return base64.b64encode(hashlib.sha256(key).digest()).decode("ascii")


def _server_key_hash(address: str) -> list[str]:
    """The hash of the key of the certificate the lab sends, if it is vouched for by the CA file."""
    parts = urlsplit(address)
    host = parts.hostname
    if not host:
        return []
    # A plain http address is redirected to https on the standard port.
    port = parts.port if parts.scheme == "https" and parts.port else 443
    try:
        with socket.create_connection((host, port), timeout=10) as raw:
            with ssl_context().wrap_socket(raw, server_hostname=host) as tls:
                der = tls.getpeercert(binary_form=True)
    except (OSError, ssl.SSLError):
        return []
    return [_key_hash(x509.load_der_x509_certificate(der))] if der else []


def chromium_args(address: str = "") -> list[str]:
    path = ca_file()
    if path is None:
        return []
    hashes = [_key_hash(certificate) for certificate in _authorities(path)]
    if address:
        hashes += _server_key_hash(address)
    return ["--ignore-certificate-errors-spki-list=" + ",".join(hashes)]
