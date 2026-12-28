"""`POST /api/imports` and `GET /api/imports/{id}`: an uploaded Moodle backup becomes a package (PRD
FR-S-08, FR-S-10, OPS-10, SEC-02, SEC-05, SEC-09; design sections 6 and 8).

The body is the `.mbz` itself. The checks and their order are those of creating a package from a zip:
session, role, CSRF token and Origin, slug, course, announced size, and only then is the body read.
`?slug=` names the package; without it the slug the import makes from the course's short name is used.

The request only stores the upload and queues it: reading a large backup takes minutes and much memory,
so the worker does it (`studio.import_queue`). The job says how it went: the package and the whole report,
or why there is none.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, runtime_checkable
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.course_access import check_package_access
from studio.db import course_links_of
from studio.import_queue import ImportJob
from studio.package_store import Author, PackageStoreError, valid_slug
from studio.packages_web import (
    CANONICAL_ID,
    _announced_size,
    _not_found,
    _receive,
    _refusal,
    _same_site,
    _staff_only,
    _write_refusal,
)


@runtime_checkable
class ImportSource(Protocol):
    """What the routes need of the import queue; `studio.db.PostgresPackages` is the real one."""

    def request_import(
        self,
        course_link_id: UUID,
        slug: str,
        archive: Path,
        author: Author,
        *,
        context_id: str,
    ) -> UUID:
        """Keep the upload and queue its import, with the audit entry (OPS-06); the job's id."""

    def find_import(self, import_id: UUID) -> ImportJob | None: ...


def _imports(request: Request) -> ImportSource:
    source = request.app.state.packages
    if not isinstance(source, ImportSource):
        raise AccessRefused(
            503, "packages_not_configured", messages.IMPORTS_NOT_CONFIGURED
        )
    return source


def _answer(body: dict[str, object], status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _result(job: ImportJob) -> dict[str, object] | None:
    if job.summary is None:
        return None
    return {
        "package": {"id": str(job.package_id), "slug": job.slug},
        **{key: job.summary[key] for key in ("ok", "sections", "activities", "report")},
    }


def add_import_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the routes. `require_principal` is the service's session check (SEC-02)."""

    @app.post("/api/imports", status_code=202)
    async def import_route(
        request: Request,
        slug: str = "",
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        if slug and not valid_slug(slug):
            raise AccessRefused(400, "bad_slug", messages.STORE_SLUG_BAD)
        source = _imports(request)
        link = await run_in_threadpool(
            course_links_of(request).find, principal.iss, principal.context_id
        )
        if link is None:
            raise AccessRefused(403, "course_not_linked", messages.COURSE_NOT_LINKED)
        limits = settings.limits()
        _announced_size(request, limits)
        with tempfile.TemporaryDirectory(prefix="studio-import-") as work:
            archive = Path(work) / "upload.mbz"
            await _receive(request, archive, limits)
            try:
                job_id = await run_in_threadpool(
                    lambda: source.request_import(
                        UUID(link.id),
                        slug,
                        archive,
                        Author(iss=principal.iss, sub=principal.sub),
                        context_id=principal.context_id,
                    )
                )
            except PackageStoreError as error:
                raise _write_refusal(error) from None
        return _answer({"id": str(job_id), "state": "queued"}, 202)

    @app.get("/api/imports/{import_id}")
    def import_view(
        import_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        source = _imports(request)
        if not CANONICAL_ID.fullmatch(import_id):
            raise _not_found()
        try:
            job = source.find_import(UUID(import_id))
        except PackageStoreError as error:
            raise _refusal(error) from None
        if job is None:
            raise _not_found()
        check_package_access(
            principal, str(job.course_link_id), course_links_of(request)
        )
        return _answer(
            {
                "id": str(job.id),
                "state": job.state,
                "messages": list(job.messages),
                "result": _result(job),
            }
        )
