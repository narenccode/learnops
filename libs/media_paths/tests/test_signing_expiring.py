"""The expiring signers of PRD B6.4: `hmac` and `s3` (FR-X-11). Keys are made at run time."""

import secrets
from urllib.parse import parse_qs, urlsplit

import pytest

from media_paths.signing import (
    HmacSigner,
    MediaSigningConfigError,
    S3Signer,
    create_media_signer,
)

KEY = secrets.token_hex(32)
S3_KEY = secrets.token_hex(16)
BASE = "https://media.lab.invalid/media"
PATH = "courses/python/01-basics/01-intro/720p.mp4"
NOW = 1_000_000.0


def signer(key: str = KEY, now: float = NOW) -> HmacSigner:
    return HmacSigner(BASE, key, clock=lambda: now)


def parts(url: str) -> tuple[int, str]:
    query = parse_qs(urlsplit(url).query)
    return int(query["expires"][0]), query["signature"][0]


def test_hmac_address_carries_an_expiry_and_a_signature() -> None:
    url = signer().sign(PATH, ttl_seconds=600)

    assert url.split("?")[0] == f"{BASE}/{PATH}"
    expires, signature = parts(url)
    assert expires == NOW + 600
    assert signer().verify(PATH, str(expires), signature)
    assert KEY not in url


@pytest.mark.parametrize(
    ("path", "later", "shift", "key"),
    [
        (PATH, 601, 0, KEY),  # expired
        ("courses/python/01-basics/02-next/720p.mp4", 0, 0, KEY),
        (PATH, 0, 3600, KEY),  # expiry pushed back
        (PATH, 0, 0, secrets.token_hex(32)),  # another key
    ],
)
def test_hmac_refuses_an_expired_or_altered_address(
    path: str, later: int, shift: int, key: str
) -> None:
    expires, signature = parts(signer().sign(PATH, ttl_seconds=600))

    check = signer(key, now=NOW + later)
    assert not check.verify(path, str(expires + shift), signature)


@pytest.mark.parametrize(
    ("expires", "signature"),
    [("", ""), ("soon", "abc"), ("-1", "abc"), ("9" * 5000, "abc"), ("9999999", "é")],
)
def test_hmac_verify_answers_false_for_junk(expires: str, signature: str) -> None:
    assert not signer().verify(PATH, expires, signature)


def test_hmac_verify_answers_false_for_an_unsafe_path() -> None:
    expires, signature = parts(signer().sign(PATH))

    assert not signer().verify("../" + PATH, str(expires), signature)


def hmac_env(**changes: str) -> dict[str, str]:
    env = {"MEDIA_SIGNING": "hmac", "MEDIA_BASE_URL": BASE}
    env["MEDIA_SIGNING_SECRET"] = KEY
    return {**env, **changes}


def test_hmac_parameter_names_are_configuration() -> None:
    made = create_media_signer(
        hmac_env(MEDIA_SIGNING_EXPIRES_PARAM="e", MEDIA_SIGNING_SIGNATURE_PARAM="s")
    )

    assert set(parse_qs(urlsplit(made.sign(PATH)).query)) == {"e", "s"}


@pytest.mark.parametrize(
    "changes",
    [
        {"MEDIA_SIGNING_SECRET": ""},
        {"MEDIA_SIGNING_SECRET": "CHANGE_ME"},
        {"MEDIA_SIGNING_SECRET": KEY[:31]},
        {"MEDIA_SIGNING_EXPIRES_PARAM": "a&b"},
        {"MEDIA_SIGNING_EXPIRES_PARAM": "signature"},
        {"MEDIA_BASE_URL": ""},
    ],
)
def test_hmac_configuration_errors_never_show_the_key(
    changes: dict[str, str],
) -> None:
    with pytest.raises(MediaSigningConfigError) as error:
        create_media_signer(hmac_env(**changes))

    assert KEY[:31] not in str(error.value)


def s3_env(**changes: str) -> dict[str, str]:
    env = {"MEDIA_SIGNING": "s3", "MEDIA_STORAGE": "s3"}
    env["MEDIA_S3_ENDPOINT"] = "https://s3.lab.invalid"
    env["MEDIA_S3_BUCKET"] = "made-up-bucket"
    env["MEDIA_S3_ACCESS_KEY"] = "made-up-id"
    env["MEDIA_S3_SECRET_KEY"] = S3_KEY
    return {**env, **changes}


def test_s3_address_is_pre_signed_by_the_store() -> None:
    made = create_media_signer(s3_env())

    assert isinstance(made, S3Signer)
    url = made.sign(PATH, ttl_seconds=600)  # boto3 signs locally, with no request
    assert url.split("?")[0] == f"https://s3.lab.invalid/made-up-bucket/{PATH}"
    assert parse_qs(urlsplit(url).query)["X-Amz-Expires"] == ["600"]
    assert S3_KEY not in url


@pytest.mark.parametrize(
    ("path", "ttl"), [("../x.mp4", 600), (PATH, 0), (PATH, 7 * 86400 + 1)]
)
def test_s3_refuses_an_unsafe_path_or_lifetime(path: str, ttl: int) -> None:
    with pytest.raises(ValueError):
        create_media_signer(s3_env()).sign(path, ttl)


@pytest.mark.parametrize(
    "changes", [{"MEDIA_STORAGE": "local"}, {"MEDIA_S3_BUCKET": ""}]
)
def test_s3_signing_needs_the_s3_store(changes: dict[str, str]) -> None:
    with pytest.raises(MediaSigningConfigError) as error:
        create_media_signer(s3_env(**changes))

    assert S3_KEY not in str(error.value)
