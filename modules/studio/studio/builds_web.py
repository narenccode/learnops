"""Asking for a build, reading it and downloading it over HTTP (PRD FR-S-06, FR-S-09, FR-S-10, SEC-02,
SEC-09; design section 6).

`POST /api/packages/{id}/builds` queues a build of the package's current version and answers 201 with the
build, or 200 with the build that is already waiting for that version and mode. `GET /api/builds/{id}` shows
one build, `GET /api/packages/{id}/builds` the history of a package, and `GET /api/builds/{id}/download`
sends the `.mbz`. The routes do no heavy work: a worker container takes the queued row (`builds.py`).

The order of the checks is part of the behaviour: session, role, CSRF token and Origin (a request that
changes something), the build or package and the course (403 for another course's, 404 for an unknown one),
and only then the request itself. A learner never reaches a build (EXT-07).

A generated file is good only when it restores (module rule 1). Until the harness has reported, the file is
sent named `-not-restore-tested`; a file the harness failed is not sent, and the answer carries the
harness's message. The path of the file in storage is never shown, only its size and SHA-256.
"""

from __future__ import annotations

import datetime
import json
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Protocol, TypeVar, runtime_checkable
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.build_store import HISTORY_MAX_PAGE, HISTORY_PAGE, Build, BuildPage
from studio.config import Settings
from studio.course_access import check_package_access
from studio.db import course_links_of
from studio.package_store import Author, Package, PackageStoreError
from studio.packages_web import (
    CANONICAL_ID,
    _json,
    _not_found,
    _package_for,
    _same_site,
    _source,
    _staff_only,
    _utc,
    _write_refusal,
)

# The request is `{"mode": "full"}`; anything near this size is not a build request.
MAX_BODY_BYTES = 1024
MODES = ("full", "sections-only")
# Only these can be built today; `sections-only` is refused until FR-S-07 (design section 6).
BUILDABLE = ("full",)

T = TypeVar("T")


@runtime_checkable
class BuildSource(Protocol):
    """What the routes need besides reading packages; `studio.db.PostgresPackages` is the real one."""

    def request_build(
        self, package: Package, mode: str, author: Author, *, context_id: str
    ) -> tuple[Build, bool]:
        """Queue a build of the current version, with its audit entry (`build.request`, OPS-06) in the
        same transaction, or return the one already queued or running (and False)."""

    def find_build(self, build_id: UUID) -> Build | None: ...

    def builds_of(
        self, package_id: UUID, *, before: UUID | None = None, limit: int = HISTORY_PAGE
    ) -> BuildPage:
        """A page of the package's builds, newest first; `before` is the `next_before` of the page before."""

    def export_build(self, build: Build, destination: Path) -> None:
        """Copy the file of a generated build to `destination`, checked against its hash."""


class BuildView(BaseModel):
    id: str
    package_id: str
    version: int
    package_hash: str
    mode: str
    state: str
    restore_state: str
    messages: list[str]
    restore_message: str | None
    size_bytes: int | None
    mbz_sha256: str | None
    downloadable: bool
    created_at: datetime.datetime
    finished_at: datetime.datetime | None


class BuildList(BaseModel):
    builds: list[BuildView]
    next_before: str | None  # pass it as `before` to read the next, older page


def _downloadable(build: Build) -> bool:
    return build.state == "generated" and build.restore_state != "failed"


def _view(build: Build) -> BuildView:
    return BuildView(
        id=str(build.id),
        package_id=str(build.package_id),
        version=build.version_number,
        package_hash=build.content_hash,
        mode=build.mode,
        state=build.state,
        restore_state=build.restore_state,
        messages=list(build.reasons),
        restore_message=build.restore_message,
        size_bytes=build.size_bytes,
        mbz_sha256=build.mbz_sha256,
        downloadable=_downloadable(build),
        created_at=_utc(build.created_at),
        finished_at=None if build.finished_at is None else _utc(build.finished_at),
    )


def _build_source(request: Request) -> BuildSource:
    source = request.app.state.packages
    if not isinstance(source, BuildSource):
        raise AccessRefused(
            503, "packages_not_configured", messages.BUILDS_NOT_CONFIGURED
        )
    return source


def _refusal(error: PackageStoreError) -> AccessRefused:
    """A store error of a read as an answer. A code this version does not know is a 500 with a general
    text: the text of an unexpected error is not passed on."""
    if error.code == "not_found":
        return _not_found()
    if error.code == "bad_cursor":
        return AccessRefused(400, "bad_cursor", messages.BUILD_BAD_CURSOR)
    if error.code == "database_unavailable":
        return AccessRefused(
            503, "database_unavailable", messages.BUILD_DATABASE_FAILED
        )
    if error.code == "storage_failed":
        if error.message == messages.BUILD_FILE_CHANGED:
            # A file that no longer matches its hash: retrying will not help.
            return AccessRefused(500, "storage_failed", messages.BUILD_FILE_CHANGED)
        return AccessRefused(503, "storage_failed", messages.BUILD_FILE_UNREADABLE)
    return AccessRefused(500, "packages_failed", messages.PACKAGES_FAILED)


def _read(call: Callable[[], T]) -> T:
    try:
        return call()
    except PackageStoreError as error:
        raise _refusal(error) from None


def _build_for(principal: Principal, build_id: str, request: Request) -> Build:
    """The build, once this principal is allowed to reach its course (403) and it exists (404)."""
    _staff_only(principal)
    source = _build_source(request)
    if not CANONICAL_ID.fullmatch(build_id):
        raise _not_found()
    found = _read(lambda: source.find_build(UUID(build_id)))
    if found is None:
        raise _not_found()
    check_package_access(principal, str(found.course_link_id), course_links_of(request))
    return found


