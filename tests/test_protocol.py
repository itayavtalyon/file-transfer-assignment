from __future__ import annotations

from dataclasses import replace

import pytest

from lib.protocol import (
    DEFAULT_GROUP_DATA_PACKETS,
    HANDSHAKE_SIZE,
    HEADER_SIZE,
    PROTOCOL_VERSION,
    ConfigError,
    ControlCounterError,
    PacketHeader,
    PacketType,
    make_control_packet,
    max_repair_indexes,
    open_control_packet,
    pack_ack,
    pack_completion,
    pack_handshake,
    pack_header,
    pack_repair,
    parse_group_data_packets,
    parse_max_message_size,
    unpack_ack,
    unpack_completion,
    unpack_handshake,
    unpack_packet,
    unpack_repair,
    window_groups,
    xor_bytes,
)


def test_handshake_pack_unpack_and_rejection() -> None:
    sid = b"01234567"
    pub = b"P" * 32
    mac = b"M" * 32
    raw = pack_handshake(PacketType.HANDSHAKE, sid, pub, mac)
    assert len(raw) == HANDSHAKE_SIZE
    parsed = unpack_handshake(raw)
    assert parsed is not None
    assert parsed.version == PROTOCOL_VERSION
    assert parsed.packet_type == PacketType.HANDSHAKE
    assert parsed.session_id == sid
    assert parsed.public_key == pub
    assert parsed.mac == mac

    # Too short / wrong version / wrong type
    assert unpack_handshake(raw[:-1]) is None
    assert unpack_handshake(bytes([2]) + raw[1:]) is None
    assert unpack_handshake(bytes([1, 4]) + raw[2:]) is None


def test_normal_header_pack_unpack_and_rejection() -> None:
    header = PacketHeader(
        version=PROTOCOL_VERSION,
        packet_type=PacketType.DATA,
        session_id=b"abcdefgh",
        group_index=3,
        total_groups=10,
        message_index=2,
        total_messages=5,
        payload_length=20,
    )
    raw_header = pack_header(header)
    assert len(raw_header) == HEADER_SIZE
    datagram = raw_header + b"X" * 20
    unpacked = unpack_packet(datagram)
    assert unpacked == (header, b"X" * 20)

    # Length mismatch, short datagram, bad version, unknown type
    assert unpack_packet(datagram[:-1]) is None
    assert unpack_packet(b"short") is None
    assert unpack_packet(bytes([9]) + datagram[1:]) is None
    assert unpack_packet(bytes([1, 99]) + datagram[2:]) is None


def test_control_payload_codecs() -> None:
    assert unpack_ack(pack_ack(42)) == 42
    assert unpack_ack(b"\x00\x00") is None

    rep = pack_repair(7, [1, 3, 4])
    assert unpack_repair(rep) == (7, [1, 3, 4])
    assert unpack_repair(b"\x00\x00\x00\x07\x00\x00") is None  # count == 0
    assert unpack_repair(rep[:-1]) is None
    assert unpack_repair(pack_repair(0, [1])) is None  # group_index == 0
    assert unpack_repair(pack_repair(1, [0])) is None  # message_index == 0

    digest = b"\xaa" * 32
    assert unpack_completion(pack_completion(digest)) == digest
    assert unpack_completion(b"short") is None

    assert max_repair_indexes(1200) == (1200 - 24 - 16 - 6) // 2


def test_control_packet_roundtrip_and_rejection() -> None:
    key, sid, counter = b"K" * 32, b"abcdefgh", 70_000
    raw = make_control_packet(PacketType.ACK, sid, counter, pack_ack(5), key, 1)
    unpacked = unpack_packet(raw)
    assert unpacked is not None
    header, payload = unpacked
    assert (header.group_index, header.message_index) == (counter, 0)
    assert open_control_packet(header, payload, key, 1) == pack_ack(5)
    assert open_control_packet(header, payload, key, 0) is None
    assert open_control_packet(replace(header, total_groups=1), payload, key, 1) is None
    wrong_type = replace(header, packet_type=PacketType.REPAIR)
    assert open_control_packet(wrong_type, payload, key, 1) is None
    with pytest.raises(ControlCounterError, match=r"^error: control counter overflow$"):
        make_control_packet(PacketType.ACK, sid, 2**32, b"", key, 1)


def test_xor_bytes_recovers_single_missing_chunk() -> None:
    chunks = [b"\x01\x23\x45\x67", b"\x89\xab\xcd\xef", b"\xfe\xdc\xba\x98"]
    parity = xor_bytes(chunks)
    rebuilt_1 = xor_bytes([chunks[0], chunks[2], parity])
    assert rebuilt_1 == chunks[1]


def test_window_is_limited_by_packets_and_by_bytes() -> None:
    assert window_groups(1200, 4) == 512
    assert window_groups(65507, 4) == 9
    assert window_groups(1200, 65534) == 1


def test_config_parsers_exact_errors() -> None:
    assert parse_max_message_size({"TRANSPORTER_MAX_MESSAGE_SIZE": "1200"}) == 1200
    with pytest.raises(ConfigError, match=r"^error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid$"):
        parse_max_message_size({})
    with pytest.raises(ConfigError, match=r"^error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid$"):
        parse_max_message_size({"TRANSPORTER_MAX_MESSAGE_SIZE": "abc"})
    with pytest.raises(ConfigError, match=r"^error: TRANSPORTER_MAX_MESSAGE_SIZE is too small$"):
        parse_max_message_size({"TRANSPORTER_MAX_MESSAGE_SIZE": "73"})
    assert parse_max_message_size({"TRANSPORTER_MAX_MESSAGE_SIZE": "74"}) == 74
    assert parse_max_message_size({"TRANSPORTER_MAX_MESSAGE_SIZE": "100000"}) == 65507

    assert parse_group_data_packets({}) == DEFAULT_GROUP_DATA_PACKETS
    assert parse_group_data_packets({"GROUP_DATA_PACKETS": "8"}) == 8
    for bad in ["0", "-1", "abc", "65535"]:
        with pytest.raises(ConfigError, match=r"^error: GROUP_DATA_PACKETS is invalid$"):
            parse_group_data_packets({"GROUP_DATA_PACKETS": bad})
