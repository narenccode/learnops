"""FR-S-02, SEC-02: packages and their versions in PostgreSQL and the storage adapter (design §5).

The SQL runs only when TEST_DATABASE_URL names an empty PostgreSQL 16 database (see
test_studio_migration.py). Without it those tests are skipped and show nothing about the SQL; the
other tests here need no database.
"""

from __future__ import annotations

import hashlib
import io
import shutil
import threading
import zipfile
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from media_storage.base import StorageError, check_key
from media_storage.local import LocalStore

from studio import messages
from studio.package_store import (
    Author,
    PackageStoreError,
    create_package,
    export_version,
    find_package,
    get_package,
    list_packages,
    save_version,
    unpack_version,
    version_key,
)
from studio.package_zip import ZipRefused
from test_studio_migration import (
    ISS,
    URL,
    needs_database,
)  # the `db` and `course` fixtures: conftest.py

REPO = Path(__file__).resolve().parents[3]
B82 = REPO / "testdata" / "b8-2-sample-course" / "package"
AUTHOR = Author(iss=ISS, sub="mentor-1")


def folder(tmp_path: Path, name: str = "pkg", change: str = "") -> Path:
    """A copy of the B8.2 sample package; `change` makes its content differ."""
    target = tmp_path / name
    shutil.copytree(B82, target)
    if change:
        with (target / "weeks" / "01-guide.md").open("a", encoding="utf-8") as handle:
            handle.write(f"\n{change}\n")
    return target


class FailingStore(LocalStore):
    def put_file(self, key: str, source: Path) -> None:
        raise StorageError("the folder is full")


class UnusedConnection:
    """A database that must never be touched."""

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"the database was used ({name})")


# --- without a database -----------------------------------------------------------------------


def test_the_key_of_a_version_is_a_relative_storage_key() -> None:
    package_id = uuid4()
    key = version_key(package_id, 3, "ab" * 32)
    assert key == f"packages/{package_id}/v3-{'ab' * 8}.zip"
    assert check_key(key) == key


def test_a_name_that_is_not_a_slug_touches_neither_database_nor_store(
    tmp_path: Path,
) -> None:
    for slug in (
        "",
        "Intro",
        "intro_course",
        "intro--course",
        "-intro",
        "intro-",
        "a/b",
        "../x",
    ):
        with pytest.raises(PackageStoreError) as caught:
            create_package(
                UnusedConnection(),  # type: ignore[arg-type]
                LocalStore(tmp_path / "store"),
                uuid4(),
                slug,
                B82,
                AUTHOR,
            )
        assert caught.value.code == "bad_slug"


def test_an_author_needs_an_issuer_and_a_subject() -> None:
    for iss, sub in (("", "u"), ("https://m.invalid", ""), ("", "")):
        with pytest.raises(ValueError):
            Author(iss=iss, sub=sub)


def test_a_folder_that_cannot_be_zipped_touches_neither_database_nor_store(
    tmp_path: Path,
) -> None:
    empty_folder = tmp_path / "nothing"
    empty_folder.mkdir()
    with pytest.raises(ZipRefused):
        create_package(
            UnusedConnection(),  # type: ignore[arg-type]
            LocalStore(tmp_path / "store"),
            uuid4(),
            "intro-course",
            empty_folder,
            AUTHOR,
        )
    assert not list((tmp_path / "store").rglob("*.zip"))