async def _mode_of(request: Request) -> str:
    """The `mode` of the request body: a small JSON object, with a size announced and within the cap."""
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not (
        length.isascii() and length.isdigit()
    ):
        raise AccessRefused(411, "length_required", messages.BUILD_LENGTH_REQUIRED)
    # A very long run of digits is refused before it is turned into a number.
    if len(length) > 9 or int(length) > MAX_BODY_BYTES:
        raise AccessRefused(413, "body_too_large", messages.BUILD_BODY_TOO_LARGE)
    data = await request.body()
    if len(data) > MAX_BODY_BYTES:  # whatever the header said
        raise AccessRefused(413, "body_too_large", messages.BUILD_BODY_TOO_LARGE)
    try:
        parsed = json.loads(data)
    except ValueError:  # includes a body that is not UTF-8
        parsed = None
    mode = parsed.get("mode") if isinstance(parsed, dict) else None
    if not isinstance(mode, str) or mode not in MODES:
        raise AccessRefused(400, "bad_mode", messages.BUILD_BAD_MODE)
    return mode


def _page_of(request: Request) -> tuple[UUID | None, int]:
    """The `before` and `limit` of a history request. Checked after the package and its course, like the
    body of a build request: a mentor of another course learns nothing from how these are answered."""
    limit = HISTORY_PAGE
    raw_limit = request.query_params.get("limit")
    if raw_limit is not None:
        # A long run of digits is refused before it is turned into a number.
        if not (raw_limit.isascii() and raw_limit.isdigit()) or len(raw_limit) > 4:
            raise AccessRefused(400, "bad_limit", messages.BUILD_BAD_LIMIT)
        limit = int(raw_limit)
        if not 1 <= limit <= HISTORY_MAX_PAGE:
            raise AccessRefused(400, "bad_limit", messages.BUILD_BAD_LIMIT)
    before: UUID | None = None
    raw_before = request.query_params.get("before")
    if raw_before is not None:
        if not CANONICAL_ID.fullmatch(raw_before):
            raise AccessRefused(400, "bad_cursor", messages.BUILD_BAD_CURSOR)
        before = UUID(raw_before)
    return before, limit


def _refuse_unless_downloadable(build: Build) -> None:
    if build.state in ("queued", "running"):
        raise AccessRefused(409, "build_not_ready", messages.BUILD_NOT_READY)
    if build.state == "failed":
        text = messages.BUILD_DOWNLOAD_FAILED.format(reasons=" ".join(build.reasons))
        raise AccessRefused(409, "build_failed", " ".join(text.split()))
    if build.restore_state == "failed":
        text = messages.BUILD_DOWNLOAD_RESTORE_FAILED.format(
            message=build.restore_message or messages.BUILD_RESTORE_FAILED_NO_MESSAGE
        )
        raise AccessRefused(409, "restore_failed", text)


def _file_name(slug: str, build: Build) -> str:
    """`<slug>-v<n>.mbz`; a file the harness has not tested yet says so in its name, so it is not restored
    as if it were known to work. The slug is checked by the store (B1: lower case, digits and hyphens)."""
    kind = "" if build.mode == "full" else f"-{build.mode}"
    tested = "-not-restore-tested" if build.restore_state == "pending" else ""
    return f"{slug}-v{build.version_number}{kind}{tested}.mbz"


def add_build_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the build routes. `require_principal` is the service's session check (SEC-02)."""

    @app.post("/api/packages/{package_id}/builds")
    async def request_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        found = await run_in_threadpool(_package_for, principal, package_id, request)
        source = _build_source(request)
        if found.current is None:
            raise _not_found()
        mode = await _mode_of(request)
        if mode not in BUILDABLE:
            raise AccessRefused(
                400, "mode_not_available", messages.BUILD_MODE_NOT_AVAILABLE
            )
        author = Author(iss=principal.iss, sub=principal.sub)
        try:
            made, created = await run_in_threadpool(
                source.request_build,
                found,
                mode,
                author,
                context_id=principal.context_id,
            )
        except PackageStoreError as error:
            raise _write_refusal(error) from None
        return _json(_view(made), 201 if created else 200)

    @app.get("/api/packages/{package_id}/builds")
    def history_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        found = _package_for(principal, package_id, request)
        source = _build_source(request)
        before, limit = _page_of(request)
        page = _read(lambda: source.builds_of(found.id, before=before, limit=limit))
        return _json(
            BuildList(
                builds=[_view(item) for item in page.builds],
                next_before=None if page.next_before is None else str(page.next_before),
            )
        )

    @app.get("/api/builds/{build_id}")
    def build_route(
        build_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        return _json(_view(_build_for(principal, build_id, request)))

    @app.get("/api/builds/{build_id}/download")
    def download_route(
        build_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> FileResponse:
        build = _build_for(principal, build_id, request)
        _refuse_unless_downloadable(build)
        source = _build_source(request)
        package = _read(lambda: _source(request).find(build.package_id))
        if package is None:
            raise _not_found()
        # A folder of its own, removed after the answer is sent, or at once if the copy fails.
        folder = tempfile.mkdtemp(prefix="studio-build-")
        destination = Path(folder) / "build.mbz"
        try:
            _read(lambda: source.export_build(build, destination))
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return FileResponse(
            destination,
            media_type="application/octet-stream",
            filename=_file_name(package.slug, build),
            headers={"Cache-Control": "no-store"},
            background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True),
        )
