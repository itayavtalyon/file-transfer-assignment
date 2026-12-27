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
- Group reception: store verified data packets and the latest check packet; if exactly 1 data packet is missing and a check packet is present, rebuild via XOR and authenticate; if that fails, discard the check packet.
- Drop any packet whose `group_index` is 2048 or more above the lowest incomplete group.
- ACK: send ACK(g) when group `g` becomes complete, and again for each later packet of a complete group.
- Repeat the last ACK every 1 s while creating directories and files, and count each created entry as progress.
- REPAIR: each incomplete group with at least one packet has its own timer. Send the first REPAIR after 0.1 s without a new packet of that group, then every 0.2 s with the indexes missing at that moment.
- Pass complete groups to the stream reader in group order, and release them.
- Manifest handling: parse and validate the manifest once; if it is invalid, print `error: manifest is invalid` and exit 1.
- Directory and file writing: on accepting the manifest, create all directories; write the current file to the one temporary file in the output root and hash the same bytes; at the end of the file, atomically replace the final path, or print `error: file hash mismatch: <path>` and exit 1.
- An `OSError` while creating a directory or writing prints `error: cannot write output: <path>` and exits 1.
- Every control datagram takes a new 4-byte control counter.
- Idle timeout: 30 s, reset only by the first valid handshake, a confirmation with a higher counter than before, or a new authenticated data packet.
- Treat an `OSError` from `sendto` as a lost datagram. Resolve `transporter` again every 1 s until the idle timeout.
- On any failure, delete temporary files and leave already-finalized files/directories intact.
- Completion: once all directories exist and all files match SHA-256 and are renamed, repeat type 8 (manifest SHA-256) every 1 s until type 9 arrives (exit 0) or 30 s elapse (print `warning: completion acknowledgement not received` to stderr and exit 0).

## Must-Pass Tests (`tests/test_target.py`)
1. `OUTPUT_DIR` creation, file-at-path error, and cannot-create error produce exact error strings and exit 1.
2. Single-packet loss in a group is rebuilt using XOR parity without REPAIR.
3. Multi-packet loss sends a REPAIR that lists the missing indexes, and groups that arrive out of order are written in order.
4. A packet for a complete group is answered with another ACK.
5. An invalid manifest exits 1 with `error: manifest is invalid`. A file hash mismatch deletes the temporary file, leaves completed files intact, prints `error: file hash mismatch: <path>`, and exits 1.
6. Completion exits 0 on completion ack, or exits 0 with `warning: completion acknowledgement not received` after 30 s.
7. A forged check packet does not change the output, and the transfer still completes.
8. Files named `a`, `a.partial`, `.partial`, and a 255-byte name arrive intact.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts had to change, and the code now does this:

- `groups` keeps the whole transfer in memory, and `_read_stream_slice` joins a whole file in memory. Replace both with the in-order stream reader.
- `_try_parse_manifest_and_files` runs for every data packet. It loops over every file, and it validates the whole manifest again after the last group arrives. That cost grows with packets times files. The in-order stream reader removes it.
- Remove `manifest_retried`, `retried_files`, `pending_repairs`, and `_discard_packet_range`.
- `target` sends no ACK for the last group today. It must send one, because `source` releases a group on its ACK.
