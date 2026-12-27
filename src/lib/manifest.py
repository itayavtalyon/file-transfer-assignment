from __future__ import annotations

import hashlib
import json
import os
import re
import stat
import struct
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

_HEX64_RE = re.compile(r"[0-9a-f]{64}")


class PathError(Exception):
    """Raised when a relative path is unsafe."""


class ManifestError(Exception):
    """Raised when scanning or validating a manifest fails."""


@dataclass(frozen=True)
class ManifestEntry:
    path: str
    entry_type: Literal["file", "dir"]
    size: int
    file_id: int | None = None
    sha256: str | None = None


@dataclass(frozen=True)
class Manifest:
    entries: tuple[ManifestEntry, ...]


def validate_relative_path(path: str) -> None:
    if not path or path.startswith("/"):
        raise PathError(f"error: unsafe path: {path}")
    segments = path.split("/")
    for seg in segments:
        if seg in ("", ".", ".."):
            raise PathError(f"error: unsafe path: {path}")


def temporary_name(manifest: Manifest) -> str:
    """Name of the one temporary file in the output root. It never equals a manifest path."""
    paths = {entry.path for entry in manifest.entries}
    name = ".partial"
    while name in paths:
        name += ".partial"
    return name


def _size_and_sha256(path: Path) -> tuple[int, str]:
    hasher = hashlib.sha256()
    size = 0
    with path.open("rb") as fh:
        while chunk := fh.read(1024 * 1024):
            hasher.update(chunk)
            size += len(chunk)
    return size, hasher.hexdigest()


def scan_source_directory(
    source_dir: Path,
    warn: Callable[[str], None],
) -> tuple[Manifest, bytes]:
    raw_items: list[tuple[str, Literal["file", "dir"], Path]] = []

    pending = [(source_dir, "")]
    while pending:
        current, prefix = pending.pop()
        try:
            with os.scandir(current) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError as exc:
            raise ManifestError(f"error: cannot read source: {prefix or '.'}") from exc
        for dirent in entries:
            rel = f"{prefix}{dirent.name}"
            path = Path(dirent.path)
            try:
                mode = os.lstat(path).st_mode
            except OSError as exc:
                raise ManifestError(f"error: cannot read source: {rel}") from exc
            if stat.S_ISDIR(mode):
                raw_items.append((rel, "dir", path))
                pending.append((path, f"{rel}/"))
            elif stat.S_ISREG(mode):
                raw_items.append((rel, "file", path))
            else:
                warn(f"warning: skipped {rel}")

    raw_items.sort(key=lambda item: item[0])

    manifest_entries: list[ManifestEntry] = []
    next_file_id = 1
    for rel, kind, full_path in raw_items:
        if kind == "dir":
            manifest_entries.append(ManifestEntry(path=rel, entry_type="dir", size=0))
        else:
            try:
                size, digest = _size_and_sha256(full_path)
            except OSError as exc:
                raise ManifestError(f"error: cannot read source: {rel}") from exc
            manifest_entries.append(
                ManifestEntry(
                    path=rel,
                    entry_type="file",
                    size=size,
                    file_id=next_file_id,
                    sha256=digest,
                )
            )
            next_file_id += 1

    manifest = Manifest(entries=tuple(manifest_entries))
    return manifest, encode_manifest(manifest)


def encode_manifest(manifest: Manifest) -> bytes:
    entries_list: list[dict[str, object]] = []
    for entry in manifest.entries:
        if entry.entry_type == "dir":
            entries_list.append({"path": entry.path, "type": "dir", "size": 0})
        else:
            entries_list.append(
                {
                    "path": entry.path,
                    "type": "file",
                    "size": entry.size,
                    "id": entry.file_id,
                    "sha256": entry.sha256,
                }
            )
    payload = {"entries": entries_list}
    return json.dumps(payload, separators=(",", ":")).encode("utf-8")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for k, v in pairs:
        if k in obj:
            raise ManifestError("error: manifest is invalid")
        obj[k] = v
    return obj


def _is_strict_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def decode_and_validate_manifest(
    manifest_bytes: bytes,
    total_stream_capacity: int,
    data_payload_size: int,
) -> Manifest:
    try:
        text = manifest_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ManifestError("error: manifest is invalid") from exc

    try:
        raw_obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys)
    except (json.JSONDecodeError, ManifestError) as exc:
        raise ManifestError("error: manifest is invalid") from exc

    if not isinstance(raw_obj, dict) or set(raw_obj.keys()) != {"entries"}:
        raise ManifestError("error: manifest is invalid")
    raw_entries = raw_obj["entries"]
    if not isinstance(raw_entries, list):
        raise ManifestError("error: manifest is invalid")

    parsed: list[ManifestEntry] = []
    seen_paths: set[str] = set()
    file_paths: set[str] = set()
    expected_file_id = 1
    file_entries_in_order: list[ManifestEntry] = []
    total_file_bytes = 0

    for item in raw_entries:
        if not isinstance(item, dict):
            raise ManifestError("error: manifest is invalid")
        if "path" not in item or "type" not in item or "size" not in item:
            raise ManifestError("error: manifest is invalid")
        path = item["path"]
        entry_type = item["type"]
        size = item["size"]
        if not isinstance(path, str):
            raise ManifestError("error: manifest is invalid")
        try:
            validate_relative_path(path)
        except PathError as exc:
            raise ManifestError("error: manifest is invalid") from exc
        if path in seen_paths:
            raise ManifestError("error: manifest is invalid")
        seen_paths.add(path)

        if not _is_strict_int(size) or size < 0:
            raise ManifestError("error: manifest is invalid")

        if entry_type == "dir":
            if set(item.keys()) != {"path", "type", "size"} or size != 0:
                raise ManifestError("error: manifest is invalid")
            parsed.append(ManifestEntry(path=path, entry_type="dir", size=0))
        elif entry_type == "file":
            if set(item.keys()) != {"path", "type", "size", "id", "sha256"}:
                raise ManifestError("error: manifest is invalid")
            file_id = item["id"]
            sha256 = item["sha256"]
            if not _is_strict_int(file_id) or file_id != expected_file_id:
                raise ManifestError("error: manifest is invalid")
            if not isinstance(sha256, str) or not _HEX64_RE.fullmatch(sha256):
                raise ManifestError("error: manifest is invalid")
            entry = ManifestEntry(
                path=path,
                entry_type="file",
                size=size,
                file_id=file_id,
                sha256=sha256,
            )
            parsed.append(entry)
            file_entries_in_order.append(entry)
            file_paths.add(path)
            expected_file_id += 1
            total_file_bytes += size
        else:
            raise ManifestError("error: manifest is invalid")

    # Verify file IDs are in sorted path order
    if [e.path for e in file_entries_in_order] != sorted(e.path for e in file_entries_in_order):
        raise ManifestError("error: manifest is invalid")

    # Verify no path has a file as an ancestor (file/dir conflict)
    for p in seen_paths:
        parts = p.split("/")
        for i in range(1, len(parts)):
            ancestor = "/".join(parts[:i])
            if ancestor in file_paths:
                raise ManifestError("error: manifest is invalid")

    real_stream_len = 4 + len(manifest_bytes) + total_file_bytes
    if real_stream_len > total_stream_capacity:
        raise ManifestError("error: manifest is invalid")
    if total_stream_capacity - real_stream_len >= data_payload_size:
        raise ManifestError("error: manifest is invalid")

    return Manifest(entries=tuple(parsed))


def build_stream_prefix(manifest_bytes: bytes) -> bytes:
    return struct.pack("!I", len(manifest_bytes)) + manifest_bytes
