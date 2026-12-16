"""Reading stored packages over HTTP (PRD FR-S-02, FR-S-10, SEC-02; design section 6).

Three routes, all for a mentor of the course or an administrator, never a learner (EXT-07):
`GET /api/packages` lists the packages of the launch course, `GET /api/packages/{id}` shows one, and
`GET /api/packages/{id}/export` sends its current version as the zip that was stored. Writes come in
a later pull request.

A package of another course answers 403 and an unknown id 404, as the design says. The answers hold
the version number, the hash and the dates, never the author, the storage key or the course link:
an author's `sub` means nothing to a mentor, and `/api/session` withholds it too.
"""

import datetime
import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeVar
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.course_access import check_package_access
from studio.db import course_links_of
from studio.package_store import Package, PackageStoreError, Version

# Lower case, with hyphens: one spelling for one package, so a log or a proxy rule sees one name.
CANONICAL_ID = re.compile(
    r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)
ROLES = ("mentor", "administrator")

T = TypeVar("T")


class PackageSource(Protocol):
    """What the routes need from the store; `studio.db.PostgresPackages` is the real one."""

    def find(self, package_id: UUID) -> Package | None:
        """The package of any course, or None."""

    def of_course(self, course_link_id: UUID) -> list[Package]:
        """The packages of one course, by name."""

    def export(self, package: Package, destination: Path) -> Version:
        """Copy the current version to `destination`, checked against its hash."""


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


def _json(model: BaseModel) -> JSONResponse:
    response = JSONResponse(model.model_dump(mode="json"))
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


def add_package_routes(
    app: FastAPI, require_principal: Callable[..., Principal]
) -> None:
    """Add the read routes. `require_principal` is the service's session check (SEC-02)."""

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
