from __future__ import annotations

import contextlib
import hashlib
import os
import socket
import struct
import sys
import time
from dataclasses import dataclass, field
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
    verify_handshake_mac,
)
from lib.manifest import (
    FileByteRange,
    Manifest,
    ManifestError,
    compute_file_ranges,
    decode_and_validate_manifest,
    temporary_path_for,
)
from lib.protocol import (
    HEADER_SIZE,
    IDLE_TIMEOUT_SECONDS,
    MAX_CONTROL_COUNTER,
    PROTOCOL_VERSION,
    REPEAT_INTERVAL_SECONDS,
    PacketHeader,
    PacketType,
    max_repair_indexes,
    pack_ack,
    pack_completion,
    pack_handshake,
    pack_header,
    pack_repair,
    unpack_handshake,
    unpack_packet,
    xor_bytes,
)


@dataclass
class _GroupState:
    total_messages: int
    data_plain: dict[int, bytes] = field(default_factory=dict)
    data_ct: dict[int, bytes] = field(default_factory=dict)
    check_payload: bytes | None = None

    @property
    def data_count(self) -> int:
        return self.total_messages - 1

    def missing_data_indexes(self) -> list[int]:
        return [i for i in range(1, self.data_count + 1) if i not in self.data_plain]

    def is_complete(self) -> bool:
        return len(self.data_plain) == self.data_count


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
    nonce = build_nonce(DIRECTION_TARGET_TO_SOURCE, 0, counter)
    return aad + encrypt_payload(key, nonce, plaintext, aad)


def _cleanup_temp_files(paths: set[Path]) -> None:
    for p in list(paths):
        with contextlib.suppress(OSError):
            p.unlink(missing_ok=True)
    paths.clear()


