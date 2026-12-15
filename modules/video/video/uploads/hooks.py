"""The tusd hooks (FR-V-01, FR-V-02, SEC-05, design section 5, "Resuming an upload").

`tusd` calls these over HTTP: before it creates an upload (to check who and what), as chunks arrive
(the resume point), when a file is finished (check its content, move it into place, queue the lesson)
and when an upload is stopped. The hook service is reachable only inside the Compose network and is
never published (README), because the last three calls carry no session.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from http.cookies import CookieError, SimpleCookie
from typing import Any, Final

from gateway_session import SESSION_COOKIE, AccessRefused, Principal, SessionSource
from lti.gateway.csrf import CSRF_HEADER, csrf_ok, csrf_token

from media_storage.base import MediaStore, StorageError
from video.uploads import access, checks
from video.uploads import messages as upload_messages
from video.uploads.checks import UploadLimits, UploadRefused
from video.uploads.repository import TEMP_PREFIX, Uploads

log = logging.getLogger("video.uploads")
RAW_PREFIX: Final = "raw/"


@dataclass(frozen=True)
class Hooks:
    sessions: SessionSource
    uploads: Uploads
    store: MediaStore
    limits: UploadLimits
    base_url: str  # the address users open, for the CSRF check's Origin


def _reject(status: int, message: str) -> dict[str, Any]:
    body = json.dumps({"error": "upload_refused", "message": message})
    return {
        "RejectUpload": True,
        "HTTPResponse": {
            "StatusCode": status,
            "Body": body,
            "Header": {"Content-Type": "application/json"},
        },
    }


def header(request: Mapping[str, Any], name: str) -> str | None:
    """One request header, looked up without regard to case. tusd gives each as a list."""
    for key, value in (request.get("Header") or {}).items():
        if key.lower() == name.lower():
            first = value[0] if isinstance(value, list) and value else value
            return first if isinstance(first, str) else None
    return None


def session_cookie(request: Mapping[str, Any]) -> str | None:
    raw = header(request, "Cookie")
    if not raw:
        return None
    try:
        jar: SimpleCookie = SimpleCookie()
        jar.load(raw)
    except CookieError:
        return None
    morsel = jar.get(SESSION_COOKIE)
    return morsel.value if morsel else None


def principal(sessions: SessionSource, request: Mapping[str, Any]) -> Principal:
    cookie = session_cookie(request)
    if not cookie:
        raise AccessRefused(401, "session_ended", upload_messages.SESSION_ENDED)
    return sessions.session(cookie)


def from_the_page(base_url: str, request: Mapping[str, Any]) -> bool:
    """The CSRF header and Origin of SEC-09, for the requests that change something."""
    cookie = session_cookie(request) or ""
    return csrf_ok(
        expected=csrf_token(cookie),
        header=header(request, CSRF_HEADER),
        origin=header(request, "Origin"),
        base_url=base_url,
    )


def parse_metadata(raw: str | None) -> dict[str, str]:
    """The tus `Upload-Metadata` header: `key base64value` pairs, separated by commas."""
    found: dict[str, str] = {}
    for pair in (raw or "").split(","):
        key, _, value = pair.strip().partition(" ")
        try:
            found[key] = base64.b64decode(value, validate=True).decode("utf-8")
        except (binascii.Error, UnicodeDecodeError, ValueError):
            continue
    return found


def handle(hooks: Hooks, payload: Mapping[str, Any]) -> dict[str, Any]:
    """The answer to one tusd hook call; `{}` means carry on."""
    event = payload.get("Event") or {}
    upload = event.get("Upload") or {}
    request = event.get("HTTPRequest") or {}
    kind = payload.get("Type")
    if kind == "pre-create":
        return _pre_create(hooks, upload, request)
    tus_id = upload.get("ID")
    if not isinstance(tus_id, str) or not tus_id:
        return {}
    if kind == "post-receive":
        offset = upload.get("Offset")
        if isinstance(offset, int):
            hooks.uploads.touch(tus_id, offset)
    elif kind == "post-finish":
        _finish(hooks, tus_id, upload.get("MetaData") or {})
    elif kind == "post-terminate":
        _discard(hooks, tus_id)
    return {}


def _pre_create(
    hooks: Hooks, upload: Mapping[str, Any], request: Mapping[str, Any]
) -> dict[str, Any]:
    try:
        who = principal(hooks.sessions, request)
    except AccessRefused as refused:
        return _reject(refused.status, refused.message)
    if not from_the_page(hooks.base_url, request):
        return _reject(403, upload_messages.NOT_FROM_THE_PAGE)
    meta = upload.get("MetaData") or {}
    lesson_id, role = meta.get("lesson", ""), meta.get("role", "main")
    size = upload.get("Size")
    if (
        role not in access.ROLES
        or not isinstance(size, int)
        or upload.get("SizeIsDeferred")
    ):
        return _reject(400, upload_messages.BAD_FORM)
    try:
        checks.check_declared(meta.get("filename", ""), size, hooks.limits)
    except UploadRefused as refused:
        return _reject(400, str(refused))
    if not access.may_create(who, hooks.uploads.lesson(lesson_id)):
        return _reject(
            404, upload_messages.NO_LESSON
        )  # the same for "not yours" and "no such"
    tus_id = uuid.uuid4().hex  # unguessable, so a stranger cannot name someone's upload
    if not hooks.uploads.start(who, lesson_id, role, size, tus_id):
        return _reject(409, upload_messages.ALREADY_UPLOADED)
    return {"ChangeFileInfo": {"ID": tus_id}}


def _remove(store: MediaStore, tus_id: str) -> None:
    for key in (f"{TEMP_PREFIX}{tus_id}", f"{TEMP_PREFIX}{tus_id}.info"):
        try:
            store.delete(key)
        except StorageError:
            log.warning("upload.leftover", extra={"action": "upload.cleanup"})


def _finish(hooks: Hooks, tus_id: str, meta: Mapping[str, Any]) -> None:
    row = hooks.uploads.by_tus(tus_id)
    if row is None or row.state != "in_progress":
        return
    key = f"{RAW_PREFIX}{row.lesson_id}/{row.role}."
    try:
        extension = checks.check_declared(
            str(meta.get("filename", "")), 1, hooks.limits
        )
        temp = f"{TEMP_PREFIX}{tus_id}"
        checks.check_content(extension, hooks.store.read_head(temp, checks.HEAD_BYTES))
        hooks.store.move(temp, key + extension)
    except (UploadRefused, StorageError):
        hooks.uploads.abort(tus_id)  # the file is not a video, or could not be moved
        _remove(hooks.store, tus_id)
        log.warning("upload.refused_after_upload", extra={"action": "upload.finish"})
        return
    hooks.uploads.finish(tus_id, key + extension)
    try:
        hooks.store.delete(f"{TEMP_PREFIX}{tus_id}.info")
    except StorageError:
        log.warning("upload.leftover", extra={"action": "upload.cleanup"})


def _discard(hooks: Hooks, tus_id: str) -> None:
    hooks.uploads.abort(tus_id)
    _remove(hooks.store, tus_id)
