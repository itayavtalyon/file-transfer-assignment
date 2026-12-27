from __future__ import annotations

import hashlib
import math
import socket
import sys
import time
from pathlib import Path
from typing import TextIO

from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    TAG_SIZE,
    CryptoError,
    SessionKeys,
    build_nonce,
    compute_handshake_mac,
    decrypt_payload,
    derive_session_keys,
    encrypt_payload,
    generate_keypair,
    generate_session_id,
    verify_handshake_mac,
)
from lib.manifest import (
    Manifest,
    ManifestError,
    PathError,
    build_stream_prefix,
    scan_source_directory,
)
from lib.protocol import (
    HEADER_SIZE,
    IDLE_TIMEOUT_SECONDS,
    MAX_CONTROL_COUNTER,
    PROTOCOL_VERSION,
    REPEAT_INTERVAL_SECONDS,
    PacketHeader,
    PacketType,
    pack_handshake,
    pack_header,
    unpack_ack,
    unpack_completion,
    unpack_handshake,
    unpack_packet,
    unpack_repair,
    xor_bytes,
)


def _build_stream_bytes(source_dir: Path, manifest: Manifest, manifest_bytes: bytes) -> bytes:
    parts: list[bytes] = [build_stream_prefix(manifest_bytes)]
    for entry in manifest.entries:
        if entry.entry_type == "file":
            file_path = source_dir / entry.path
            parts.append(file_path.read_bytes())
    return b"".join(parts)


def _build_groups(
    stream: bytes,
    data_payload_size: int,
    group_data_packets: int,
    session_id: bytes,
    key: bytes,
) -> dict[int, dict[int, bytes]]:
    total_data_packets = max(1, math.ceil(len(stream) / data_payload_size))
    total_groups = math.ceil(total_data_packets / group_data_packets)
    groups: dict[int, dict[int, bytes]] = {}

    global_idx = 0
    for group_index in range(1, total_groups + 1):
        remaining = total_data_packets - global_idx
        k = min(group_data_packets, remaining)
        total_messages = k + 1
        group_packets: dict[int, bytes] = {}
        encrypted_payloads: list[bytes] = []

        for msg_index in range(1, k + 1):
            start = global_idx * data_payload_size
            chunk = stream[start : start + data_payload_size]
            if len(chunk) < data_payload_size:
                chunk = chunk + b"\x00" * (data_payload_size - len(chunk))
            header = PacketHeader(
                version=PROTOCOL_VERSION,
                packet_type=PacketType.DATA,
                session_id=session_id,
                group_index=group_index,
                total_groups=total_groups,
                message_index=msg_index,
                total_messages=total_messages,
                payload_length=data_payload_size + TAG_SIZE,
            )
            aad = pack_header(header)
            nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, group_index, msg_index)
            ct = encrypt_payload(key, nonce, chunk, aad)
            encrypted_payloads.append(ct)
            group_packets[msg_index] = aad + ct
            global_idx += 1

        # Check packet carries raw XOR of (ciphertext || tag) with no extra AEAD tag
        # so its total datagram size equals TRANSPORTER_MAX_MESSAGE_SIZE (Q47 A, Q52 B, Q78 A).
        parity = xor_bytes(encrypted_payloads)
        check_header = PacketHeader(
            version=PROTOCOL_VERSION,
            packet_type=PacketType.CHECK,
            session_id=session_id,
            group_index=group_index,
            total_groups=total_groups,
            message_index=total_messages,
            total_messages=total_messages,
            payload_length=len(parity),
        )
        group_packets[total_messages] = pack_header(check_header) + parity
        groups[group_index] = group_packets

    return groups


def _make_control_packet(
    packet_type: PacketType,
    session_id: bytes,
    counter: int,
    plaintext: bytes,
    key: bytes,
) -> bytes:
    # Control packets mark themselves with total_groups = 0 and total_messages = 0.
    header = PacketHeader(
        version=PROTOCOL_VERSION,
        packet_type=packet_type,
        session_id=session_id,
        group_index=0,
        total_groups=0,
        message_index=counter,
        total_messages=0,
        payload_length=len(plaintext) + TAG_SIZE,
    )
    aad = pack_header(header)
    nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, 0, counter)
    return aad + encrypt_payload(key, nonce, plaintext, aad)


def _send_group(
    sock: socket.socket,
    peer_addr: tuple[str, int],
    group_packets: dict[int, bytes],
) -> None:
    for msg_index in sorted(group_packets.keys()):
        sock.sendto(group_packets[msg_index], peer_addr)


