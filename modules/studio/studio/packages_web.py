"""Reading and creating stored packages over HTTP (PRD FR-S-02, FR-S-10, SEC-02, SEC-05, SEC-09; design section 6).

Four routes, all for a mentor of the course or an administrator, never a learner (EXT-07):
`GET /api/packages` lists the packages of the launch course, `GET /api/packages/{id}` shows one,
`GET /api/packages/{id}/export` sends its current version as the zip that was stored, and
`POST /api/packages?slug=` creates a package from a zip sent as the raw body. Saving a new version
comes in a later pull request.

A package of another course answers 403 and an unknown id 404, as the design says. The answers hold
the version number, the hash and the dates, never the author, the storage key or the course link:
an author's `sub` means nothing to a mentor, and `/api/session` withholds it too.

Order of the checks of a create, each before the next: session, role, CSRF token and Origin, slug,
course, the announced size, and only then the body is read, with a cap of its own. The save does not
run the B1 check (design item 36: the worker validates), so a package in progress can be stored.
"""

import datetime
import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, TypeVar, runtime_checkable
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from lti.gateway.csrf import CSRF_HEADER, csrf_ok
from pydantic import BaseModel
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.course_access import check_package_access
from studio.db import course_links_of
from studio.package_store import (
    Author,
    Package,
    PackageStoreError,
    Version,
    valid_slug,
)
from studio.package_zip import Limits, ZipRefused, unpack_zip

# Lower case, with hyphens: one spelling for one package, so a log or a proxy rule sees one name.
CANONICAL_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)
ROLES = ("mentor", "administrator")
_MB = 1024 * 1024
# These three refusals of a zip are about size; every other one is a zip that cannot be used.
_TOO_BIG = ("upload_too_large", "unzipped_too_large", "too_many_entries")

T = TypeVar("T")


class PackageSource(Protocol):
    """What the routes need from the store; `studio.db.PostgresPackages` is the real one."""

    def find(self, package_id: UUID) -> Package | None:
        """The package of any course, or None."""

    def of_course(self, course_link_id: UUID) -> list[Package]:
        """The packages of one course, by name."""

    def export(self, package: Package, destination: Path) -> Version:
        """Copy the current version to `destination`, checked against its hash."""


@runtime_checkable
class ValidationReader(Protocol):
    """What the validation route needs; `studio.db.PostgresPackages` is the real one."""

    def validation_of(self, version_id: UUID) -> tuple[str, dict[str, Any] | None]:
        """The state (queued, running, done or failed) and the result, None until there is one."""


@runtime_checkable
class PackageWriter(Protocol):
    """What the create route needs besides reading; `studio.db.PostgresPackages` is the real one."""

    def create(
        self,
        course_link_id: UUID,
        slug: str,
        folder: Path,
        author: Author,
        *,
        context_id: str,
        limits: Limits = ...,
    ) -> Package:
        """Store `folder` as version 1 of a new package, with its audit entry (OPS-06)."""


class VersionView(BaseModel):
    number: int
    content_hash: str
    created_at: datetime.datetime


class PackageView(BaseModel):
    id: str
    slug: str
    created_at: datetime.datetime
    current: VersionView | None


class PackageList(BaseModel):
    packages: list[PackageView]


def _utc(moment: datetime.datetime) -> datetime.datetime:
    return moment.astimezone(datetime.timezone.utc)


def _view(package: Package) -> PackageView:
    current = package.current
    return PackageView(
        id=str(package.id),
        slug=package.slug,
        created_at=_utc(package.created_at),
        current=None
        if current is None
        else VersionView(
            number=current.number,
            content_hash=current.content_hash,
            created_at=_utc(current.created_at),
        ),
    )


def _json(model: BaseModel, status: int = 200) -> JSONResponse:
    response = JSONResponse(model.model_dump(mode="json"), status_code=status)
    response.headers["Cache-Control"] = "no-store"
    return response


def _not_found() -> AccessRefused:
    return AccessRefused(404, "not_found", messages.STORE_NOT_FOUND)


