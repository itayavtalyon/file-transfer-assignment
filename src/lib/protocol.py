from __future__ import annotations

import struct
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum

from lib.crypto import MAC_SIZE, PUBLIC_KEY_SIZE, SESSION_ID_SIZE, TAG_SIZE

PROTOCOL_VERSION: int = 1
HANDSHAKE_SIZE: int = 74
HEADER_SIZE: int = 24
IDLE_TIMEOUT_SECONDS: float = 30.0
REPEAT_INTERVAL_SECONDS: float = 1.0
DEFAULT_GROUP_DATA_PACKETS: int = 4
MAX_GROUP_DATA_PACKETS: int = 65534
MAX_CONTROL_COUNTER: int = 65535
MIN_MESSAGE_SIZE_Q30: int = HEADER_SIZE + TAG_SIZE + 1

_HEADER_STRUCT = struct.Struct("!BB8sIIHHH")
_HANDSHAKE_PREFIX_STRUCT = struct.Struct("!BB8s32s")


class ConfigError(Exception):
    """Raised when configuration values are missing or invalid."""


class PacketType(IntEnum):
    HANDSHAKE = 1
    HANDSHAKE_REPLY = 2
    HANDSHAKE_CONFIRM = 3
    DATA = 4
    CHECK = 5
    ACK = 6
    REPAIR = 7
    COMPLETION = 8
    COMPLETION_ACK = 9


@dataclass(frozen=True)
class HandshakePacket:
    version: int
    packet_type: PacketType
    session_id: bytes
    public_key: bytes
    mac: bytes

    @property
    def signed_bytes(self) -> bytes:
        return _HANDSHAKE_PREFIX_STRUCT.pack(
            self.version,
            int(self.packet_type),
            self.session_id,
            self.public_key,
        )


@dataclass(frozen=True)
class PacketHeader:
    version: int
    packet_type: PacketType
    session_id: bytes
    group_index: int
    total_groups: int
    message_index: int
    total_messages: int
    payload_length: int


def pack_handshake(
    packet_type: PacketType,
    session_id: bytes,
    public_key: bytes,
    mac: bytes,
) -> bytes:
    if packet_type not in (PacketType.HANDSHAKE, PacketType.HANDSHAKE_REPLY):
        raise ValueError("handshake packet_type must be 1 or 2")
    if len(session_id) != SESSION_ID_SIZE:
        raise ValueError("session_id must be 8 bytes")
    if len(public_key) != PUBLIC_KEY_SIZE:
        raise ValueError("public_key must be 32 bytes")
    if len(mac) != MAC_SIZE:
        raise ValueError("mac must be 32 bytes")
    prefix = _HANDSHAKE_PREFIX_STRUCT.pack(
        PROTOCOL_VERSION, int(packet_type), session_id, public_key
    )
    return prefix + mac


def unpack_handshake(datagram: bytes) -> HandshakePacket | None:
    if len(datagram) != HANDSHAKE_SIZE:
        return None
    version, raw_type, session_id, public_key = _HANDSHAKE_PREFIX_STRUCT.unpack_from(datagram, 0)
    if version != PROTOCOL_VERSION:
        return None
    if raw_type not in (PacketType.HANDSHAKE, PacketType.HANDSHAKE_REPLY):
        return None
    mac = datagram[42:]
    return HandshakePacket(
        version=version,
        packet_type=PacketType(raw_type),
        session_id=session_id,
        public_key=public_key,
        mac=mac,
    )


def pack_header(header: PacketHeader) -> bytes:
    return _HEADER_STRUCT.pack(
        header.version,
        int(header.packet_type),
        header.session_id,
        header.group_index,
        header.total_groups,
        header.message_index,
        header.total_messages,
        header.payload_length,
    )


