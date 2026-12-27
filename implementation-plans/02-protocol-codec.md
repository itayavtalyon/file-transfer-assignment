# Implementation Plan 02: Protocol Codec and Parity (`src/lib/protocol.py`)

## Scope
Implement wire framing, header packing/unpacking, control payload encoding/decoding, XOR parity calculation and recovery, and configuration validation.

## Owned Files
- `src/lib/protocol.py`
- `tests/test_protocol.py`

## Dependencies
- None at runtime (can be tested independently of `src/lib/crypto.py`).

## Public Interface
- Constants:
  - `PROTOCOL_VERSION = 1`
  - `HANDSHAKE_SIZE = 74`
  - `HEADER_SIZE = 24`
  - `TAG_SIZE = 16`
  - `IDLE_TIMEOUT_SECONDS = 30.0`
  - `REPEAT_INTERVAL_SECONDS = 1.0` (handshake, confirmation, completion)
  - `GROUP_RESEND_SECONDS = 0.2`, `REPAIR_REPEAT_SECONDS = 0.2`, `REPAIR_DELAY_SECONDS = 0.1`
  - `MAX_WINDOW_DATA_PACKETS = 2048`, `MAX_WINDOW_BYTES = 2500000`, and `window_groups(max_message_size, group_data_packets) -> int`
  - `COMPLETION_ACK_COPIES = 10`, `COMPLETION_ACK_GAP_SECONDS = 0.1`
  - `MIN_MESSAGE_SIZE = 74`, `MAX_DATAGRAM_SIZE = 65507`
  - `DEFAULT_GROUP_DATA_PACKETS = 4`
  - `MAX_CONTROL_COUNTER = 4294967295`
- `class PacketType(IntEnum)`: `HANDSHAKE=1`, `HANDSHAKE_REPLY=2`, `HANDSHAKE_CONFIRM=3`, `DATA=4`, `CHECK=5`, `ACK=6`, `REPAIR=7`, `COMPLETION=8`, `COMPLETION_ACK=9`
- `@dataclass(frozen=True) class HandshakePacket: version: int; packet_type: PacketType; session_id: bytes; public_key: bytes; mac: bytes`
- `@dataclass(frozen=True) class PacketHeader: version: int; packet_type: PacketType; session_id: bytes; group_index: int; total_groups: int; message_index: int; total_messages: int; payload_length: int`
- `pack_handshake(...) -> bytes`, `unpack_handshake(datagram: bytes) -> HandshakePacket | None`
- `pack_header(header: PacketHeader) -> bytes`, `unpack_packet(datagram: bytes) -> tuple[PacketHeader, bytes] | None`
- Control payload codecs:
  - `pack_ack(group_index: int) -> bytes`, `unpack_ack(payload: bytes) -> int | None`
  - `pack_repair(group_index: int, missing_indexes: Sequence[int]) -> bytes`, `unpack_repair(payload: bytes) -> tuple[int, list[int]] | None`
  - `max_repair_indexes(max_message_size: int) -> int`
  - `pack_completion(manifest_sha256: bytes) -> bytes`, `unpack_completion(payload: bytes) -> bytes | None`
- Parity:
  - `xor_bytes(items: Sequence[bytes]) -> bytes`
- Config validators (raising `ConfigError` with exact spec error message):
  - `parse_max_message_size(env: Mapping[str, str]) -> int` (returns `D`, the smaller of the value and 65507)
  - `parse_group_data_packets(env: Mapping[str, str]) -> int`

## Control Header Mark
- Control packets (types 3, 6, 7, 8, and 9) set `total_groups = 0` and `total_messages = 0`. These zeros are the mark of a control packet.
- A receiver drops a control packet whose `total_groups` or `total_messages` is not 0, and does not reply.

## Must-Pass Tests (`tests/test_protocol.py`)
1. Handshake pack/unpack round-trips 74 bytes; wrong length, wrong version, or wrong type returns `None`.
2. Normal header pack/unpack round-trips 24 bytes big-endian; truncated datagram, unknown type, wrong version, or `len(datagram) != 24 + payload_length` returns `None`.
3. ACK, REPAIR, completion, and completion ack payload codecs round-trip and return `None` on wrong lengths or malformed REPAIR (`count == 0`, trailing bytes, duplicate/zero indexes).
4. `xor_bytes` recovers any single missing equal-length byte string from the others plus parity.
5. `parse_max_message_size` and `parse_group_data_packets` raise exact error strings for missing, non-integer, boolean-like, or out-of-range values.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts had to change, and the code now does this:

- `parse_max_message_size` rejects values below 74 and returns at most 65507. Remove `MIN_MESSAGE_SIZE_Q30`.
- `MAX_CONTROL_COUNTER` is 4294967295. The counter is in `group_index`, and `message_index` is 0.
- `source` and `target` each have their own copy of `_make_control_packet`. Keep one, in `src/lib/`, with the direction as a parameter.
- Tests: 73 is too small, 74 is accepted, 100000 returns 65507, and a control counter above 65535 round-trips.
