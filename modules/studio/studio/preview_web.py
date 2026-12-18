"""The outline and the learner-view preview of a stored package (PRD FR-S-05, FR-S-01; design section 6).

`GET /api/packages/{id}/outline` lists the weeks and their activities, without any body text.
`GET /api/packages/{id}/preview/{section}` shows one week as a learner would see it: each Page,
Assignment and Label, with the marking table drawn as the course page draws it. Both are for a
mentor of the course or an administrator, never a learner (EXT-07), and both read the current
version of the stored package.

A preview opens the stored zip but never unpacks it: it reads `course.yaml` and the body files of
the one week, each capped at `MAX_BODY_BYTES`. A body that is missing, too large or not text is a
problem on that activity; the other activities are still shown. Only a `course.yaml` that cannot be
read at all refuses the whole answer (422), with what to do next (PRD UI-05).
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

import yaml
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from studio import messages
from studio.auth import AccessRefused, Principal
from studio.config import Settings
from studio.package_zip import PackageReader, ZipRefused, open_package
from studio.packages_web import (
    _json,
    _not_found,
    _package_for,
    _read,
    _source,
)
from studio.page_html import render_page

COURSE_YAML = "course.yaml"
MAX_BODY_BYTES = (
    1024 * 1024
)  # one activity's text; a longer one is almost certainly not a page
MAX_COURSE_BYTES = 2 * 1024 * 1024
# Zip refusals about a body file, as the problem codes a client can rely on.
_BODY_CODES = {
    "member_missing": "body_missing",
    "member_too_large": "body_too_large",
    "damaged": "body_damaged",
}


@dataclass(frozen=True)
class Activity:
    type: str
    idnumber: str
    title: str
    body: str | None
    points: int | None


@dataclass(frozen=True)
class Section:
    number: int
    title: str
    idnumber: str | None
    activities: tuple[Activity, ...]


class ActivityOutline(BaseModel):
    type: str
    idnumber: str
    title: str
    points: int | None


class SectionOutline(BaseModel):
    number: int
    title: str
    idnumber: str | None
    activities: list[ActivityOutline]


class Outline(BaseModel):
    package_id: str
    sections: list[SectionOutline]


class Problem(BaseModel):
    code: str
    message: str
    fix_hint: str
    row: int | None = None


class SectionHead(BaseModel):
    number: int
    title: str


class ActivityPreview(BaseModel):
    idnumber: str
    type: str
    title: str
    html: str
    problems: list[Problem]
    removed: list[str]


class Preview(BaseModel):
    package_id: str
    section: SectionHead
    activities: list[ActivityPreview]


def _unreadable(reason: str) -> AccessRefused:
    text = messages.PREVIEW_COURSE_UNREADABLE.format(reason=reason)
    return AccessRefused(422, "package_unreadable", text)


def _shape(where: str) -> AccessRefused:
    return _unreadable(messages.PREVIEW_REASON_SHAPE.format(where=where))


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


def _whole(value: object) -> int | None:
    """An integer that is not a bool (YAML `true` is a bool, and a bool is an int in Python)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _activity(raw: object, place: str) -> Activity:
    if not isinstance(raw, dict):
        raise _shape(place)
    kind, idnumber, title = (
        _text(raw.get("type")),
        _text(raw.get("idnumber")),
        _text(raw.get("title")),
    )
    if kind is None or idnumber is None or title is None:
        raise _shape(place)
    body = raw.get("body")
    if body is not None and _text(body) is None:
        raise _shape(f"{place} body")
    points = raw.get("points")
    if points is not None and _whole(points) is None:
        raise _shape(f"{place} points")
    return Activity(kind, idnumber, title, body, points)


def _section(raw: object, place: str) -> Section:
    if not isinstance(raw, dict):
        raise _shape(place)
    number, title = _whole(raw.get("number")), _text(raw.get("title"))
    activities = raw.get("activities")
    if (
        number is None
        or number < 1
        or title is None
        or not isinstance(activities, list)
    ):
        raise _shape(place)
    idnumber = raw.get("idnumber")
    if idnumber is not None and _text(idnumber) is None:
        raise _shape(f"{place} idnumber")
    return Section(
        number,
        title,
        idnumber,
        tuple(
            _activity(item, f"activity {index} of {place}")
            for index, item in enumerate(activities, start=1)
        ),
    )


def read_course(package: PackageReader) -> list[Section]:
    """The weeks of `course.yaml`, in file order. Only what the outline and the preview use is
    read; the rest of B1 is the validator's job (FR-S-03). A file that is not usable is refused."""
    try:
        text = package.read(COURSE_YAML, max_bytes=MAX_COURSE_BYTES).decode("utf-8-sig")
    except UnicodeDecodeError:
        raise _unreadable(messages.PREVIEW_REASON_NOT_TEXT) from None
    try:
        document: Any = yaml.safe_load(text)
    except yaml.YAMLError:
        raise _unreadable(messages.PREVIEW_REASON_NOT_YAML) from None
    sections = document.get("sections") if isinstance(document, dict) else None
    if not isinstance(sections, list) or not sections:
        raise _shape("sections")
    return [
        _section(item, f"section {index}")
        for index, item in enumerate(sections, start=1)
    ]


