"""SEC-02: who may use an upload. Each rule is tested alone, so one cannot hide another."""

from gateway_session import Principal

from video.uploads import access

ISS = "https://moodle.invalid"
UPLOAD = access.UploadRef("1", "L", "main", ISS, "7", "42", "in_progress")


def person(sub: str, context: str, role: str = "mentor", iss: str = ISS) -> Principal:
    return Principal(iss, sub, role, context, None)


def test_the_owner_in_the_course_may_use_it() -> None:
    assert access.may_use(person("7", "42"), UPLOAD)


def test_another_mentor_of_the_same_course_may_not() -> None:
    assert not access.may_use(person("8", "42"), UPLOAD)  # differs only in who they are


def test_the_owner_in_another_course_may_not() -> None:
    assert not access.may_use(person("7", "43"), UPLOAD)  # differs only in the course


def test_an_upload_with_no_owner_is_usable_by_no_mentor() -> None:
    nobody = access.UploadRef("1", "L", "main", ISS, None, "42", "in_progress")
    assert not access.may_use(person("7", "42"), nobody)


def test_an_administrator_of_the_platform_may_and_of_another_platform_may_not() -> None:
    assert access.may_use(person("1", "99", "administrator"), UPLOAD)
    assert not access.may_use(
        person("7", "42", "administrator", "https://x.invalid"), UPLOAD
    )


def test_no_upload_is_no_access() -> None:
    assert not access.may_use(person("7", "42"), None)