@needs_database
def test_a_closed_database_is_a_clear_error_and_leaves_no_row(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    connection = psycopg.connect(URL, autocommit=True)
    connection.close()
    with pytest.raises(PackageStoreError) as caught:
        create_package(
            connection,
            LocalStore(tmp_path / "store"),
            link,
            "intro-course",
            folder(tmp_path),
            AUTHOR,
        )
    assert caught.value.code == "database_unavailable"
    assert caught.value.message


# --- against PostgreSQL -----------------------------------------------------------------------


def stored_zip(store: LocalStore, key: str) -> bytes:
    return store.read_bytes(key, max_bytes=50 * 1024 * 1024)


def count(db: Any, table: str) -> int:
    row = db.execute(f"SELECT count(*) FROM studio.{table}").fetchone()  # noqa: S608
    assert row is not None
    return int(row[0])


@needs_database
def test_a_new_package_stores_its_first_version_as_one_zip(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)

    assert package.slug == "intro-course"
    assert package.current is not None
    current = package.current
    assert current.number == 1
    assert current.storage_path == version_key(package.id, 1, current.content_hash)
    data = stored_zip(store, current.storage_path)
    assert current.content_hash == hashlib.sha256(data).hexdigest()
    assert (current.author.iss, current.author.sub) == (ISS, "mentor-1")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert "course.yaml" in archive.namelist()
    assert get_package(db, link, package.id) == package


@needs_database
def test_saving_the_same_content_makes_no_new_version(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    again = save_version(
        db, store, link, package.id, folder(tmp_path, "same"), AUTHOR, base_number=1
    )
    assert again == package.current
    assert count(db, "package_version") == 1
    assert store.list_keys("packages") == [package.current.storage_path]  # type: ignore[union-attr]


@needs_database
def test_a_changed_package_is_version_two_and_version_one_stays(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    second = save_version(
        db,
        store,
        link,
        package.id,
        folder(tmp_path, "changed", "A new line."),
        Author(iss=ISS, sub="mentor-2"),
        base_number=1,
    )
    assert second.number == 2
    assert second.author.sub == "mentor-2"
    assert second.content_hash != package.current.content_hash  # type: ignore[union-attr]
    assert get_package(db, link, package.id).current == second  # type: ignore[union-attr]
    first = package.current
    assert first is not None
    assert sorted(store.list_keys("packages")) == sorted(
        [first.storage_path, second.storage_path]
    )
    assert (
        export_version(db, store, link, package.id, tmp_path / "v1.zip", number=1)
        == first
    )
    assert (tmp_path / "v1.zip").read_bytes() == stored_zip(store, first.storage_path)


@needs_database
def test_a_save_that_started_from_an_old_version_is_refused(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    save_version(
        db,
        store,
        link,
        package.id,
        folder(tmp_path, "b", "Mine."),
        AUTHOR,
        base_number=1,
    )
    with pytest.raises(PackageStoreError) as caught:
        save_version(
            db,
            store,
            link,
            package.id,
            folder(tmp_path, "c", "Yours."),
            AUTHOR,
            base_number=1,
        )
    assert caught.value.code == "version_conflict"
    assert caught.value.message == messages.STORE_CONFLICT
    assert count(db, "package_version") == 2
    assert len(store.list_keys("packages")) == 2


@needs_database
def test_find_package_finds_a_package_of_any_course_for_a_caller_that_checks_the_course(
    db: Any, course: Any, tmp_path: Path
) -> None:
    mine, theirs = course(db, 7), course(db, 8)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, mine, "intro-course", folder(tmp_path), AUTHOR)

    assert find_package(db, package.id) == package
    assert find_package(db, package.id).course_link_id == mine  # type: ignore[union-attr]
    assert (
        get_package(db, theirs, package.id) is None
    )  # the per-course read still refuses
    assert find_package(db, uuid4()) is None


@needs_database
def test_find_package_on_a_closed_database_is_database_unavailable(db: Any) -> None:
    connection = psycopg.connect(URL, autocommit=True)
    connection.close()
    with pytest.raises(PackageStoreError) as caught:
        find_package(connection, uuid4())
    assert caught.value.code == "database_unavailable"


@needs_database
def test_another_course_cannot_see_save_or_read_a_package(
    db: Any, course: Any, tmp_path: Path
) -> None:
    mine, theirs = course(db, 7), course(db, 8)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, mine, "intro-course", folder(tmp_path), AUTHOR)

    assert get_package(db, theirs, package.id) is None
    assert get_package(db, theirs, uuid4()) is None
    assert list_packages(db, theirs) == []
    assert [p.id for p in list_packages(db, mine)] == [package.id]
    for attempt in (
        lambda: save_version(
            db,
            store,
            theirs,
            package.id,
            folder(tmp_path, "x", "Hi."),
            AUTHOR,
            base_number=1,
        ),
        lambda: export_version(db, store, theirs, package.id, tmp_path / "x.zip"),
        lambda: unpack_version(db, store, theirs, package.id, tmp_path / "unpacked"),
        # A numbered version is scoped to the course too, not only the current one.
        lambda: export_version(
            db, store, theirs, package.id, tmp_path / "x.zip", number=1
        ),
        lambda: unpack_version(
            db, store, theirs, package.id, tmp_path / "unpacked", number=1
        ),
    ):
        with pytest.raises(PackageStoreError) as caught:
            attempt()
        assert caught.value.code == "not_found"
    assert count(db, "package_version") == 1
    assert not (tmp_path / "x.zip").exists()


@needs_database
def test_a_slug_is_unique_in_a_course_but_not_across_courses(
    db: Any, course: Any, tmp_path: Path
) -> None:
    mine, theirs = course(db, 7), course(db, 8)
    store = LocalStore(tmp_path / "store")
    create_package(db, store, mine, "intro-course", folder(tmp_path), AUTHOR)
    with pytest.raises(PackageStoreError) as caught:
        create_package(db, store, mine, "intro-course", folder(tmp_path, "b"), AUTHOR)
    assert caught.value.code == "slug_taken"
    assert len(store.list_keys("packages")) == 1  # the refused one left no file behind
    other = create_package(
        db, store, theirs, "intro-course", folder(tmp_path, "c"), AUTHOR
    )
    assert other.slug == "intro-course"
    assert count(db, "package") == 2


@needs_database
def test_a_store_that_fails_leaves_no_row_and_the_old_version_intact(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    good = LocalStore(tmp_path / "store")
    broken = FailingStore(tmp_path / "store")
    with pytest.raises(PackageStoreError) as caught:
        create_package(db, broken, link, "other-course", folder(tmp_path, "a"), AUTHOR)
    assert caught.value.code == "storage_failed"
    assert count(db, "package") == 0

    package = create_package(db, good, link, "intro-course", folder(tmp_path), AUTHOR)
    with pytest.raises(PackageStoreError) as caught:
        save_version(
            db,
            broken,
            link,
            package.id,
            folder(tmp_path, "b", "New."),
            AUTHOR,
            base_number=1,
        )
    assert caught.value.code == "storage_failed"
    assert caught.value.message == messages.STORE_STORAGE_FAILED
    assert count(db, "package_version") == 1
    assert get_package(db, link, package.id) == package


@needs_database
def test_a_stored_version_unpacks_and_validates(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    report = unpack_version(db, store, link, package.id, tmp_path / "back")
    assert report.ok
    assert (tmp_path / "back" / "course.yaml").is_file()
    original = (folder(tmp_path, "orig") / "weeks" / "01-guide.md").read_bytes()
    assert (tmp_path / "back" / "weeks" / "01-guide.md").read_bytes() == original


@needs_database
def test_an_unknown_version_number_is_not_found(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    with pytest.raises(PackageStoreError) as caught:
        export_version(db, store, link, package.id, tmp_path / "x.zip", number=9)
    assert caught.value.code == "not_found"


@needs_database
def test_saves_at_the_same_time_give_one_winner_and_clear_conflicts(
    db: Any, course: Any, tmp_path: Path
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    folders = [folder(tmp_path, f"w{i}", f"Writer {i}.") for i in range(4)]
    outcomes: list[str] = []
    lock = threading.Lock()

    def writer(source: Path) -> None:
        with psycopg.connect(URL, autocommit=True) as connection:
            try:
                save_version(
                    connection, store, link, package.id, source, AUTHOR, base_number=1
                )
                result = "saved"
            except PackageStoreError as error:
                result = error.code
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=writer, args=(source,)) for source in folders]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert sorted(outcomes) == [
        "saved",
        "version_conflict",
        "version_conflict",
        "version_conflict",
    ]
    assert count(db, "package_version") == 2
    assert isinstance(package.id, UUID)


@needs_database
def test_a_stored_zip_that_no_longer_matches_its_hash_is_not_handed_out(
    db: Any, course: Any, tmp_path: Path
) -> None:
    # The hash is stored for this: a zip changed on disk must not be exported or unpacked, and the
    # mentor must not be told to upload a file they never uploaded.
    link = course(db)
    store = LocalStore(tmp_path / "store")
    package = create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    assert package.current is not None
    (tmp_path / "store" / package.current.storage_path).write_bytes(b"not a zip")
    target = tmp_path / "out.zip"
    with pytest.raises(PackageStoreError) as caught:
        export_version(db, store, link, package.id, target)
    assert caught.value.code == "storage_failed"
    assert caught.value.message == messages.STORE_CONTENT_CHANGED
    assert not target.exists()  # the changed file is not left where it could be used
    with pytest.raises(PackageStoreError) as unpacked:
        unpack_version(db, store, link, package.id, tmp_path / "back")
    assert unpacked.value.code == "storage_failed"
    assert not (tmp_path / "back").exists()


@needs_database
def test_a_failure_reading_back_a_saved_package_does_not_say_nothing_was_saved(
    db: Any, course: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    link = course(db)
    store = LocalStore(tmp_path / "store")

    def unreadable(*args: Any, **kwargs: Any) -> Any:
        raise PackageStoreError("database_unavailable", messages.STORE_DATABASE_FAILED)

    monkeypatch.setattr("studio.package_store.get_package", unreadable)
    with pytest.raises(PackageStoreError) as caught:
        create_package(db, store, link, "intro-course", folder(tmp_path), AUTHOR)
    assert caught.value.code == "read_failed"
    assert caught.value.message == messages.STORE_READBACK_FAILED
    assert "nothing was saved" not in caught.value.message.lower()
    assert (
        count(db, "package") == 1 and count(db, "package_version") == 1
    )  # it was saved

    monkeypatch.undo()
    package = list_packages(db, link)[0]
    monkeypatch.setattr("studio.package_store._find_version", unreadable)
    with pytest.raises(PackageStoreError) as second:
        save_version(
            db,
            store,
            link,
            package.id,
            folder(tmp_path, "two", change="a second version"),
            AUTHOR,
            base_number=1,
        )
    assert second.value.code == "read_failed"
    assert count(db, "package_version") == 2  # also saved


@pytest.mark.parametrize(
    ("slug", "good"),
    [
        ("intro-course", True),
        ("a", True),
        ("a1-b2-c3", True),
        ("x" * 100, True),
        ("x" * 101, False),  # a length the table does not check
        ("", False),
        ("Upper", False),
        ("a--b", False),
        ("-a", False),
        ("a-", False),
        ("a b", False),
        ("a_b", False),
        ("a/b", False),
        ("a\n", False),  # `$` would let a trailing newline through; fullmatch does not
    ],
)
def test_the_slug_rule_is_the_b1_form_with_a_length_limit(
    slug: str, good: bool
) -> None:
    from studio.package_store import valid_slug

    assert valid_slug(slug) is good
