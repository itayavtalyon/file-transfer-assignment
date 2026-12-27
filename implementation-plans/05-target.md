# Implementation Plan 05: Target Program (`src/target/`)

## Scope
Implement the `target` CLI and UDP protocol state machine (`python -m target`).

## Owned Files
- `src/target/__init__.py`
- `src/target/__main__.py`
- `src/target/receiver.py`
- `tests/test_target.py`

## Dependencies
- `src/lib/crypto.py` (Plan 01)
- `src/lib/protocol.py` (Plan 02)
- `src/lib/manifest.py` (Plan 03)

## Public Interface
- `run_target(output_dir: Path, max_message_size: int, secret: bytes, bind_addr: tuple[str, int], peer_addr: tuple[str, int], stderr: TextIO) -> int`
- `main() -> int` (reads `OUTPUT_DIR` defaulting to `/output`, `TRANSPORTER_MAX_MESSAGE_SIZE`, `TRANSFER_SECRET`; binds `0.0.0.0:9100`; sends to `transporter:8000`).

## Decided Requirements
- Validate/create `OUTPUT_DIR`: if path exists and is not a directory, print `error: OUTPUT_DIR is not a directory` and exit 1; if missing, create with missing parents, or on failure print `error: OUTPUT_DIR cannot be created` and exit 1.
- Session lock: accept first valid Handshake (type 1), drop Handshakes with any other `session_id`; repeat type 2 every 1 s until authenticated type 3 or type 4 arrives.
- Group reception: store verified data packets and check packets; if exactly 1 data packet is missing and check packet is present, rebuild via XOR and authenticate; when group is complete send ACK(g) every 1 s until next group arrives; when packets are missing and cannot be rebuilt, send one REPAIR batch at a time (repeating every 1 s with same control counter until all named indexes arrive/rebuild, then next batch).
- Manifest handling: once manifest packets arrive, parse and validate; if invalid, discard manifest bytes and send REPAIR for manifest packets once; if still invalid, delete temporary files, print `error: manifest is invalid`, and exit 1.
- Directory and file writing: upon accepting manifest, create all directories (including empty ones); write file bytes to temporary `.partial` path; when complete, verify SHA-256 and atomically replace final path; on mismatch, retry file packets via REPAIR once; on second mismatch, delete temporary files, print `error: file hash mismatch: <path>`, and exit 1.
- On any failure, delete temporary files and leave already-finalized files/directories intact.
- Completion: once all directories exist and all files match SHA-256 and are renamed, repeat type 8 (manifest SHA-256) every 1 s until type 9 arrives (exit 0) or 30 s elapse (print `warning: completion acknowledgement not received` to stderr and exit 0).

## Must-Pass Tests (`tests/test_target.py`)
1. `OUTPUT_DIR` creation, file-at-path error, and cannot-create error produce exact error strings and exit 1.
2. Single-packet loss in a group is rebuilt using XOR parity without REPAIR.
3. Multi-packet loss sends one REPAIR batch at a time and advances to next batch only after first batch is resolved.
4. Invalid manifest triggers one REPAIR retry and exits 1 with `error: manifest is invalid` if still invalid.
5. Corrupted file triggers one REPAIR retry; second mismatch deletes temporary files, leaves completed files intact, prints `error: file hash mismatch: <path>`, and exits 1.
6. Completion exits 0 on completion ack, or exits 0 with `warning: completion acknowledgement not received` after 30 s.