def run_source(
    source_dir: Path,
    max_message_size: int,
    group_data_packets: int,
    secret: bytes,
    bind_addr: tuple[str, int] = ("0.0.0.0", 9200),
    peer_addr: tuple[str, int] = ("transporter", 7000),
    stderr: TextIO | None = None,
    idle_timeout: float = IDLE_TIMEOUT_SECONDS,
    repeat_interval: float = REPEAT_INTERVAL_SECONDS,
) -> int:
    err = sys.stderr if stderr is None else stderr

    if not source_dir.exists() or not source_dir.is_dir():
        print("error: SOURCE_DIR is not a directory", file=err)
        return 1

    try:
        manifest, manifest_bytes = scan_source_directory(
            source_dir,
            warn=lambda msg: print(msg, file=err),
        )
    except (PathError, ManifestError) as exc:
        print(str(exc), file=err)
        return 1

    manifest_sha256 = hashlib.sha256(manifest_bytes).digest()
    stream = _build_stream_bytes(source_dir, manifest, manifest_bytes)
    data_payload_size = max_message_size - HEADER_SIZE - TAG_SIZE

    session_id = generate_session_id()
    private_key, public_key = generate_keypair()
    hs_prefix = bytes([PROTOCOL_VERSION, int(PacketType.HANDSHAKE)]) + session_id + public_key
    hs_mac = compute_handshake_mac(secret, hs_prefix)
    handshake_datagram = pack_handshake(PacketType.HANDSHAKE, session_id, public_key, hs_mac)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(bind_addr)
        sock.settimeout(min(0.05, repeat_interval / 2))

        now = time.monotonic()
        last_progress = now
        last_hs_send = 0.0
        keys: SessionKeys | None = None

        # Handshake phase
        while keys is None:
            now = time.monotonic()
            if now - last_progress >= idle_timeout:
                print("error: idle timeout", file=err)
                return 1
            if now - last_hs_send >= repeat_interval:
                sock.sendto(handshake_datagram, peer_addr)
                last_hs_send = now

            try:
                datagram, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue

            hs = unpack_handshake(datagram)
            if hs is None or hs.packet_type != PacketType.HANDSHAKE_REPLY:
                continue
            if hs.session_id != session_id:
                continue
            if not verify_handshake_mac(secret, hs.signed_bytes, hs.mac):
                continue
            try:
                keys = derive_session_keys(private_key, hs.public_key, session_id, secret)
            except CryptoError:
                continue
            last_progress = time.monotonic()

        groups = _build_groups(
            stream=stream,
            data_payload_size=data_payload_size,
            group_data_packets=group_data_packets,
            session_id=session_id,
            key=keys.source_to_target,
        )
        total_groups = len(groups)

        control_counter = 1
        confirm_datagram = _make_control_packet(
            PacketType.HANDSHAKE_CONFIRM,
            session_id,
            control_counter,
            b"",
            keys.source_to_target,
        )
        sock.sendto(confirm_datagram, peer_addr)
        last_confirm_send = time.monotonic()
        confirm_acked = False

        current_group = 1
        _send_group(sock, peer_addr, groups[current_group])
        last_group_send = time.monotonic()
        all_groups_acked = False
        seen_peer_counters: set[int] = set()

        while True:
            now = time.monotonic()
            if now - last_progress >= idle_timeout:
                print("error: idle timeout", file=err)
                return 1
            if not confirm_acked and now - last_confirm_send >= repeat_interval:
                sock.sendto(confirm_datagram, peer_addr)
                last_confirm_send = now
            if not all_groups_acked and now - last_group_send >= repeat_interval:
                _send_group(sock, peer_addr, groups[current_group])
                last_group_send = now

            try:
                datagram, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue

            unpacked = unpack_packet(datagram)
            if unpacked is None:
                continue
            header, payload = unpacked
            if header.session_id != session_id:
                continue
            if header.group_index != 0 or header.message_index == 0:
                continue
            if header.total_groups != 0 or header.total_messages != 0:
                continue
            if header.packet_type not in (
                PacketType.ACK,
                PacketType.REPAIR,
                PacketType.COMPLETION,
            ):
                continue

            nonce = build_nonce(DIRECTION_TARGET_TO_SOURCE, 0, header.message_index)
            try:
                plaintext = decrypt_payload(
                    keys.target_to_source,
                    nonce,
                    payload,
                    datagram[:HEADER_SIZE],
                )
            except CryptoError:
                continue

            if header.packet_type == PacketType.ACK:
                ack_group = unpack_ack(plaintext)
                if ack_group is None or ack_group > total_groups:
                    continue
                confirm_acked = True
                if header.message_index not in seen_peer_counters:
                    seen_peer_counters.add(header.message_index)
                    last_progress = time.monotonic()
                if ack_group == current_group:
                    if current_group < total_groups:
                        current_group += 1
                        _send_group(sock, peer_addr, groups[current_group])
                        last_group_send = time.monotonic()
                    else:
                        all_groups_acked = True

            elif header.packet_type == PacketType.REPAIR:
                rep = unpack_repair(plaintext)
                if rep is None:
                    continue
                rep_group, indexes = rep
                if rep_group > total_groups:
                    continue
                group_map = groups[rep_group]
                if any(idx not in group_map for idx in indexes):
                    continue
                confirm_acked = True
                if header.message_index not in seen_peer_counters:
                    seen_peer_counters.add(header.message_index)
                    last_progress = time.monotonic()
                for idx in indexes:
                    sock.sendto(group_map[idx], peer_addr)
                if rep_group == current_group:
                    last_group_send = time.monotonic()

            elif header.packet_type == PacketType.COMPLETION:
                digest = unpack_completion(plaintext)
                if digest is None or digest != manifest_sha256:
                    continue
                confirm_acked = True
                if header.message_index not in seen_peer_counters:
                    seen_peer_counters.add(header.message_index)
                    last_progress = time.monotonic()
                control_counter += 1
                if control_counter > MAX_CONTROL_COUNTER:
                    print("error: control counter overflow", file=err)
                    return 1
                ack_comp = _make_control_packet(
                    PacketType.COMPLETION_ACK,
                    session_id,
                    control_counter,
                    b"",
                    keys.source_to_target,
                )
                sock.sendto(ack_comp, peer_addr)
                return 0
    finally:
        sock.close()