def _body_problem(refused: ZipRefused) -> Problem:
    code = _BODY_CODES.get(refused.code, "body_unreadable")
    return Problem(code=code, message=str(refused), fix_hint=messages.PREVIEW_BODY_HINT)


def _preview_of(package: PackageReader, activity: Activity) -> ActivityPreview:
    html, problems, removed = "", [], []
    if activity.body is not None:
        try:
            raw = package.read(activity.body, max_bytes=MAX_BODY_BYTES)
            rendered = render_page(
                raw.decode("utf-8-sig"),
                assignment_points=activity.points
                if activity.type == "assignment"
                else None,
            )
            html, removed = rendered.html, list(rendered.removed)
            problems = [
                Problem(
                    code=item.code,
                    message=item.message,
                    fix_hint=item.fix_hint,
                    row=item.row,
                )
                for item in rendered.problems
            ]
        except ZipRefused as refused:
            problems = [_body_problem(refused)]
        except UnicodeDecodeError:
            text = messages.PREVIEW_BODY_NOT_TEXT.format(
                entry=ascii(activity.body)[:120]
            )
            problems = [
                Problem(
                    code="body_not_text",
                    message=text,
                    fix_hint=messages.PREVIEW_BODY_HINT,
                )
            ]
    return ActivityPreview(
        idnumber=activity.idnumber,
        type=activity.type,
        title=activity.title,
        html=html,
        problems=problems,
        removed=removed,
    )


def _outline_of(section: Section) -> SectionOutline:
    return SectionOutline(
        number=section.number,
        title=section.title,
        idnumber=section.idnumber,
        activities=[
            ActivityOutline(
                type=a.type, idnumber=a.idnumber, title=a.title, points=a.points
            )
            for a in section.activities
        ],
    )


def _section_number(text: str) -> int | None:
    """The week number as written in the address: digits only, no sign, no leading zero."""
    if text.isascii() and text.isdigit() and str(int(text)) == text:
        return int(text)
    return None


def read_current(
    package_id: str,
    request: Request,
    principal: Principal,
    settings: Settings,
    use: Callable[[PackageReader, list[Section], int], BaseModel],
) -> JSONResponse:
    """Open the current version of a package the principal may reach and answer with `use(package,
    sections, version_number)`. The checks and the temporary copy are the same for every route that reads
    the stored zip: staff only, the course link, a version must exist, and the copy is removed afterwards.
    A package is checked with the limits of `settings`, the ones its upload was accepted under."""
    found = _package_for(principal, package_id, request)
    if found.current is None:
        raise _not_found()
    number = found.current.number
    source = _source(request)
    # The stored zip is copied to a folder of its own, removed once the answer is made.
    folder = tempfile.mkdtemp(prefix="studio-preview-")
    try:
        destination = Path(folder) / "package.zip"
        _read(lambda: source.export(found, destination))
        try:
            with open_package(destination, limits=settings.limits()) as package:
                return _json(use(package, read_course(package), number))
        except ZipRefused as refused:
            raise AccessRefused(422, "package_unreadable", str(refused)) from None
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def add_preview_routes(
    app: FastAPI, require_principal: Callable[..., Principal], settings: Settings
) -> None:
    """Add the outline and preview routes. `require_principal` is the service's session check."""

    def with_course(
        package_id: str,
        request: Request,
        principal: Principal,
        use: Callable[[PackageReader, list[Section]], BaseModel],
    ) -> JSONResponse:
        return read_current(
            package_id,
            request,
            principal,
            settings,
            lambda package, sections, _number: use(package, sections),
        )

    @app.get("/api/packages/{package_id}/outline")
    def outline_route(
        package_id: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        def use(_: PackageReader, sections: list[Section]) -> BaseModel:
            return Outline(
                package_id=str(UUID(package_id)),
                sections=[_outline_of(section) for section in sections],
            )

        return with_course(package_id, request, principal, use)

    @app.get("/api/packages/{package_id}/preview/{section}")
    def preview_route(
        package_id: str,
        section: str,
        request: Request,
        principal: Principal = Depends(require_principal),
    ) -> JSONResponse:
        def use(package: PackageReader, sections: list[Section]) -> BaseModel:
            wanted = _section_number(section)
            chosen = next((s for s in sections if s.number == wanted), None)
            if chosen is None:
                text = messages.PREVIEW_SECTION_NOT_FOUND.format(
                    section=ascii(section)[:40]
                )
                raise AccessRefused(404, "section_not_found", text)
            return Preview(
                package_id=str(UUID(package_id)),
                section=SectionHead(number=chosen.number, title=chosen.title),
                activities=[_preview_of(package, a) for a in chosen.activities],
            )

        return with_course(package_id, request, principal, use)