def _refusal(error: PackageStoreError) -> AccessRefused:
    """A store error as an answer for reading. The store's own messages speak of saving."""
    if error.code == "not_found":
        return _not_found()
    if error.code == "database_unavailable":
        return AccessRefused(
            503, "database_unavailable", messages.PACKAGES_DATABASE_READ_FAILED
        )
    if error.code == "storage_failed":
        if error.message == messages.STORE_CONTENT_CHANGED:
            # A stored copy that no longer matches its hash: retrying will not help.
            return AccessRefused(500, "storage_failed", messages.STORE_CONTENT_CHANGED)
        return AccessRefused(
            503, "storage_failed", messages.PACKAGES_STORAGE_READ_FAILED
        )
    return AccessRefused(500, "packages_failed", messages.PACKAGES_FAILED)


def _read(call: Callable[[], T]) -> T:
    try:
        return call()
    except PackageStoreError as error:
        raise _refusal(error) from None


def _staff_only(principal: Principal) -> None:
    """A learner never reaches a package (EXT-07); `check_package_access` is the second check."""
    if principal.role not in ROLES:
        raise AccessRefused(403, "not_allowed", messages.NOT_ALLOWED)


def _source(request: Request) -> PackageSource:
    source: PackageSource | None = request.app.state.packages
    if source is None:
        raise AccessRefused(
            503, "packages_not_configured", messages.PACKAGES_NOT_CONFIGURED
        )
    return source


def _package_for(principal: Principal, package_id: str, request: Request) -> Package:
    """The package, once this principal is allowed to reach it (403) and it exists (404)."""
    _staff_only(principal)
    source = _source(request)
    if not CANONICAL_ID.fullmatch(package_id):
        raise _not_found()
    found = _read(lambda: source.find(UUID(package_id)))
    if found is None:
        raise _not_found()
    check_package_access(principal, str(found.course_link_id), course_links_of(request))
    return found


def _same_site(principal: Principal, request: Request, settings: Settings) -> None:
    """The CSRF token of the session and the Origin of the page (SEC-09). Without the public address
    nothing can be checked, so a save is refused with a message that names the setting."""
    if settings.public_url is None:
        raise AccessRefused(
            503, "gateway_url_not_set", messages.UPLOAD_GATEWAY_URL_NOT_SET
        )
    if not csrf_ok(
        expected=principal.csrf_token or "",
        header=request.headers.get(CSRF_HEADER),
        origin=request.headers.get("origin"),
        base_url=settings.public_url,
    ):
        raise AccessRefused(403, "csrf_refused", messages.UPLOAD_CSRF_REFUSED)


def _too_large(limits: Limits) -> AccessRefused:
    limit = f"{limits.max_upload_bytes // _MB} MB"
    return AccessRefused(
        413, "upload_too_large", messages.ZIP_TOO_LARGE.format(limit=limit)
    )


def _announced_size(request: Request, limits: Limits) -> None:
    """The body is read only if it announces a size within the limit. A chunked body is as long as
    it likes, whatever it says, so it is refused (the checker's upload does the same)."""
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not (
        length.isascii() and length.isdigit()
    ):
        raise AccessRefused(411, "length_required", messages.UPLOAD_LENGTH_REQUIRED)
    # A very long run of digits is refused before it is turned into a number.
    if len(length) > 15 or int(length) > limits.max_upload_bytes:
        raise _too_large(limits)


async def _receive(request: Request, destination: Path, limits: Limits) -> None:
    """Write the body to `destination`, stopping at the limit whatever the header said."""
    received = 0
    with destination.open("wb") as handle:
        async for chunk in request.stream():
            received += len(chunk)
            if received > limits.max_upload_bytes:
                raise _too_large(limits)
            await run_in_threadpool(handle.write, chunk)


def _zip_refusal(refused: ZipRefused) -> AccessRefused:
    status = 413 if refused.code in _TOO_BIG else 400
    return AccessRefused(status, refused.code, str(refused))


_WRITE_STATUS = {
    "slug_taken": 409,
    "version_conflict": 409,
    "bad_slug": 400,
    "not_found": 404,
    "database_unavailable": 503,
    "storage_failed": 503,
    "audit_failed": 503,
    "read_failed": 500,
}


