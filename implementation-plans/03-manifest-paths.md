# Implementation Plan 03: Manifest, Paths, and Byte Stream (`src/lib/manifest.py`)

## Scope
Implement source directory scanning, path safety validation, temporary `.partial` naming and collision checks, UTF-8 JSON manifest encoding and strict validation, and stream slicing/padding.

## Owned Files
- `src/lib/manifest.py`
- `tests/test_manifest.py`

## Dependencies
- None (standalone; Python 3.12 stdlib only).

## Public Interface
- `@dataclass(frozen=True) class ManifestEntry: path: str; entry_type: Literal["file", "dir"]; size: int; file_id: int | None = None; sha256: str | None = None`
- `@dataclass(frozen=True) class Manifest: entries: tuple[ManifestEntry, ...]`
- `validate_relative_path(path: str) -> None` (raises `PathError` with `error: unsafe path: <path>`)
- `temporary_path_for(rel_path: str) -> str` (appends `.partial` once; if `rel_path` already ends in `.partial`, appending `.partial` once yields `...partial.partial`)
- `scan_source_directory(source_dir: Path, warn: Callable[[str], None]) -> tuple[Manifest, bytes]`
  - Skips symlinks and special files, calling `warn(f"warning: skipped {rel_path}")`.
  - Rejects paths ending in `.partial.partial` (`error: source path ends with .partial.partial: <path>`).
  - Rejects temporary-path collisions with any source path (`error: temporary path collides with source path: <path>`).
  - Sorts paths by Unicode code point (`sorted`), assigns file IDs `1..N`, computes SHA-256 hex digests, returns `(Manifest, manifest_json_bytes)`.
- `encode_manifest(manifest: Manifest) -> bytes`
- `decode_and_validate_manifest(manifest_bytes: bytes, total_stream_capacity: int, data_payload_size: int) -> Manifest`
  - Rejects duplicate JSON keys, non-UTF-8, invalid JSON, booleans in `size`/`id`, extra/missing keys, bad `type`, bad `sha256`, non-sequential/unsorted IDs, file/dir path conflicts, unsafe paths, and stream length mismatch with `error: manifest is invalid`.
- `build_stream_prefix(manifest_bytes: bytes) -> bytes` (4-byte big-endian length + `manifest_bytes`)
- `compute_file_ranges(manifest: Manifest, manifest_bytes_len: int) -> list[FileByteRange]`

## Must-Pass Tests (`tests/test_manifest.py`)
1. Path validation rejects empty string, leading `/`, trailing `/`, `//`, `.`, `..`, and duplicates with exact error text.
2. `temporary_path_for("a.txt") == "a.txt.partial"` and `temporary_path_for("a.partial") == "a.partial.partial"`.
3. `scan_source_directory` skips symlinks with `warning: skipped <path>`, includes empty directories and empty files, preserves spaces and non-ASCII names, rejects `.partial.partial`, and rejects `X` + `X.partial` collisions with exact error text.
4. `decode_and_validate_manifest` rejects every invalid case from Q102 A, Q106 A, Q110 A, Q113 A, and Q118 A with `error: manifest is invalid`.
5. `compute_file_ranges` maps stream offsets accurately across zero-byte files, multi-file packets, and trailing zero padding.
