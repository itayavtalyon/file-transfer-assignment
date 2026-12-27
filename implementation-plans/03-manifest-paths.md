# Implementation Plan 03: Manifest, Paths, and Byte Stream (`src/lib/manifest.py`)

## Scope
Implement source directory scanning, path safety validation, the temporary file name, UTF-8 JSON manifest encoding and strict validation, and stream slicing/padding.

## Owned Files
- `src/lib/manifest.py`
- `tests/test_manifest.py`

## Dependencies
- None (standalone; Python 3.12 stdlib only).

## Public Interface
- `@dataclass(frozen=True) class ManifestEntry: path: str; entry_type: Literal["file", "dir"]; size: int; file_id: int | None = None; sha256: str | None = None`
- `@dataclass(frozen=True) class Manifest: entries: tuple[ManifestEntry, ...]`
- `validate_relative_path(path: str) -> None` (raises `PathError` with `error: unsafe path: <path>`)
- `temporary_name(manifest: Manifest) -> str` (starts with `.partial`, and appends `.partial` while the name equals a manifest path)
- `scan_source_directory(source_dir: Path, warn: Callable[[str], None]) -> tuple[Manifest, bytes]`
  - Skips symlinks and special files, calling `warn(f"warning: skipped {rel_path}")`.
  - Raises `ManifestError` with `error: cannot read source: <path>` when a directory, a file, or its metadata cannot be read.
  - Sorts paths by Unicode code point (`sorted`), assigns file IDs `1..N`, computes SHA-256 hex digests, returns `(Manifest, manifest_json_bytes)`.
- `encode_manifest(manifest: Manifest) -> bytes` (`ensure_ascii=True`)
- `decode_and_validate_manifest(manifest_bytes: bytes, total_stream_capacity: int, data_payload_size: int) -> Manifest`
  - Rejects duplicate JSON keys, non-UTF-8, invalid JSON, booleans in `size`/`id`, extra/missing keys, bad `type`, bad `sha256`, non-sequential/unsorted IDs, file/dir path conflicts, unsafe paths, and stream length mismatch with `error: manifest is invalid`.
- `build_stream_prefix(manifest_bytes: bytes) -> bytes` (4-byte big-endian length + `manifest_bytes`)
- `compute_file_ranges(manifest: Manifest, manifest_bytes_len: int) -> list[FileByteRange]`

## Must-Pass Tests (`tests/test_manifest.py`)
1. Path validation rejects empty string, leading `/`, trailing `/`, `//`, `.`, `..`, and duplicates with exact error text.
2. `temporary_name` returns `.partial`, and returns `.partial.partial` when the manifest holds the path `.partial`.
3. `scan_source_directory` skips symlinks with `warning: skipped <path>`, includes empty directories and empty files, preserves spaces and non-ASCII names, accepts `X` together with `X.partial` and `X.partial.partial`, and stops on an unreadable file with exact error text.
4. `decode_and_validate_manifest` rejects every invalid case from Q102 A, Q106 A, Q110 A, Q113 A, and Q118 A with `error: manifest is invalid`.
5. `compute_file_ranges` maps stream offsets accurately across zero-byte files, multi-file packets, and trailing zero padding.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts must change:

- Replace `temporary_path_for` with `temporary_name`. Remove the two `.partial` refusals.
- `scan_source_directory` skips an entry when `lstat` fails, so `source` could exit 0 with a missing file. It must raise `error: cannot read source: <path>`. An `OSError` from `scandir`, `stat`, or `open` must do the same.
- `encode_manifest` uses `ensure_ascii=False`, so a file name that is not valid UTF-8 ends in a traceback. Use `ensure_ascii=True`. Add a round-trip test for a path with a surrogate escape.
- `decode_and_validate_manifest` keeps its interface. `target` calls it once, with `total_stream_capacity = total_groups * G * P`, and with `data_payload_size = P` when `total_groups` is 1, or `G * P` when it is more.
