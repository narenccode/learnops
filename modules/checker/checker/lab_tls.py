"""Trust for the lab's own certificate authority (the lab answers on https with a private CA).

`CHECKER_LAB_CA_FILE` names the CA file the guide gave out; it stays outside the repository and
is never printed. Python checks the lab's certificate against that file only. Chromium cannot
read a CA file from a flag, so it is told to accept certificate chains that contain that CA's
public key (its SPKI hash). With no file set, nothing changes: the system's trust is used.
"""

import base64
import hashlib
import os
import ssl
from pathlib import Path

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


def chromium_args() -> list[str]:
    path = ca_file()
    if path is None:
        return []
    hashes = []
    for certificate in _authorities(path):
        key = certificate.public_key().public_bytes(
            serialization.Encoding.DER,
            serialization.PublicFormat.SubjectPublicKeyInfo,
        )
        hashes.append(base64.b64encode(hashlib.sha256(key).digest()).decode("ascii"))
    return ["--ignore-certificate-errors-spki-list=" + ",".join(hashes)]