def _write_refusal(error: PackageStoreError) -> AccessRefused:
    """A store error of a save as an answer. A code this version does not know is a 500 with a
    general text: the text of an unexpected error is not passed on."""
    status = _WRITE_STATUS.get(error.code)
    if status is None:
        return AccessRefused(500, "packages_failed", messages.PACKAGES_FAILED)
    return AccessRefused(status, error.code, error.message)


def _save(
    writer: PackageWriter,
    course_link_id: UUID,
    slug: str,
    archive: Path,
    work: Path,
    principal: Principal,
    limits: Limits,
) -> Package:
    """Unpack the upload (no B1 check) and store it; the folders are the caller's to remove."""
    folder = work / "package"
    try:
        unpack_zip(archive, folder, limits=limits)
        return writer.create(
            course_link_id,
            slug,
            folder,
            Author(iss=principal.iss, sub=principal.sub),
            context_id=principal.context_id,
            limits=limits,
        )
    except ZipRefused as refused:
        raise _zip_refusal(refused) from None
    except PackageStoreError as error:
        raise _write_refusal(error) from None


def add_package_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the routes. `require_principal` is the service's session check (SEC-02)."""

    @app.post("/api/packages", status_code=201)
    async def create_route(
        request: Request,
        slug: str = "",
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        if not valid_slug(slug):
            raise AccessRefused(400, "bad_slug", messages.STORE_SLUG_BAD)
        writer = request.app.state.packages
        if not isinstance(writer, PackageWriter):
            raise AccessRefused(
                503,
                "packages_not_configured",
                messages.PACKAGES_NOT_CONFIGURED_TO_SAVE,
            )
        link = await run_in_threadpool(
            course_links_of(request).find, principal.iss, principal.context_id
        )
        if link is None:
            raise AccessRefused(403, "course_not_linked", messages.COURSE_NOT_LINKED)
        limits = settings.limits()
        _announced_size(request, limits)
        # One folder for the upload and the unpacked package, removed whatever happens next.
        with tempfile.TemporaryDirectory(prefix="studio-upload-") as work:
            archive = Path(work) / "upload.zip"
            await _receive(request, archive, limits)
            created = await run_in_threadpool(
                _save,
                writer,
                UUID(link.id),
                slug,
                archive,
                Path(work),
                principal,
                limits,
            )
        return _json(_view(created), status=201)

    @app.get("/api/packages")
    def list_route(
        request: Request, principal: Principal = Depends(require_principal)
    ) -> JSONResponse:
        _staff_only(principal)
        source = _source(request)
        link = course_links_of(request).find(principal.iss, principal.context_id)
        if link is None:
            raise AccessRefused(403, "course_not_linked", messages.COURSE_NOT_LINKED)
        found = _read(lambda: source.of_course(UUID(link.id)))
        return _json(PackageList(packages=[_view(package) for package in found]))

    @app.get("/api/packages/{package_id}/validation")
    def validation_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        found = _package_for(principal, package_id, request)
        source = _source(request)
        current = found.current
        if current is None:
            raise _not_found()
        if not isinstance(source, ValidationReader):
            raise AccessRefused(
                503, "packages_not_configured", messages.PACKAGES_NOT_CONFIGURED
            )
        state, result = _read(lambda: source.validation_of(current.id))
        return JSONResponse(
            {"version": current.number, "state": state, "result": result},
            headers={"Cache-Control": "no-store"},
        )

    @app.get("/api/packages/{package_id}")
    def one_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        return _json(_view(_package_for(principal, package_id, request)))

    @app.get("/api/packages/{package_id}/export")
    def export_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> FileResponse:
        found = _package_for(principal, package_id, request)
        if found.current is None:
            raise _not_found()
        source = _source(request)
        # A folder of its own, removed after the answer is sent, or at once if the copy fails.
        folder = tempfile.mkdtemp(prefix="studio-export-")
        destination = Path(folder) / "package.zip"
        try:
            exported = _read(lambda: source.export(found, destination))
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return FileResponse(
            destination,
            media_type="application/zip",
            filename=f"{found.slug}-v{exported.number}.zip",
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True),
        )
