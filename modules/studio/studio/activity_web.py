"""Saving the text of one activity of a stored package (PRD FR-S-01, FR-S-02, FR-S-10, SEC-02, SEC-05,
SEC-09; design section 6).

`PUT /api/packages/{id}/activities/{idnumber}?base=<n>` takes the Markdown of one activity as the raw
body. It stores a new version of the package in which only that activity's body file differs, and answers
with the version. A mentor of the course or an administrator may use it, never a learner (EXT-07).

The order of the checks is part of the behaviour, each before the next: session, role, CSRF token and
Origin, the package and its course, the version the author opened (`base`), a protected item, the size
the body announces, and only then is the body read, with a cap of its own. A stale `base` is a 409: the
text is never put on top of newer work. Which activity is named by its `idnumber`, never by its position
or its title. The body file is the one `course.yaml` names for it; that path must stay inside the package,
must not be `course.yaml` and must not be shared with another activity, so one edit changes one file.

The save does not run the B1 check (design item 36: validation is the worker's), so a text with
mistakes is stored too. It adds no body file and changes no structure: an activity without a body file is
refused, not given one.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.package_store import Author, Package, PackageStoreError, Version
from studio.package_zip import Limits, ZipRefused, open_package, unpack_zip
from studio.packages_web import (
    PackageSource,
    VersionView,
    _json,
    _not_found,
    _package_for,
    _read,
    _same_site,
    _source,
    _staff_only,
    _utc,
    _write_refusal,
)
from studio.preview_web import MAX_BODY_BYTES, Activity, Section, read_course

# The two idnumbers B1.4 fixes in the schema (PRD B1.4). A site adds more through
# STUDIO_PROTECTED_IDNUMBERS; those are read by `studio validate` and joined to this list with the
# Settings that carry them.
FIXED_PROTECTED = frozenset({"final-project", "course-feedback"})
COURSE_FILE = "course.yaml"
MAX_BASE_DIGITS = 9


@runtime_checkable
class PackageSaver(Protocol):
    """What the route needs besides reading; `studio.db.PostgresPackages` is the real one."""

    def save(
        self,
        course_link_id: UUID,
        package_id: UUID,
        folder: Path,
        author: Author,
        *,
        base_number: int,
        context_id: str,
        limits: Limits = ...,
    ) -> Version:
        """Store `folder` as the next version if `base_number` is still current, with its audit entry."""


class Saved(BaseModel):
    package_id: str
    version: VersionView
    changed: bool


def _shown(idnumber: str) -> str:
    """An idnumber from the address, as safe text: it is typed by whoever calls."""
    return ascii(idnumber)[:60]


def _base_number(text: str) -> int:
    """The version the author opened: digits only, no sign, no leading zero, at least 1."""
    if (
        text.isascii()
        and text.isdigit()
        and len(text) <= MAX_BASE_DIGITS
        and str(int(text)) == text
        and int(text) >= 1
    ):
        return int(text)
    raise AccessRefused(400, "bad_base", messages.ACTIVITY_BAD_BASE)


def _too_large() -> AccessRefused:
    limit = f"{MAX_BODY_BYTES // 1024 // 1024} MB"
    return AccessRefused(
        413, "text_too_large", messages.ACTIVITY_TEXT_TOO_LARGE.format(limit=limit)
    )


async def _text_of(request: Request) -> bytes:
    """The body, if it announces a size within the cap, as UTF-8 text without a NUL character.
    A chunked body is as long as it likes, whatever it says, so it is refused."""
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not (
        length.isascii() and length.isdigit()
    ):
        raise AccessRefused(411, "length_required", messages.ACTIVITY_LENGTH_REQUIRED)
    # A very long run of digits is refused before it is turned into a number.
    if len(length) > 15 or int(length) > MAX_BODY_BYTES:
        raise _too_large()
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > MAX_BODY_BYTES:  # whatever the header said
            raise _too_large()
    data = bytes(received)
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise AccessRefused(
            400, "text_not_utf8", messages.ACTIVITY_TEXT_NOT_UTF8
        ) from None
    if "\x00" in text:
        raise AccessRefused(400, "text_not_utf8", messages.ACTIVITY_TEXT_NOT_UTF8)
    return data


def _activity(sections: list[Section], idnumber: str) -> Activity:
    found = [a for s in sections for a in s.activities if a.idnumber == idnumber]
    if not found:
        text = messages.ACTIVITY_NOT_FOUND.format(idnumber=_shown(idnumber))
        raise AccessRefused(404, "activity_not_found", text)
    if len(found) > 1:
        text = messages.ACTIVITY_DUPLICATE.format(idnumber=_shown(idnumber))
        raise AccessRefused(422, "activity_duplicate", text)
    return found[0]


def _body_path(sections: list[Section], activity: Activity) -> str:
    """The body file `course.yaml` names for the activity, if only this activity uses it."""
    shown = _shown(activity.idnumber)
    if activity.body is None:
        raise AccessRefused(
            409, "activity_no_body", messages.ACTIVITY_NO_BODY.format(idnumber=shown)
        )
    users = [a for s in sections for a in s.activities if a.body == activity.body]
    if len(users) > 1:
        raise AccessRefused(
            422, "body_shared", messages.ACTIVITY_BODY_SHARED.format(idnumber=shown)
        )
    return activity.body


def _target(folder: Path, body: str, idnumber: str) -> Path:
    """The body file inside the unpacked package, or a refusal. The path is `course.yaml`'s word:
    it may not leave the package, be the course file, or name a file that is not there."""
    shown = _shown(idnumber)
    unsafe = AccessRefused(
        422, "body_path_unsafe", messages.ACTIVITY_BODY_UNSAFE.format(idnumber=shown)
    )
    if "\\" in body or body.startswith("/") or "\x00" in body:
        raise unsafe
    root = folder.resolve()
    candidate = folder / body
    resolved = candidate.resolve()
    if root not in resolved.parents or resolved == root / COURSE_FILE:
        raise unsafe
    # No link is checked for: `unpack_zip` refuses a zip that holds one, so the folder has none.
    if not resolved.is_file():
        raise AccessRefused(
            422,
            "body_missing",
            messages.ACTIVITY_BODY_MISSING.format(idnumber=shown),
        )
    return resolved


def _save(
    source: PackageSource,
    saver: PackageSaver,
    found: Package,
    principal: Principal,
    idnumber: str,
    data: bytes,
    base: int,
    limits: Limits,
) -> Saved:
    """Copy the stored version out, put the text in its body file, store the folder as the next
    version. Everything made here is in one folder that is removed whatever happens."""
    with tempfile.TemporaryDirectory(prefix="studio-activity-") as work:
        archive = Path(work) / "package.zip"
        folder = Path(work) / "package"
        exported = _read(lambda: source.export(found, archive))
        if exported.number != base:
            # What was copied is not the version the author opened: do not build on it. The store
            # checks the same again under a lock, which is what decides a race.
            raise AccessRefused(409, "version_conflict", messages.STORE_CONFLICT)
        try:
            with open_package(archive, limits=limits) as package:
                sections = read_course(package)
            activity = _activity(sections, idnumber)
            body = _body_path(sections, activity)
            unpack_zip(archive, folder, limits=limits)
            _target(folder, body, idnumber).write_bytes(data)
            saved = saver.save(
                found.course_link_id,
                found.id,
                folder,
                Author(iss=principal.iss, sub=principal.sub),
                base_number=base,
                context_id=principal.context_id,
                limits=limits,
            )
        except ZipRefused as refused:
            # The zip is the stored one, not an upload: it cannot be used, which is the package's
            # problem (422, as the preview answers), not a bad request.
            raise AccessRefused(422, "package_unreadable", str(refused)) from None
        except PackageStoreError as error:
            raise _write_refusal(error) from None
    return Saved(
        package_id=str(found.id),
        version=VersionView(
            number=saved.number,
            content_hash=saved.content_hash,
            created_at=_utc(saved.created_at),
        ),
        changed=saved.number != base,
    )


def add_activity_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the save route. `require_principal` is the service's session check (SEC-02)."""

    @app.put("/api/packages/{package_id}/activities/{idnumber}")
    async def save_route(
        package_id: str,
        idnumber: str,
        request: Request,
        base: str = "",
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        found = await run_in_threadpool(_package_for, principal, package_id, request)
        saver = request.app.state.packages
        if not isinstance(saver, PackageSaver):
            raise AccessRefused(
                503,
                "packages_not_configured",
                messages.PACKAGES_NOT_CONFIGURED_TO_SAVE,
            )
        number = _base_number(base)
        if found.current is None:
            raise _not_found()
        if idnumber in FIXED_PROTECTED:
            text = messages.ACTIVITY_PROTECTED.format(idnumber=_shown(idnumber))
            raise AccessRefused(403, "activity_protected", text)
        data = await _text_of(request)
        saved = await run_in_threadpool(
            _save,
            _source(request),
            saver,
            found,
            principal,
            idnumber,
            data,
            number,
            settings.limits(),
        )
        return _json(saved)
