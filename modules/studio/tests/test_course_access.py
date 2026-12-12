"""FR-S-10, SEC-02, B3 sections 7 and 8: a mentor reaches only the packages of the course they launched from.

Test data only: made-up issuer, users and course links.
"""

import pytest

from studio.auth import AccessRefused, Principal
from studio.course_access import CourseLink, check_package_access

ISS = "https://moodle.example.test"
OTHER_ISS = "https://other.example.test"


class FakeLinks:
    """`shared.course_link` as the tests need it: one row per (iss, context id)."""

    def __init__(self, rows: dict[tuple[str, str], str]) -> None:
        self.rows = rows
        self.asked: list[tuple[str, str]] = []

    def find(self, iss: str, context_id: str) -> CourseLink | None:
        self.asked.append((iss, context_id))
        link_id = self.rows.get((iss, context_id))
        return CourseLink(id=link_id) if link_id else None


def principal(
    role: str = "mentor", iss: str = ISS, context_id: str = "42"
) -> Principal:
    return Principal(
        iss=iss, sub="user-7", role=role, context_id=context_id, context_title=None
    )


LINKS = {
    (ISS, "42"): "link-42",
    (ISS, "43"): "link-43",
    (OTHER_ISS, "42"): "link-other",
}


def refused(who: Principal, package_link: str) -> AccessRefused:
    with pytest.raises(AccessRefused) as caught:
        check_package_access(who, package_link, FakeLinks(LINKS))
    assert caught.value.status == 403
    assert caught.value.message
    return caught.value


def test_a_mentor_reaches_a_package_of_the_launch_course() -> None:
    check_package_access(principal(), "link-42", FakeLinks(LINKS))


def test_a_mentor_does_not_reach_a_package_of_another_course() -> None:
    assert refused(principal(), "link-43").code == "other_course"


def test_the_same_context_id_on_another_site_is_another_course() -> None:
    # B3 section 7: the key is the issuer plus the context id, never the context id alone.
    assert refused(principal(iss=OTHER_ISS), "link-42").code == "other_course"
    check_package_access(principal(iss=OTHER_ISS), "link-other", FakeLinks(LINKS))


def test_a_mentor_in_a_course_without_a_link_is_refused() -> None:
    assert refused(principal(context_id="99"), "link-42").code == "course_not_linked"


def test_an_administrator_reaches_every_course() -> None:
    links = FakeLinks(LINKS)
    check_package_access(principal("administrator"), "link-43", links)
    check_package_access(principal("administrator", context_id="99"), "link-42", links)
    assert links.asked == []  # the all-courses rule needs no lookup (PRD A5)


@pytest.mark.parametrize("role", ["learner", "", "teacher", "Mentor", "ADMINISTRATOR"])
def test_any_other_role_is_refused(role: str) -> None:
    assert refused(principal(role), "link-42").code == "not_allowed"


def test_the_lookup_uses_the_issuer_and_the_context_id_of_the_session() -> None:
    links = FakeLinks(LINKS)
    check_package_access(principal(), "link-42", links)
    assert links.asked == [(ISS, "42")]


@pytest.mark.parametrize("package_link", ["", "LINK-42", " link-42", "link-42 "])
def test_the_package_link_must_match_exactly(package_link: str) -> None:
    with pytest.raises(AccessRefused):
        check_package_access(principal(), package_link, FakeLinks(LINKS))
