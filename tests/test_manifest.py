from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from lib.manifest import (
    Manifest,
    ManifestEntry,
    ManifestError,
    PathError,
    compute_file_ranges,
    decode_and_validate_manifest,
    encode_manifest,
    scan_source_directory,
    temporary_name,
    validate_relative_path,
)


def test_validate_relative_path_rejects_unsafe() -> None:
    validate_relative_path("a/b c/שלום.txt")
    for bad in ["", "/abs", "a/", "a//b", ".", "a/./b", "..", "a/../b"]:
        with pytest.raises(PathError, match=r"^error: unsafe path: "):
            validate_relative_path(bad)


def test_temporary_name_avoids_manifest_paths() -> None:
    assert temporary_name(Manifest(entries=())) == ".partial"
    taken = Manifest(entries=(ManifestEntry(".partial", "dir", 0),))
    assert temporary_name(taken) == ".partial.partial"


def test_scan_source_directory_handles_empty_dirs_unicode_symlinks(tmp_path: Path) -> None:
    (tmp_path / "empty_dir").mkdir()
    (tmp_path / "sub dir").mkdir()
    (tmp_path / "sub dir" / "שלום.txt").write_bytes(b"hello")
    (tmp_path / "zero.bin").write_bytes(b"")
    (tmp_path / "link.txt").symlink_to(tmp_path / "zero.bin")

    warnings: list[str] = []
    manifest, raw = scan_source_directory(tmp_path, warnings.append)

    assert warnings == ["warning: skipped link.txt"]
    paths = [e.path for e in manifest.entries]
    assert paths == sorted(paths)
    assert paths == ["empty_dir", "sub dir", "sub dir/שלום.txt", "zero.bin"]

    files = [e for e in manifest.entries if e.entry_type == "file"]
    assert [f.file_id for f in files] == [1, 2]
    assert files[0].sha256 == hashlib.sha256(b"hello").hexdigest()
    assert files[1].size == 0

    total_real = 4 + len(raw) + 5
    decoded = decode_and_validate_manifest(raw, total_real + 7, 100)
    assert decoded == manifest


def test_scan_accepts_partial_names(tmp_path: Path) -> None:
    for name in ("a", "a.partial", "a.partial.partial", "x" * 255):
        (tmp_path / name).write_bytes(b"1")
    manifest, _ = scan_source_directory(tmp_path, lambda _: None)
    assert len(manifest.entries) == 4


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read every file")
def test_scan_stops_on_unreadable_entries(tmp_path: Path) -> None:
    locked = tmp_path / "locked"
    locked.write_bytes(b"1")
    locked.chmod(0)
    with pytest.raises(ManifestError, match=r"^error: cannot read source: locked$"):
        scan_source_directory(tmp_path, lambda _: None)


def test_manifest_carries_names_that_are_not_utf8() -> None:
    path = os.fsdecode(b"bad-\xff")
    manifest = Manifest(entries=(ManifestEntry(path, "dir", 0),))
    raw = encode_manifest(manifest)
    assert decode_and_validate_manifest(raw, 4 + len(raw), 100) == manifest


def test_decode_manifest_rejects_invalid_cases() -> None:
    valid_sha = hashlib.sha256(b"abc").hexdigest()
    valid_obj = {
        "entries": [
            {"path": "a.txt", "type": "file", "size": 3, "id": 1, "sha256": valid_sha},
        ]
    }
    valid_raw = json.dumps(valid_obj).encode("utf-8")
    assert decode_and_validate_manifest(valid_raw, 4 + len(valid_raw) + 3, 100).entries[0].size == 3

    invalid_payloads: list[bytes] = [
        b"\xff\xfe",  # non-UTF-8
        b"{not json",
        b'{"entries": [], "entries": []}',  # duplicate key
        b'{"entries": [], "extra": 1}',  # extra top-level key
        b'{"entries": "not-a-list"}',
        json.dumps({"entries": [{"path": "d", "type": "dir", "size": 1}]}).encode(),
        json.dumps({"entries": [{"path": "d", "type": "dir", "size": 0, "id": 1}]}).encode(),
        json.dumps(
            {"entries": [{"path": "a", "type": "file", "size": True, "id": 1, "sha256": valid_sha}]}
        ).encode(),  # bool size
        json.dumps(
            {"entries": [{"path": "a", "type": "file", "size": 3, "id": True, "sha256": valid_sha}]}
        ).encode(),  # bool id
        json.dumps(
            {
                "entries": [
                    {"path": "a", "type": "file", "size": 3, "id": 1, "sha256": valid_sha.upper()}
                ]
            }
        ).encode(),  # uppercase hex
        json.dumps(
            {
                "entries": [
                    {"path": "a", "type": "file", "size": 3, "id": 1, "sha256": valid_sha, "x": 1}
                ]
            }
        ).encode(),  # extra entry key
        json.dumps(
            {
                "entries": [
                    {"path": "a", "type": "dir", "size": 0},
                    {"path": "a", "type": "file", "size": 3, "id": 1, "sha256": valid_sha},
                ]
            }
        ).encode(),  # file & dir conflict
    ]
    for bad in invalid_payloads:
        with pytest.raises(ManifestError, match=r"^error: manifest is invalid$"):
            decode_and_validate_manifest(bad, 4 + len(bad) + 3, 100)

    # Stream capacity too small or too much padding (>= data_payload_size)
    with pytest.raises(ManifestError, match=r"^error: manifest is invalid$"):
        decode_and_validate_manifest(valid_raw, 4 + len(valid_raw) + 2, 100)
    with pytest.raises(ManifestError, match=r"^error: manifest is invalid$"):
        decode_and_validate_manifest(valid_raw, 4 + len(valid_raw) + 3 + 100, 100)


def test_compute_file_ranges() -> None:
    sha = "0" * 64
    manifest = Manifest(
        entries=(
            ManifestEntry("dir", "dir", 0),
            ManifestEntry("dir/a", "file", 0, 1, sha),
            ManifestEntry("dir/b", "file", 5, 2, sha),
            ManifestEntry("dir/c", "file", 3, 3, sha),
        )
    )
    raw = encode_manifest(manifest)
    ranges = compute_file_ranges(manifest, len(raw))
    base = 4 + len(raw)
    assert [(r.entry.path, r.start, r.end) for r in ranges] == [
        ("dir/a", base, base),
        ("dir/b", base, base + 5),
        ("dir/c", base + 5, base + 8),
    ]
