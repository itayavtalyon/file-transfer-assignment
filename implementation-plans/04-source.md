# Implementation Plan 04: Source Program (`src/source/`)

## Scope
Implement the `source` CLI and UDP protocol state machine (`python -m source`).

## Owned Files
- `src/source/__init__.py`
- `src/source/__main__.py`
- `src/source/sender.py`
- `tests/test_source.py`

## Dependencies
- `src/lib/crypto.py` (Plan 01)
- `src/lib/protocol.py` (Plan 02)
- `src/lib/manifest.py` (Plan 03)

## Public Interface
- `run_source(source_dir: Path, max_message_size: int, group_data_packets: int, secret: bytes, bind_addr: tuple[str, int], peer_addr: tuple[str, int], stderr: TextIO) -> int`
- `main() -> int` (reads `SOURCE_DIR` defaulting to `/source`, `TRANSPORTER_MAX_MESSAGE_SIZE`, `GROUP_DATA_PACKETS`, `TRANSFER_SECRET`; binds `0.0.0.0:9200`; sends to `transporter:7000`).

## Decided Requirements
- Validate `SOURCE_DIR` is an existing directory (`error: SOURCE_DIR is not a directory`, exit 1).
- Handshake first: repeat type 1 every 1 s until a valid type 2 arrives, then derive keys.
- Then scan the directory in a thread. Send type 3 every 1 s, each time with a new control counter, until the first authenticated ACK, REPAIR, or completion. The idle timeout does not run during the scan.
- Read the stream from disk while sending. Slice it into `P = D - 40` byte chunks (zero-pad the final chunk). Encrypt each packet once.
- Window: `window_groups(max_message_size, group_data_packets)` groups in flight. Release the packets of a group on its ACK.
- Send a group in flight again after 0.2 s in which no packet of that group was sent. Answer REPAIR for groups in flight, and drop REPAIR for any other group.
- Every control datagram takes a new 4-byte control counter; overflow prints `error: control counter overflow` and exits 1.
- Idle timeout: 30 s, reset only by the first valid handshake reply and by an ACK that is new (an unacknowledged group, or a higher control counter than every earlier ACK); on expiry print `error: idle timeout` and exit 1.
- Completion: accept authenticated type 8 only if the 32-byte payload matches the SHA-256 of the sent manifest bytes; drop mismatches; on match send type 9 ten times, 0.1 s apart, and exit 0.
- Treat an `OSError` from `sendto` as a lost datagram. Resolve `transporter` again every 1 s until the idle timeout.
- A file that is shorter than its manifest size prints `error: source file changed: <path>` and exits 1.

## Must-Pass Tests (`tests/test_source.py`)
1. Missing or non-directory `SOURCE_DIR` exits 1 with `error: SOURCE_DIR is not a directory`.
2. Handshake retries until reply; confirmations continue during a slow scan, each with a higher counter.
3. No more groups than the window are in flight; an unacknowledged group is resent after 0.2 s; REPAIR for a group in flight resends only the requested packets; REPAIR for a released group is dropped.
4. Completion with wrong manifest hash is dropped; completion with matching hash sends ten completion acks and exits 0.
5. Idle timeout triggers exit 1 with `error: idle timeout` and is not reset by duplicates.
6. An unresolvable peer name and a failing `sendto` end in `error: idle timeout`, not in a traceback.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts had to change, and the code now does this:

- `_build_stream_bytes` and `_build_groups` hold the whole transfer in memory. Replace them with a generator that yields one encrypted group at a time.
- The main loop has one `current_group`. Replace it with a dictionary of groups in flight, each with the time of its last send.
- The scan runs before the handshake. Move it after the handshake, into a thread.
