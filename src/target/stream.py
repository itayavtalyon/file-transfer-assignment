from __future__ import annotations

import contextlib
import hashlib
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import BinaryIO

from lib.manifest import (
    ManifestEntry,
    ManifestError,
    decode_and_validate_manifest,
    temporary_name,
)

LENGTH_SIZE = 4
WRITE_BUFFER_BYTES = 256 * 1024
MANIFEST_INVALID = "error: manifest is invalid"


class TargetError(Exception):
    """A failure that ends the run. Its text is the line for stderr."""


@contextlib.contextmanager
def _writing(path: str) -> Iterator[None]:
    try:
        yield
    except (OSError, ValueError) as exc:  # ValueError: a name this file system cannot encode
        raise TargetError(f"error: cannot write output: {path}") from exc


class _OpenFile:
    """The file that is being written, in the temporary file until its digest is checked."""

    def __init__(self, output_dir: Path, temp_path: Path, entry: ManifestEntry) -> None:
        self._final_path = output_dir / entry.path
        self._temp_path = temp_path
        self._entry = entry
        self._hasher = hashlib.sha256()
        self.remaining = entry.size
        with _writing(entry.path):
            temp_path.unlink(missing_ok=True)
            self._handle: BinaryIO = temp_path.open("xb", buffering=WRITE_BUFFER_BYTES)

    def write(self, chunk: memoryview) -> None:
        with _writing(self._entry.path):
            self._handle.write(chunk)
        self._hasher.update(chunk)
        self.remaining -= len(chunk)

    def finish(self) -> None:
        path = self._entry.path
        with _writing(path):
            self._handle.close()
        if self._hasher.hexdigest() != self._entry.sha256:
            raise TargetError(f"error: file hash mismatch: {path}")
        with _writing(path):
            os.replace(self._temp_path, self._final_path)

    def discard(self) -> None:
        with contextlib.suppress(OSError):
            self._handle.close()
        with contextlib.suppress(OSError):
            self._temp_path.unlink(missing_ok=True)


class StreamWriter:
    """Rebuilds the directory from the byte stream, which must be fed in order."""

    def __init__(
        self,
        output_dir: Path,
        capacity: int,
        data_payload_size: int,
        on_entry: Callable[[], None] = lambda: None,
    ) -> None:
        """`on_entry` is called after each directory and file, which can take long in a row."""
        self._on_entry = on_entry
        self._output_dir = output_dir
        self._capacity = capacity
        self._data_payload_size = data_payload_size
        self._prefix = bytearray()
        self._files: Iterator[ManifestEntry] = iter(())
        self._temp_path = output_dir
        self._current: _OpenFile | None = None
        self.manifest_sha256: bytes | None = None

    def feed(self, data: bytes) -> None:
        view = memoryview(data)
        if self.manifest_sha256 is None:
            view = self._feed_manifest(data)
        while view and self._current is not None:
            chunk = view[: self._current.remaining]
            self._current.write(chunk)
            view = view[len(chunk) :]
            if self._current.remaining == 0:
                self._current.finish()
                self._open_next_file()

    def finish(self) -> bytes:
        """Return the manifest digest, or fail when the stream ended too early."""
        if self.manifest_sha256 is None or self._current is not None:
            raise TargetError(MANIFEST_INVALID)
        return self.manifest_sha256

    def close(self) -> None:
        if self._current is not None:
            self._current.discard()
            self._current = None

    def _feed_manifest(self, data: bytes) -> memoryview:
        """Collect the manifest and return the bytes that follow it."""
        self._prefix += data
        if len(self._prefix) < LENGTH_SIZE:
            return memoryview(b"")
        end = LENGTH_SIZE + int.from_bytes(self._prefix[:LENGTH_SIZE])
        if end > self._capacity:
            raise TargetError(MANIFEST_INVALID)
        if len(self._prefix) < end:
            return memoryview(b"")
        rest = bytes(self._prefix[end:])
        self._accept_manifest(bytes(self._prefix[LENGTH_SIZE:end]))
        self._prefix.clear()
        return memoryview(rest)

    def _accept_manifest(self, manifest_bytes: bytes) -> None:
        try:
            manifest = decode_and_validate_manifest(
                manifest_bytes, self._capacity, self._data_payload_size
            )
        except (ManifestError, ValueError, RecursionError) as exc:
            raise TargetError(MANIFEST_INVALID) from exc
        self.manifest_sha256 = hashlib.sha256(manifest_bytes).digest()
        for entry in manifest.entries:
            if entry.entry_type == "dir":
                with _writing(entry.path):
                    (self._output_dir / entry.path).mkdir(exist_ok=True)
                self._on_entry()
        self._temp_path = self._output_dir / temporary_name(manifest)
        self._files = (entry for entry in manifest.entries if entry.entry_type == "file")
        self._open_next_file()

    def _open_next_file(self) -> None:
        self._current = None
        for entry in self._files:
            self._current = _OpenFile(self._output_dir, self._temp_path, entry)
            if entry.size > 0:
                return
            self._current.finish()
            self._current = None
            self._on_entry()
