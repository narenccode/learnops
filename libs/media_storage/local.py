"""The local-folder backend (PRD FR-V-12).

Writes go to a temporary file inside the store and are moved into place in one step, so a reader
never sees half a file and a failed write leaves the old content (PRD C4.5).
"""

import os
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

from media_storage import messages
from media_storage.base import (
    DEFAULT_READ_LIMIT,
    LOCAL_TEMP_SEGMENT,
    InvalidKeyError,
    NotFoundError,
    StorageError,
    check_key,
    check_prefix,
)

CHUNK_BYTES = 1024 * 1024


class LocalStore:
    def __init__(self, root: Path | str) -> None:
        self._root = Path(root)
        self._root.mkdir(parents=True, exist_ok=True)
        self._real_root = self._root.resolve()
        self._temp = self._real_root / LOCAL_TEMP_SEGMENT

    # -- helpers ---------------------------------------------------------------------------

    def _path(self, key: str) -> Path:
        """The file for a key, refused if a symlink would take it outside the root."""
        path = self._real_root.joinpath(*key.split("/"))
        if not path.resolve().is_relative_to(self._real_root):
            raise InvalidKeyError(messages.KEY_INVALID)
        return path

    def _temp_path(self) -> Path:
        self._temp.mkdir(exist_ok=True)
        return self._temp / uuid.uuid4().hex

    @staticmethod
    def _fail(error: OSError) -> StorageError:
        # The class name only: the text of an operating-system error holds paths.
        return StorageError(messages.LOCAL_FAILED.format(error=type(error).__name__))

    # -- writes ----------------------------------------------------------------------------

    def _write_atomically(self, key: str, fill: Callable[[BinaryIO], object]) -> None:
        destination = self._path(key)
        temp = self._temp_path()
        try:
            with temp.open("wb") as handle:
                fill(handle)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(temp, destination)
        except OSError as error:
            raise self._fail(error) from None
        finally:
            temp.unlink(missing_ok=True)

    def put_bytes(self, key: str, data: bytes) -> None:
        self._write_atomically(check_key(key), lambda handle: handle.write(data))

    def put_file(self, key: str, source: Path) -> None:
        def copy(handle: BinaryIO) -> None:
            with Path(source).open("rb") as reader:
                shutil.copyfileobj(reader, handle, CHUNK_BYTES)

        self._write_atomically(check_key(key), copy)

    # -- reads -----------------------------------------------------------------------------

    def read_bytes(self, key: str, max_bytes: int = DEFAULT_READ_LIMIT) -> bytes:
        path = self._path(check_key(key))
        try:
            if path.stat().st_size > max_bytes:
                raise StorageError(messages.TOO_BIG_FOR_MEMORY.format(limit=max_bytes))
            return path.read_bytes()
        except FileNotFoundError:
            raise NotFoundError(messages.NOT_FOUND) from None
        except OSError as error:
            raise self._fail(error) from None

    def read_head(self, key: str, length: int) -> bytes:
        try:
            with self._path(check_key(key)).open("rb") as reader:
                return reader.read(max(length, 0))
        except FileNotFoundError:
            raise NotFoundError(messages.NOT_FOUND) from None
        except OSError as error:
            raise self._fail(error) from None

    def get_file(self, key: str, destination: Path) -> None:
        source = self._path(check_key(key))
        destination = Path(destination)
        temp = destination.with_name(f".{destination.name}.{uuid.uuid4().hex}.part")
        try:
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as reader, temp.open("wb") as writer:
                shutil.copyfileobj(reader, writer, CHUNK_BYTES)
            os.replace(temp, destination)
        except FileNotFoundError:
            raise NotFoundError(messages.NOT_FOUND) from None
        except OSError as error:
            raise self._fail(error) from None
        finally:
            temp.unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(check_key(key)).is_file()

    # -- changes ---------------------------------------------------------------------------

    def delete(self, key: str) -> None:
        try:
            self._path(check_key(key)).unlink(missing_ok=True)
        except OSError as error:
            raise self._fail(error) from None

    def move(self, source_key: str, destination_key: str) -> None:
        source = self._path(check_key(source_key))
        destination = self._path(check_key(destination_key))
        try:
            if not source.is_file():
                raise NotFoundError(messages.NOT_FOUND)
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
        except OSError as error:
            raise self._fail(error) from None

    def list_keys(self, prefix: str = "") -> list[str]:
        folder = self._path(check_prefix(prefix)) if prefix else self._real_root
        if not folder.is_dir():
            return []
        keys: list[str] = []
        # followlinks stays False: a symlinked folder is not walked, so nothing outside the root is listed.
        for current, folders, files in os.walk(folder):
            current_path = Path(current)
            if current_path == self._real_root:
                folders[:] = [name for name in folders if name != LOCAL_TEMP_SEGMENT]
            for name in files:
                path = current_path / name
                if path.is_symlink():
                    continue
                keys.append(path.relative_to(self._real_root).as_posix())
        return sorted(keys)
