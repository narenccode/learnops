"""Which packages a principal may reach (PRD FR-S-10, SEC-02, A5; B3 sections 7 and 8).

A mentor reaches only the packages of the course they launched from. An administrator reaches all
of them. The course of a launch is found in `shared.course_link` by issuer plus context id, never by
the context id alone, because two Moodle sites can use the same course number.
"""

from dataclasses import dataclass
from typing import Protocol

from studio import messages
from studio.auth import AccessRefused, Principal


@dataclass(frozen=True)
class CourseLink:
    id: str  # `shared.course_link.id`, the value of `studio.package.course_link_id`


class CourseLinks(Protocol):
    def find(self, iss: str, context_id: str) -> CourseLink | None:
        """The row of `shared.course_link` for this issuer and context id, if there is one."""


def check_package_access(
    principal: Principal, package_course_link_id: str, links: CourseLinks
) -> None:
    """Return when `principal` may use a package of this course link; raise `AccessRefused` (403)."""
    if principal.role == "administrator":
        return
    if (
        principal.role != "mentor"
    ):  # a learner never gets here (EXT-07); this is the second check
        raise AccessRefused(403, "not_allowed", messages.NOT_ALLOWED)
    link = links.find(principal.iss, principal.context_id)
    if link is None:
        raise AccessRefused(403, "course_not_linked", messages.COURSE_NOT_LINKED)
    if link.id != package_course_link_id:
        raise AccessRefused(403, "other_course", messages.OTHER_COURSE)
