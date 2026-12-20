"""`POST /api/imports`: a package made from an uploaded Moodle backup (PRD FR-S-08, FR-S-10, SEC-02,
SEC-05, SEC-09; design sections 6 and 8).

The body is the `.mbz` itself. The checks and their order are those of creating a package from a zip:
session, role, CSRF token and Origin, slug, course, announced size, and only then is the body read.
`?slug=` names the package; without it the slug the import made from the course's short name is used.

The package is stored even when the report lists problems, so that a mentor can correct it, and the
whole report is in the answer: nothing is left out silently. A backup that cannot be read is a 400 and
stores nothing.

The backup is read in the request, in a thread, under the upload, unpacked-size and entry-count limits. The
guide permits this for Release 2 as an exception to OPS-10 (issue 112, 20 December 2026); the module README
holds the measurements and says when it must move to a worker.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from uuid import UUID

import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.db import course_links_of
from studio.package_store import Author, Package, PackageStoreError, valid_slug
from studio.packages_web import (
    PackageWriter,
    _announced_size,
    _receive,
    _same_site,
    _staff_only,
    _view,
    _write_refusal,
)
from studio.reverse.archive import Limits as BackupLimits
from studio.reverse.archive import ReverseRefused
from studio.reverse.importer import ImportResult, import_mbz


def _write_package(result: ImportResult, folder: Path, slug: str) -> str:
    """Write the imported files, with `slug` as the package's own when one was asked for; the slug."""
    files = dict(result.files)
    document = yaml.safe_load(files["course.yaml"])
    if slug:
        document["course"]["slug"] = slug
        files["course.yaml"] = yaml.safe_dump(
            document, allow_unicode=True, sort_keys=False, width=1000
        )
    for name, text in files.items():
        target = folder / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="")
    return str(document["course"]["slug"])


def _import(
    writer: PackageWriter,
    course_link_id: UUID,
    slug: str,
    archive: Path,
    work: Path,
    principal: Principal,
    settings: Settings,
) -> tuple[Package, ImportResult]:
    limits = settings.limits()
    try:
        result = import_mbz(
            archive,
            timezone=settings.build_timezone,
            config=settings.validation_config(),
            limits=BackupLimits(
                max_unpacked_bytes=limits.max_unzipped_bytes,
                max_entries=limits.max_entries,
            ),
        )
    except ReverseRefused as refused:
        raise AccessRefused(400, "bad_backup", str(refused)) from None
    folder = work / "package"
    folder.mkdir()
    name = _write_package(result, folder, slug)
    try:
        package = writer.create(
            course_link_id,
            name,
            folder,
            Author(iss=principal.iss, sub=principal.sub),
            context_id=principal.context_id,
            limits=limits,
        )
    except PackageStoreError as error:
        raise _write_refusal(error) from None
    return package, result


def add_import_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the route. `require_principal` is the service's session check (SEC-02)."""

    @app.post("/api/imports", status_code=201)
    async def import_route(
        request: Request,
        slug: str = "",
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        if slug and not valid_slug(slug):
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
        with tempfile.TemporaryDirectory(prefix="studio-import-") as work:
            archive = Path(work) / "upload.mbz"
            await _receive(request, archive, limits)
            package, result = await run_in_threadpool(
                _import,
                writer,
                UUID(link.id),
                slug,
                archive,
                Path(work),
                principal,
                settings,
            )
        return JSONResponse(
            {
                "package": _view(package).model_dump(mode="json"),
                "ok": result.ok,
                "sections": result.report.sections,
                "activities": result.report.activities,
                "report": [asdict(item) for item in result.report.items],
            },
            status_code=201,
            headers={"Cache-Control": "no-store"},
        )
