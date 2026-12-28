"""FR-V-02 (part): folder names from the form, and the lesson record with a fake database."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest

from video.lessons.create import create_lesson
from video.lessons.names import FormError, LessonNames, lesson_names, slugify


def test_the_folder_follows_the_b6_template() -> None:
    names = lesson_names("intro", 1, "Getting  Started", 2, "Branches & Merging!")
    assert names == LessonNames(
        "01-getting-started/02-branches-merging",
        "courses/intro/01-getting-started/02-branches-merging",
        "Branches & Merging!",
    )


@pytest.mark.parametrize(
    ("title", "slug"),
    [
        ("Café déjà vu", "cafe-deja-vu"),
        ("  --C++ & C#--  ", "c-c"),
        ("a" * 59 + " bcd", "a" * 59),
    ],
)
def test_slugs_are_lowercase_ascii_with_single_hyphens(title: str, slug: str) -> None:
    assert slugify(title, "lesson") == slug


@pytest.mark.parametrize("title", ["", "   ", "x" * 201, "a​b", "a‮b", "पाठ एक", "!!!"])
def test_a_title_that_cannot_name_a_folder_is_refused(title: str) -> None:
    with pytest.raises(FormError):
        lesson_names("intro", 1, "Module", 1, title)


@pytest.mark.parametrize("number", [0, 100, -1, True])
def test_numbers_are_from_1_to_99(number: int) -> None:
    with pytest.raises(FormError):
        lesson_names("intro", number, "Module", 1, "Lesson")
    with pytest.raises(FormError):
        lesson_names("intro", 1, "Module", number, "Lesson")


class FakeDatabase:
    def __init__(self, row: tuple[str] | None) -> None:
        self.row = row
        self.queries: list[tuple[str, Any]] = []
        self.rolled_back = False

    def execute(self, query: str, params: Any = None) -> "FakeDatabase":
        self.queries.append((query, params))
        return self

    def fetchone(self) -> tuple[str] | None:
        return self.row

    @contextmanager
    def transaction(self) -> Iterator[None]:
        try:
            yield
        except BaseException:
            self.rolled_back = True
            raise


def create(database: FakeDatabase) -> str:
    return create_lesson(
        database,
        lesson_names("intro", 1, "Basics", 1, "Welcome"),
        iss="https://moodle.invalid",
        context_id="42",
        user="7",
    )


def test_a_new_lesson_is_uploading_and_audited() -> None:
    database = FakeDatabase(("lesson-1",))
    assert create(database) == "lesson-1"
    (insert, values), (audit, entry) = database.queries
    assert "'uploading'" in insert
    assert values == (
        "intro",
        "01-basics/01-welcome",
        "42",
        "https://moodle.invalid",
        "Welcome",
        "7",
    )
    assert "audit_log" in audit
    assert entry[:5] == ("video", "7", "lesson.create", "https://moodle.invalid", "42")


def test_an_existing_lesson_is_refused_and_nothing_is_recorded() -> None:
    database = FakeDatabase(None)
    with pytest.raises(FormError, match="already has a lesson"):
        create(database)
    assert len(database.queries) == 1 and database.rolled_back


def test_the_recorded_course_is_always_the_course_of_the_folder() -> None:
    database = FakeDatabase(("lesson-1",))
    names = lesson_names("course-a", 1, "Basics", 1, "Welcome")
    create_lesson(
        database, names, iss="https://moodle.invalid", context_id="42", user="7"
    )
    assert names.path.startswith("courses/course-a/")
    assert database.queries[0][1][0] == "course-a"


def test_another_course_cannot_be_given_so_nothing_is_recorded() -> None:
    database = FakeDatabase(("lesson-1",))
    names = lesson_names("course-a", 1, "Basics", 1, "Welcome")
    with pytest.raises(TypeError):
        create_lesson(
            database, names, course_slug="course-b",  # type: ignore[call-arg]
            iss="https://moodle.invalid", context_id="42", user="7",
        )  # fmt: skip
    assert database.queries == []