def unpack_packet(datagram: bytes) -> tuple[PacketHeader, bytes] | None:
    if len(datagram) < HEADER_SIZE:
        return None
    (
        version,
        raw_type,
        session_id,
        group_index,
        total_groups,
        message_index,
        total_messages,
        payload_length,
    ) = _HEADER_STRUCT.unpack_from(datagram, 0)
    if version != PROTOCOL_VERSION:
        return None
    try:
        packet_type = PacketType(raw_type)
    except ValueError:
        return None
    if packet_type in (PacketType.HANDSHAKE, PacketType.HANDSHAKE_REPLY):
        return None
    if len(datagram) != HEADER_SIZE + payload_length:
        return None
    header = PacketHeader(
        version=version,
        packet_type=packet_type,
        session_id=session_id,
        group_index=group_index,
        total_groups=total_groups,
        message_index=message_index,
        total_messages=total_messages,
        payload_length=payload_length,
    )
    return header, datagram[HEADER_SIZE:]


def pack_ack(group_index: int) -> bytes:
    return struct.pack("!I", group_index)


def unpack_ack(payload: bytes) -> int | None:
    if len(payload) != 4:
        return None
    (group_index,) = struct.unpack("!I", payload)
    if group_index == 0:
        return None
    return int(group_index)


def max_repair_indexes(max_message_size: int) -> int:
    available = max_message_size - HEADER_SIZE - TAG_SIZE - 6
    if available < 2:
        return 0
    return available // 2


def pack_repair(group_index: int, missing_indexes: Sequence[int]) -> bytes:
    parts = [struct.pack("!IH", group_index, len(missing_indexes))]
    for idx in missing_indexes:
        parts.append(struct.pack("!H", idx))
    return b"".join(parts)


def unpack_repair(payload: bytes) -> tuple[int, list[int]] | None:
    if len(payload) < 6:
        return None
    group_index, count = struct.unpack_from("!IH", payload, 0)
    if group_index == 0 or count == 0:
        return None
    if len(payload) != 6 + 2 * count:
        return None
    indexes: list[int] = []
    seen: set[int] = set()
    for i in range(count):
        (idx,) = struct.unpack_from("!H", payload, 6 + 2 * i)
        if idx == 0 or idx in seen:
            return None
        seen.add(idx)
        indexes.append(int(idx))
    return int(group_index), indexes


def pack_completion(manifest_sha256: bytes) -> bytes:
    if len(manifest_sha256) != 32:
        raise ValueError("manifest_sha256 must be 32 bytes")
    return manifest_sha256


def unpack_completion(payload: bytes) -> bytes | None:
    if len(payload) != 32:
        return None
    return payload


def xor_bytes(items: Sequence[bytes]) -> bytes:
    if not items:
        raise ValueError("xor_bytes requires at least one item")
    length = len(items[0])
    out = bytearray(length)
    for item in items:
        if len(item) != length:
            raise ValueError("all items to xor_bytes must have equal length")
        for i in range(length):
            out[i] ^= item[i]
    return bytes(out)


def _parse_strict_int(raw: str) -> int | None:
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        return int(stripped, 10)
    except ValueError:
        return None


def parse_max_message_size(env: Mapping[str, str]) -> int:
    raw = env.get("TRANSPORTER_MAX_MESSAGE_SIZE")
    if raw is None:
        raise ConfigError("error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid")
    value = _parse_strict_int(raw)
    if value is None:
        raise ConfigError("error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid")
    if value < MIN_MESSAGE_SIZE_Q30:
        raise ConfigError("error: TRANSPORTER_MAX_MESSAGE_SIZE is too small")
    return value


def parse_group_data_packets(env: Mapping[str, str]) -> int:
    raw = env.get("GROUP_DATA_PACKETS")
    if raw is None or raw == "":
        return DEFAULT_GROUP_DATA_PACKETS
    value = _parse_strict_int(raw)
    if value is None or value < 1 or value > MAX_GROUP_DATA_PACKETS:
        raise ConfigError("error: GROUP_DATA_PACKETS is invalid")
    return value