def run_target(
    output_dir: Path,
    max_message_size: int,
    secret: bytes,
    bind_addr: tuple[str, int] = ("0.0.0.0", 9100),
    peer_addr: tuple[str, int] = ("transporter", 8000),
    stderr: TextIO | None = None,
    idle_timeout: float = IDLE_TIMEOUT_SECONDS,
    repeat_interval: float = REPEAT_INTERVAL_SECONDS,
    completion_timeout: float = IDLE_TIMEOUT_SECONDS,
) -> int:
    err = sys.stderr if stderr is None else stderr

    if output_dir.exists():
        if not output_dir.is_dir():
            print("error: OUTPUT_DIR is not a directory", file=err)
            return 1
    else:
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            print("error: OUTPUT_DIR cannot be created", file=err)
            return 1

    data_payload_size = max_message_size - HEADER_SIZE - TAG_SIZE
    repair_batch_limit = max(1, max_repair_indexes(max_message_size))
    active_temp_files: set[Path] = set()

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.bind(bind_addr)
        sock.settimeout(min(0.05, repeat_interval / 2))

        last_progress = time.monotonic()
        session_id: bytes | None = None
        keys: SessionKeys | None = None
        reply_datagram: bytes = b""

        # Wait for first valid Handshake (type 1)
        while session_id is None or keys is None:
            now = time.monotonic()
            if now - last_progress >= idle_timeout:
                print("error: idle timeout", file=err)
                return 1
            try:
                datagram, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue

            hs = unpack_handshake(datagram)
            if hs is None or hs.packet_type != PacketType.HANDSHAKE:
                continue
            if not verify_handshake_mac(secret, hs.signed_bytes, hs.mac):
                continue
            private_key, public_key = generate_keypair()
            try:
                keys = derive_session_keys(private_key, hs.public_key, hs.session_id, secret)
            except CryptoError:
                continue

            session_id = hs.session_id
            reply_prefix = (
                bytes([PROTOCOL_VERSION, int(PacketType.HANDSHAKE_REPLY)]) + session_id + public_key
            )
            reply_mac = compute_handshake_mac(secret, reply_prefix)
            reply_datagram = pack_handshake(
                PacketType.HANDSHAKE_REPLY, session_id, public_key, reply_mac
            )
            sock.sendto(reply_datagram, peer_addr)
            last_progress = time.monotonic()

        last_hs_reply_send = time.monotonic()
        handshake_confirmed = False

        total_groups: int | None = None
        group_data_packets: int | None = None
        groups: dict[int, _GroupState] = {}
        seen_peer_control: set[int] = set()

        expected_group = 1
        last_group_activity = time.monotonic()
        burst_wait = min(0.15, repeat_interval)

        control_counter = 0
        active_ctrl_datagram: bytes | None = None
        active_ctrl_kind: str | None = None
        active_ctrl_group: int = 0
        active_repair_batch: list[int] = []
        last_ctrl_send = 0.0

        # Manifest & file assembly state
        manifest: Manifest | None = None
        manifest_bytes: bytes | None = None
        manifest_sha256: bytes | None = None
        manifest_retried = False
        file_ranges: list[FileByteRange] = []
        completed_files: set[int] = set()
        retried_files: set[int] = set()
        pending_repairs: list[tuple[int, list[int]]] = []

        def _next_control(packet_type: PacketType, payload: bytes) -> bytes | None:
            nonlocal control_counter
            control_counter += 1
            if control_counter > MAX_CONTROL_COUNTER:
                _cleanup_temp_files(active_temp_files)
                print("error: control counter overflow", file=err)
                return None
            return _make_control_packet(
                packet_type,
                session_id,
                control_counter,
                payload,
                keys.target_to_source,
            )

        def _try_rebuild(group_index: int) -> bool:
            if total_groups is None:
                return False
            st = groups.get(group_index)
            if st is None or st.check_payload is None:
                return False
            missing = st.missing_data_indexes()
            if len(missing) != 1:
                return False
            miss_idx = missing[0]
            rebuilt_ct = xor_bytes([*st.data_ct.values(), st.check_payload])
            rebuilt_header = PacketHeader(
                version=PROTOCOL_VERSION,
                packet_type=PacketType.DATA,
                session_id=session_id,
                group_index=group_index,
                total_groups=total_groups,
                message_index=miss_idx,
                total_messages=st.total_messages,
                payload_length=len(rebuilt_ct),
            )
            aad = pack_header(rebuilt_header)
            nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, group_index, miss_idx)
            try:
                pt = decrypt_payload(keys.source_to_target, nonce, rebuilt_ct, aad)
            except CryptoError:
                return False
            st.data_plain[miss_idx] = pt
            st.data_ct[miss_idx] = rebuilt_ct
            return True

        def _get_global_packet(global_idx: int) -> bytes | None:
            if group_data_packets is None:
                return None
            g = (global_idx // group_data_packets) + 1
            m = (global_idx % group_data_packets) + 1
            st = groups.get(g)
            if st is None:
                return None
            return st.data_plain.get(m)

        def _read_stream_slice(start: int, end: int) -> bytes | None:
            if end == start:
                return b""
            first_pkt = start // data_payload_size
            last_pkt = (end - 1) // data_payload_size
            chunks: list[bytes] = []
            for p_idx in range(first_pkt, last_pkt + 1):
                pkt = _get_global_packet(p_idx)
                if pkt is None:
                    return None
                pkt_start = p_idx * data_payload_size
                s_off = max(0, start - pkt_start)
                e_off = min(data_payload_size, end - pkt_start)
                chunks.append(pkt[s_off:e_off])
            return b"".join(chunks)

        def _discard_packet_range(start: int, end: int) -> None:
            if group_data_packets is None:
                return
            first_pkt = start // data_payload_size
            last_pkt = max(first_pkt, (end - 1) // data_payload_size)
            by_group: dict[int, list[int]] = {}
            for p_idx in range(first_pkt, last_pkt + 1):
                g = (p_idx // group_data_packets) + 1
                m = (p_idx % group_data_packets) + 1
                st = groups.get(g)
                if st is not None:
                    st.data_plain.pop(m, None)
                    st.data_ct.pop(m, None)
                by_group.setdefault(g, []).append(m)
            for g in sorted(by_group.keys()):
                pending_repairs.append((g, sorted(by_group[g])))

        def _try_parse_manifest_and_files() -> int | None:
            nonlocal manifest, manifest_bytes, manifest_sha256, manifest_retried, file_ranges
            if total_groups is None or group_data_packets is None:
                return None

            if manifest is None:
                len_bytes = _read_stream_slice(0, 4)
                if len_bytes is None:
                    return None
                (manifest_len,) = struct.unpack("!I", len_bytes)
                max_capacity = total_groups * group_data_packets * data_payload_size
                if manifest_len == 0 or 4 + manifest_len > max_capacity:
                    if not manifest_retried:
                        manifest_retried = True
                        _discard_packet_range(0, 4)
                        return None
                    _cleanup_temp_files(active_temp_files)
                    print("error: manifest is invalid", file=err)
                    return 1

                raw_manifest = _read_stream_slice(4, 4 + manifest_len)
                if raw_manifest is None:
                    return None

                # If final group is already known, validate exact stream capacity; else upper bound
                if total_groups in groups:
                    exact_data_pkts = (total_groups - 1) * group_data_packets + groups[
                        total_groups
                    ].data_count
                    cap = exact_data_pkts * data_payload_size
                else:
                    cap = max_capacity

                try:
                    # Validate schema & paths (exact capacity is enforced once final group arrives)
                    parsed = decode_and_validate_manifest(
                        raw_manifest,
                        cap if total_groups in groups else max_capacity,
                        data_payload_size if total_groups in groups else max_capacity + 1,
                    )
                except ManifestError:
                    if not manifest_retried:
                        manifest_retried = True
                        _discard_packet_range(0, 4 + manifest_len)
                        return None
                    _cleanup_temp_files(active_temp_files)
                    print("error: manifest is invalid", file=err)
                    return 1

                manifest = parsed
                manifest_bytes = raw_manifest
                manifest_sha256 = hashlib.sha256(raw_manifest).digest()
                file_ranges = compute_file_ranges(manifest, len(raw_manifest))

                # Create all directories listed in manifest (Q96 A)
                for entry in manifest.entries:
                    if entry.entry_type == "dir":
                        (output_dir / entry.path).mkdir(parents=True, exist_ok=True)

            # Once final group is known, validate exact stream capacity
            if (
                manifest is not None
                and manifest_bytes is not None
                and total_groups in groups
            ):
                exact_data_pkts = (total_groups - 1) * group_data_packets + groups[
                    total_groups
                ].data_count
                exact_cap = exact_data_pkts * data_payload_size
                try:
                    decode_and_validate_manifest(manifest_bytes, exact_cap, data_payload_size)
                except ManifestError:
                    _cleanup_temp_files(active_temp_files)
                    print("error: manifest is invalid", file=err)
                    return 1

            # Write any file whose bytes are now complete
            for fr in file_ranges:
                fid = fr.entry.file_id
                assert fid is not None and fr.entry.sha256 is not None
                if fid in completed_files:
                    continue
                data = _read_stream_slice(fr.start, fr.end)
                if data is None:
                    continue
                final_path = output_dir / fr.entry.path
                final_path.parent.mkdir(parents=True, exist_ok=True)
                temp_path = output_dir / temporary_path_for(fr.entry.path)
                active_temp_files.add(temp_path)
                temp_path.write_bytes(data)
                digest = hashlib.sha256(data).hexdigest()
                if digest == fr.entry.sha256:
                    os.replace(temp_path, final_path)
                    active_temp_files.discard(temp_path)
                    completed_files.add(fid)
                else:
                    temp_path.unlink(missing_ok=True)
                    active_temp_files.discard(temp_path)
                    if fid not in retried_files:
                        retried_files.add(fid)
                        _discard_packet_range(fr.start, fr.end)
                    else:
                        _cleanup_temp_files(active_temp_files)
                        print(f"error: file hash mismatch: {fr.entry.path}", file=err)
                        return 1

            return None

        # Main transfer loop
        while True:
            now = time.monotonic()
            if now - last_progress >= idle_timeout:
                _cleanup_temp_files(active_temp_files)
                print("error: idle timeout", file=err)
                return 1

            if not handshake_confirmed and now - last_hs_reply_send >= repeat_interval:
                sock.sendto(reply_datagram, peer_addr)
                last_hs_reply_send = now

            # Check if we are completely done and ready for Completion phase
            if (
                manifest is not None
                and manifest_sha256 is not None
                and total_groups is not None
                and total_groups in groups
                and not pending_repairs
                and len(completed_files) == len(file_ranges)
            ):
                break

            # Determine active control message (priority: pending_repairs > expected_group)
            if active_ctrl_kind == "REPAIR":
                st = groups.get(active_ctrl_group)
                still_missing = (
                    [i for i in active_repair_batch if i not in st.data_plain]
                    if st is not None
                    else active_repair_batch
                )
                if not still_missing:
                    active_ctrl_datagram = None
                    active_ctrl_kind = None
                    active_repair_batch = []

            if active_ctrl_datagram is None and pending_repairs:
                rep_g, rep_idxs = pending_repairs[0]
                st = groups.get(rep_g)
                filtered = [
                    i for i in rep_idxs if st is None or i not in st.data_plain
                ]
                if not filtered:
                    pending_repairs.pop(0)
                else:
                    batch = filtered[:repair_batch_limit]
                    rest = filtered[repair_batch_limit:]
                    if rest:
                        pending_repairs[0] = (rep_g, rest)
                    else:
                        pending_repairs.pop(0)
                    dg = _next_control(PacketType.REPAIR, pack_repair(rep_g, batch))
                    if dg is None:
                        return 1
                    active_ctrl_datagram = dg
                    active_ctrl_kind = "REPAIR"
                    active_ctrl_group = rep_g
                    active_repair_batch = batch
                    sock.sendto(dg, peer_addr)
                    last_ctrl_send = now

            if active_ctrl_datagram is None and expected_group in groups:
                st = groups[expected_group]
                if st.is_complete():
                    if total_groups is not None and expected_group < total_groups:
                        dg = _next_control(PacketType.ACK, pack_ack(expected_group))
                        if dg is None:
                            return 1
                        active_ctrl_datagram = dg
                        active_ctrl_kind = "ACK"
                        active_ctrl_group = expected_group
                        sock.sendto(dg, peer_addr)
                        last_ctrl_send = now
                elif now - last_group_activity >= burst_wait:
                    missing = st.missing_data_indexes()
                    if missing:
                        batch = missing[:repair_batch_limit]
                        dg = _next_control(PacketType.REPAIR, pack_repair(expected_group, batch))
                        if dg is None:
                            return 1
                        active_ctrl_datagram = dg
                        active_ctrl_kind = "REPAIR"
                        active_ctrl_group = expected_group
                        active_repair_batch = batch
                        sock.sendto(dg, peer_addr)
                        last_ctrl_send = now

            if active_ctrl_datagram is not None and now - last_ctrl_send >= repeat_interval:
                sock.sendto(active_ctrl_datagram, peer_addr)
                last_ctrl_send = now

            try:
                datagram, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue

            # Drop any other handshake while session is active (Q36 B / Q116 A)
            if len(datagram) == 74 and datagram[0] == PROTOCOL_VERSION and datagram[1] == 1:
                continue

            unpacked = unpack_packet(datagram)
            if unpacked is None:
                continue
            header, payload = unpacked
            if header.session_id != session_id:
                continue

            if header.packet_type == PacketType.HANDSHAKE_CONFIRM:
                if header.group_index != 0 or header.message_index == 0:
                    continue
                if header.total_groups != 0 or header.total_messages != 0:
                    continue
                nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, 0, header.message_index)
                try:
                    pt = decrypt_payload(
                        keys.source_to_target, nonce, payload, datagram[:HEADER_SIZE]
                    )
                except CryptoError:
                    continue
                if pt != b"":
                    continue
                handshake_confirmed = True
                if header.message_index not in seen_peer_control:
                    seen_peer_control.add(header.message_index)
                    last_progress = time.monotonic()
                continue

            if header.packet_type not in (PacketType.DATA, PacketType.CHECK):
                continue

            if (
                header.group_index == 0
                or header.total_groups == 0
                or header.group_index > header.total_groups
                or header.message_index == 0
                or header.total_messages < 2
                or header.message_index > header.total_messages
            ):
                continue
            if len(datagram) != max_message_size:
                continue
            if total_groups is not None and header.total_groups != total_groups:
                continue

            if header.packet_type == PacketType.DATA:
                if header.message_index == header.total_messages:
                    continue
                nonce = build_nonce(
                    DIRECTION_SOURCE_TO_TARGET, header.group_index, header.message_index
                )
                try:
                    pt = decrypt_payload(
                        keys.source_to_target, nonce, payload, datagram[:HEADER_SIZE]
                    )
                except CryptoError:
                    continue

                handshake_confirmed = True
                if total_groups is None:
                    total_groups = header.total_groups
                if group_data_packets is None and (
                    header.group_index == 1 or header.group_index < header.total_groups
                ):
                    group_data_packets = header.total_messages - 1

                st = groups.setdefault(
                    header.group_index, _GroupState(total_messages=header.total_messages)
                )
                if st.total_messages != header.total_messages:
                    continue

                if header.message_index not in st.data_plain:
                    st.data_plain[header.message_index] = pt
                    st.data_ct[header.message_index] = payload
                    last_progress = time.monotonic()
                    last_group_activity = last_progress
                    _try_rebuild(header.group_index)

                    if (
                        header.group_index > expected_group
                        and active_ctrl_kind == "ACK"
                        and expected_group in groups
                        and groups[expected_group].is_complete()
                    ):
                            expected_group = header.group_index
                            active_ctrl_datagram = None
                            active_ctrl_kind = None

                    err_code = _try_parse_manifest_and_files()
                    if err_code is not None:
                        return err_code

            elif header.packet_type == PacketType.CHECK:
                if header.message_index != header.total_messages:
                    continue
                if total_groups is None:
                    total_groups = header.total_groups
                if group_data_packets is None and (
                    header.group_index == 1 or header.group_index < header.total_groups
                ):
                    group_data_packets = header.total_messages - 1
                st = groups.setdefault(
                    header.group_index, _GroupState(total_messages=header.total_messages)
                )
                if st.total_messages != header.total_messages:
                    continue
                st.check_payload = payload
                last_group_activity = time.monotonic()
                if _try_rebuild(header.group_index):
                    last_progress = time.monotonic()
                    err_code = _try_parse_manifest_and_files()
                    if err_code is not None:
                        return err_code

        # Completion phase
        assert manifest_sha256 is not None
        comp_dg = _next_control(PacketType.COMPLETION, pack_completion(manifest_sha256))
        if comp_dg is None:
            return 1
        comp_start = time.monotonic()
        sock.sendto(comp_dg, peer_addr)
        last_comp_send = comp_start

        while True:
            now = time.monotonic()
            if now - comp_start >= completion_timeout:
                print("warning: completion acknowledgement not received", file=err)
                return 0
            if now - last_comp_send >= repeat_interval:
                sock.sendto(comp_dg, peer_addr)
                last_comp_send = now

            try:
                datagram, _ = sock.recvfrom(65535)
            except TimeoutError:
                continue

            unpacked = unpack_packet(datagram)
            if unpacked is None:
                continue
            header, payload = unpacked
            if (
                header.session_id != session_id
                or header.packet_type != PacketType.COMPLETION_ACK
                or header.group_index != 0
                or header.message_index == 0
                or header.total_groups != 0
                or header.total_messages != 0
            ):
                continue
            nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, 0, header.message_index)
            try:
                pt = decrypt_payload(keys.source_to_target, nonce, payload, datagram[:HEADER_SIZE])
            except CryptoError:
                continue
            if pt != b"":
                continue
            return 0
    finally:
        sock.close()
