"""`POST /api/packages/{id}/practice-drafts` and its reads (FR-S-12, design 15.5; PRD OPS-10, SEC-02, SEC-09).

A request only queues a draft: asking a model takes seconds to minutes and must not hold a web request, so the
worker does it (`studio.practice.queue`) and the mentor reads the draft when it is ready. The checks and
their order are those of the other write routes: practice switched on, session, role, CSRF token and Origin,
the package and its course, then the body.

With practice off (`STUDIO_PRACTICE_ENABLED`, the default) every route here answers 404, as if the feature did
not exist (EXT-05). A learner is refused as everywhere else (EXT-07). Nothing a model wrote is logged.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from typing import Any, Final, Protocol, runtime_checkable
from uuid import UUID

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.course_access import check_package_access
from studio.db import course_links_of
from studio.package_store import Author, Package, PackageStoreError, valid_slug
from studio.packages_web import (
    CANONICAL_ID,
    _not_found,
    _refusal,
    _same_site,
    _staff_only,
    _write_refusal,
)
from studio.practice.store import Draft
from studio.practice.tasks import MAX_ITEMS, MIN_NODES, TASKS

MAX_BODY_BYTES: Final = 4096  # a request is two short words and a number


@runtime_checkable
class PracticeSource(Protocol):
    """What the routes need of the practice queue; `studio.db.PostgresPackages` is the real one."""

    def request_practice_draft(
        self,
        package: Package,
        week: str,
        kind: str,
        count: int,
        author: Author,
        *,
        context_id: str,
    ) -> UUID:
        """Queue a draft of the package's current version, with the audit entry (OPS-06); its id."""

    def list_practice_drafts(self, package_id: UUID) -> list[Draft]: ...

    def find_practice_draft(self, draft_id: UUID) -> Draft | None: ...


def _practice(request: Request) -> PracticeSource:
    source = request.app.state.packages
    if not isinstance(source, PracticeSource):
        raise AccessRefused(
            503, "practice_not_configured", messages.PRACTICE_NOT_CONFIGURED
        )
    return source


def _answer(body: dict[str, object], status: int = 200) -> JSONResponse:
    return JSONResponse(body, status_code=status, headers={"Cache-Control": "no-store"})


def _summary(draft: Draft) -> dict[str, object]:
    return {
        "id": str(draft.id),
        "week": draft.week_slug,
        "kind": draft.kind,
        "state": draft.state,
        "count": draft.max_items,
        "items": len(draft.card),
        "failure": draft.failure,
        "created_at": draft.created_at.isoformat(),
    }


def _detail(draft: Draft) -> dict[str, object]:
    """The summary and the card. No identity of the mentor who asked: it is theirs and the audit log's."""
    return {
        **_summary(draft),
        "card": draft.card,
        "prompt_version": draft.prompt_version,
        "provider": draft.provider,
        "model": draft.model,
    }


async def _body(request: Request) -> dict[str, Any]:
    announced = request.headers.get("content-length", "")
    if announced.isdigit() and int(announced) > MAX_BODY_BYTES:
        raise _too_large()
    raw = await request.body()
    if len(raw) > MAX_BODY_BYTES:
        raise _too_large()
    try:
        data = json.loads(raw)
    except ValueError:
        raise AccessRefused(400, "bad_request", messages.PRACTICE_BAD_BODY) from None
    if not isinstance(data, dict):
        raise AccessRefused(400, "bad_request", messages.PRACTICE_BAD_BODY)
    return data


def _too_large() -> AccessRefused:
    return AccessRefused(
        413,
        "body_too_large",
        messages.PRACTICE_BODY_TOO_LARGE.format(limit=MAX_BODY_BYTES),
    )


def _asked(data: dict[str, Any], settings: Settings) -> tuple[str, str, int]:
    """The week, the kind and how many items. Checked here in words; the table checks them again."""
    week = data.get("week")
    if not (isinstance(week, str) and valid_slug(week)):
        raise AccessRefused(400, "bad_week", messages.PRACTICE_BAD_WEEK)
    kind = data.get("kind")
    if not (isinstance(kind, str) and kind in TASKS):
        raise AccessRefused(
            400,
            "bad_kind",
            messages.PRACTICE_UNKNOWN_KIND.format(
                kind=str(kind)[:40], kinds=", ".join(TASKS)
            ),
        )
    low = MIN_NODES if kind == "branching" else 1
    count = data.get("count", max(low, settings.practice_questions))
    if (
        not isinstance(count, int)
        or isinstance(count, bool)
        or not low <= count <= MAX_ITEMS
    ):
        raise AccessRefused(
            400,
            "bad_count",
            messages.PRACTICE_BAD_ITEM_COUNT.format(
                low=low, high=MAX_ITEMS, value=str(count)[:20]
            ),
        )
    return week, kind, count


def _package_of(
    request: Request, principal: Principal, package_id: str, source: PracticeSource
) -> Package:
    """The package, for a principal who may use its course: 404 for an unknown one (and a malformed
    id), 403 for another course's."""
    if not CANONICAL_ID.fullmatch(package_id):
        raise _not_found()
    try:
        found = source.find(UUID(package_id))  # type: ignore[attr-defined]
    except PackageStoreError as error:
        raise _refusal(error) from None
    if found is None:
        raise _not_found()
    check_package_access(principal, str(found.course_link_id), course_links_of(request))
    return found


def add_practice_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the routes. `require_principal` is the service's session check (SEC-02)."""

    def switched_on() -> None:
        if not settings.practice_enabled:
            raise _not_found()

    @app.post("/api/packages/{package_id}/practice-drafts", status_code=202)
    async def ask_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        switched_on()
        _staff_only(principal)
        _same_site(principal, request, settings)
        source = _practice(request)
        package = await run_in_threadpool(
            _package_of, request, principal, package_id, source
        )
        if package.current is None:
            raise AccessRefused(409, "no_version", messages.PRACTICE_NO_VERSION)
        week, kind, count = _asked(await _body(request), settings)
        try:
            draft_id = await run_in_threadpool(
                lambda: source.request_practice_draft(
                    package,
                    week,
                    kind,
                    count,
                    Author(iss=principal.iss, sub=principal.sub),
                    context_id=principal.context_id,
                )
            )
        except PackageStoreError as error:
            raise _write_refusal(error) from None
        return _answer({"id": str(draft_id), "state": "queued"}, 202)

    @app.get("/api/packages/{package_id}/practice-drafts")
    async def list_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        switched_on()
        _staff_only(principal)
        source = _practice(request)
        package = await run_in_threadpool(
            _package_of, request, principal, package_id, source
        )
        try:
            drafts = await run_in_threadpool(source.list_practice_drafts, package.id)
        except PackageStoreError as error:
            raise _refusal(error) from None
        return _answer({"drafts": [_summary(d) for d in drafts]})

    @app.get("/api/packages/{package_id}/practice-drafts/{draft_id}")
    async def read_route(
        package_id: str,
        draft_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        switched_on()
        _staff_only(principal)
        source = _practice(request)
        package = await run_in_threadpool(
            _package_of, request, principal, package_id, source
        )
        if not CANONICAL_ID.fullmatch(draft_id):
            raise _not_found()
        try:
            draft = await run_in_threadpool(source.find_practice_draft, UUID(draft_id))
        except PackageStoreError as error:
            raise _refusal(error) from None
        if draft is None or draft.package_id != package.id:
            raise _not_found()  # another package's draft is as good as none
        return _answer(_detail(draft))
