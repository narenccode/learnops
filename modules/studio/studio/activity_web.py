"""One activity's Markdown text, and a preview of text that is not saved (PRD FR-S-01, FR-S-05; design section 6).

`GET /api/packages/{id}/activities/{idnumber}` gives the Markdown body of one activity of the current
version, found by its `idnumber`, never by position. It has the same checks as the outline route (staff only,
the course link, a stored version) because it shares their code (`preview_web.read_current`).

`POST /api/render` turns the text in the body into the learner-view HTML with the same cleaning as the
preview, so the editor can show what a draft will look like before it is saved. Every save is a new version,
so nothing is stored here. It needs the staff role and the CSRF token and Origin of a change (SEC-09), and the
text is capped at the size of one stored body (`MAX_BODY_BYTES`). The text is never logged.
"""

from __future__ import annotations

import json
from collections.abc import Callable

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.package_zip import PackageReader, ZipRefused
from studio.packages_web import _json, _same_site, _staff_only
from studio.page_html import render_page
from studio.preview_web import (
    MAX_BODY_BYTES,
    Problem,
    Section,
    SectionHead,
    _body_problem,
    read_current,
)

# The request may be a little larger than the text: JSON escapes characters and has its own punctuation.
MAX_REQUEST_BYTES = 4 * MAX_BODY_BYTES
_MB = 1024 * 1024


class ActivityBody(BaseModel):
    package_id: str
    version: int  # the version this text belongs to; a later save names it (`?base=`)
    idnumber: str
    type: str
    title: str
    points: int | None
    section: SectionHead
    has_body: bool
    body: str


class Rendered(BaseModel):
    html: str
    problems: list[Problem]
    removed: list[str]


def _find(sections: list[Section], idnumber: str) -> tuple[Section, int]:
    found = [
        (section, index)
        for section in sections
        for index, activity in enumerate(section.activities)
        if activity.idnumber == idnumber
    ]
    shown = ascii(idnumber)[:40]
    if not found:
        text = messages.ACTIVITY_NOT_FOUND.format(idnumber=shown)
        raise AccessRefused(404, "activity_not_found", text)
    if len(found) > 1:
        text = messages.ACTIVITY_AMBIGUOUS.format(idnumber=shown)
        raise AccessRefused(422, "activity_ambiguous", text)
    return found[0]


def _body_text(package: PackageReader, path: str) -> str:
    """The text of one body file, or a refusal that says which file and what to do (UI-05)."""
    try:
        return package.read(path, max_bytes=MAX_BODY_BYTES).decode("utf-8-sig")
    except ZipRefused as refused:
        problem = _body_problem(refused)
        raise AccessRefused(
            422, problem.code, f"{problem.message} {problem.fix_hint}"
        ) from None
    except UnicodeDecodeError:
        text = messages.PREVIEW_BODY_NOT_TEXT.format(entry=ascii(path)[:120])
        raise AccessRefused(
            422, "body_not_text", f"{text} {messages.PREVIEW_BODY_HINT}"
        ) from None


def _announced_size(request: Request) -> None:
    """Read the body only if it says how large it is and stays within the cap; a chunked body is as long
    as it likes, whatever it says, so it is refused."""
    length = request.headers.get("content-length", "")
    if "transfer-encoding" in request.headers or not (
        length.isascii() and length.isdigit()
    ):
        raise AccessRefused(411, "length_required", messages.RENDER_LENGTH_REQUIRED)
    if len(length) > 15 or int(length) > MAX_REQUEST_BYTES:
        raise _too_large()


def _too_large() -> AccessRefused:
    limit = f"{MAX_BODY_BYTES // 1024} KB"
    return AccessRefused(
        413, "render_too_large", messages.RENDER_TOO_LARGE.format(limit=limit)
    )


async def _read_request(request: Request) -> bytes:
    """The body, stopping at the cap whatever the header said."""
    received = bytearray()
    async for chunk in request.stream():
        received += chunk
        if len(received) > MAX_REQUEST_BYTES:
            raise _too_large()
    return bytes(received)


def _bad_request() -> AccessRefused:
    return AccessRefused(400, "bad_request", messages.RENDER_BAD_REQUEST)


def _parse(raw: bytes) -> tuple[str, int | None]:
    """`{"text": "...", "assignment_points": 25}`: the text, and the points of a graded assignment (optional)."""
    try:
        document = json.loads(raw)
    except (ValueError, RecursionError):
        raise _bad_request() from None
    if not isinstance(document, dict):
        raise _bad_request()
    text, points = document.get("text"), document.get("assignment_points")
    if not isinstance(text, str):
        raise _bad_request()
    if points is not None and (
        not isinstance(points, int) or isinstance(points, bool) or points < 0
    ):
        raise _bad_request()
    if len(text.encode("utf-8", errors="surrogatepass")) > MAX_BODY_BYTES:
        raise _too_large()
    return text, points


def add_activity_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the two routes. `require_principal` is the service's session check (SEC-02)."""

    @app.get("/api/packages/{package_id}/activities/{idnumber}")
    def activity_route(
        package_id: str,
        idnumber: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        def use(
            package: PackageReader, sections: list[Section], version: int
        ) -> BaseModel:
            section, index = _find(sections, idnumber)
            activity = section.activities[index]
            return ActivityBody(
                package_id=package_id,
                version=version,
                idnumber=activity.idnumber,
                type=activity.type,
                title=activity.title,
                points=activity.points,
                section=SectionHead(number=section.number, title=section.title),
                has_body=activity.body is not None,
                body=""
                if activity.body is None
                else _body_text(package, activity.body),
            )

        return read_current(package_id, request, principal, settings, use)

    @app.post("/api/render")
    async def render_route(
        request: Request, principal: Principal = Depends(require_principal)
    ) -> JSONResponse:
        _staff_only(principal)
        _same_site(principal, request, settings)
        _announced_size(request)
        text, points = _parse(await _read_request(request))
        rendered = await run_in_threadpool(
            lambda: render_page(text, assignment_points=points)
        )
        return _json(
            Rendered(
                html=rendered.html,
                problems=[
                    Problem(
                        code=item.code,
                        message=item.message,
                        fix_hint=item.fix_hint,
                        row=item.row,
                    )
                    for item in rendered.problems
                ],
                removed=list(rendered.removed),
            )
        )
