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
- Scan directory, build byte stream, slice into `P = max_message_size - 40` byte chunks (zero-pad final chunk), group into `GROUP_DATA_PACKETS` data packets + 1 check packet, retain all encrypted data and check packets until exit.
- Handshake: repeat type 1 every 1 s until valid type 2 arrives; derive keys; send type 3 (confirmation) and repeat type 3 every 1 s with same control counter until authenticated ACK, REPAIR, or completion arrives.
- Group transfer: send current group; if no ACK/REPAIR for 1 s, resend current group every 1 s; answer REPAIR for any group `1..total_groups`; advance on ACK for current group.
- Control counter starts at 1; overflow at 65536 prints `error: control counter overflow` and exits 1.
- Idle timeout: 30 s, reset only by new authenticated packets (duplicates do not reset); on expiry print `error: idle timeout` and exit 1.
- Completion: accept authenticated type 8 only if 32-byte payload matches SHA-256 of sent manifest bytes; drop mismatches; on match send type 9 and exit 0.

## Must-Pass Tests (`tests/test_source.py`)
1. Missing or non-directory `SOURCE_DIR` exits 1 with `error: SOURCE_DIR is not a directory`.
2. Handshake retries until reply; confirmation retries until ACK/REPAIR/completion.
3. Whole-group resend triggers after 1 s without ACK/REPAIR; REPAIR for an earlier group resends requested packets.
4. Completion with wrong manifest hash is dropped; completion with matching hash sends completion ack and exits 0.
5. Idle timeout triggers exit 1 with `error: idle timeout` and is not reset by duplicates.
