from __future__ import annotations

import hashlib
import sys
import time
from collections import OrderedDict
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from itertools import batched
from pathlib import Path
from typing import TextIO

from lib.channel import Channel
from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    TAG_SIZE,
    CryptoError,
    SessionKeys,
    build_nonce,
    compute_handshake_mac,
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
    COMPLETION_ACK_COPIES,
    COMPLETION_ACK_GAP_SECONDS,
    GROUP_RESEND_SECONDS,
    HEADER_SIZE,
    IDLE_TIMEOUT_SECONDS,
    PROTOCOL_VERSION,
    REPEAT_INTERVAL_SECONDS,
    ControlCounterError,
    PacketHeader,
    PacketType,
    make_control_packet,
    open_control_packet,
    pack_handshake,
    pack_header,
    unpack_ack,
    unpack_completion,
    unpack_handshake,
    unpack_packet,
    unpack_repair,
    window_groups,
    xor_bytes,
)

RECEIVE_TIMEOUT_SECONDS = 0.005
READ_SIZE = 256 * 1024


class TransferError(Exception):
    """Raised when the transfer cannot continue. The text is the error line."""


def _read_file(path: Path, rel: str, size: int) -> Iterator[bytes]:
    remaining = size
    try:
        with path.open("rb") as fh:
            while remaining:
                block = fh.read(min(remaining, READ_SIZE))
                if not block:
                    raise TransferError(f"error: source file changed: {rel}")
                remaining -= len(block)
                yield block
    except OSError as exc:
        raise TransferError(f"error: cannot read source: {rel}") from exc


def _stream_blocks(source_dir: Path, manifest: Manifest, manifest_bytes: bytes) -> Iterator[bytes]:
    yield build_stream_prefix(manifest_bytes)
    for entry in manifest.entries:
        if entry.entry_type == "file":
            yield from _read_file(source_dir / entry.path, entry.path, entry.size)


def _slice_chunks(blocks: Iterator[bytes], chunk_size: int) -> Iterator[bytes]:
    pending = b""
    for block in blocks:
        data = pending + block
        end = len(data) - len(data) % chunk_size
        for start in range(0, end, chunk_size):
            yield data[start : start + chunk_size]
        pending = data[end:]
    if pending:
        yield pending.ljust(chunk_size, b"\x00")


def _encrypt_group(
    chunks: tuple[bytes, ...], group_index: int, total_groups: int, session_id: bytes, key: bytes
) -> list[bytes]:
    """Return the packets of one group. Message index m is at position m - 1."""
    total_messages = len(chunks) + 1

    def header(packet_type: PacketType, message_index: int) -> bytes:
        return pack_header(
            PacketHeader(
                version=PROTOCOL_VERSION,
                packet_type=packet_type,
                session_id=session_id,
                group_index=group_index,
                total_groups=total_groups,
                message_index=message_index,
                total_messages=total_messages,
                payload_length=len(chunks[0]) + TAG_SIZE,
            )
        )

    packets: list[bytes] = []
    payloads: list[bytes] = []
    for message_index, chunk in enumerate(chunks, start=1):
        aad = header(PacketType.DATA, message_index)
        nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, group_index, message_index)
        payload = encrypt_payload(key, nonce, chunk, aad)
        payloads.append(payload)
        packets.append(aad + payload)
    packets.append(header(PacketType.CHECK, total_messages) + xor_bytes(payloads))
    return packets


def _handshake(
    channel: Channel, secret: bytes, idle_timeout: float, repeat_interval: float
) -> tuple[bytes, SessionKeys]:
    session_id = generate_session_id()
    private_key, public_key = generate_keypair()
    signed = bytes([PROTOCOL_VERSION, PacketType.HANDSHAKE]) + session_id + public_key
    datagram = pack_handshake(
        PacketType.HANDSHAKE, session_id, public_key, compute_handshake_mac(secret, signed)
    )
    now = next_send = time.monotonic()
    deadline = now + idle_timeout
    while now < deadline:
        if now >= next_send:
            channel.send(datagram)
            next_send = now + repeat_interval
        received = channel.receive()
        now = time.monotonic()
        reply = None if received is None else unpack_handshake(received)
        if (
            reply is None
            or reply.packet_type != PacketType.HANDSHAKE_REPLY
            or reply.session_id != session_id
            or not verify_handshake_mac(secret, reply.signed_bytes, reply.mac)
        ):
            continue
        try:
            keys = derive_session_keys(private_key, reply.public_key, session_id, secret)
        except CryptoError:
            continue
        return session_id, keys
    raise TransferError("error: idle timeout")


class _Transfer:
    """Everything after the handshake: confirmations, the group window, and completion."""

    def __init__(
        self,
        channel: Channel,
        session_id: bytes,
        keys: SessionKeys,
        idle_timeout: float,
        repeat_interval: float,
    ) -> None:
        self._channel = channel
        self._session_id = session_id
        self._keys = keys
        self._idle_timeout = idle_timeout
        self._repeat_interval = repeat_interval
        self._control_counter = 0
        self._confirming = True
        self._next_confirm = 0.0
        self._last_progress = 0.0
        self._highest_ack_counter = 0
        # Groups in flight, ordered by the time of their last send.
        self._packets: OrderedDict[int, list[bytes]] = OrderedDict()
        self._last_send: dict[int, float] = {}

    def _send_control(self, packet_type: PacketType) -> None:
        self._control_counter += 1
        self._channel.send(
            make_control_packet(
                packet_type,
                self._session_id,
                self._control_counter,
                b"",
                self._keys.source_to_target,
                DIRECTION_SOURCE_TO_TARGET,
            )
        )

    def _confirm_if_due(self) -> None:
        now = time.monotonic()
        if self._confirming and now >= self._next_confirm:
            self._send_control(PacketType.HANDSHAKE_CONFIRM)
            self._next_confirm = now + self._repeat_interval

    def scan(self, source_dir: Path, stderr: TextIO) -> tuple[Manifest, bytes]:
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = pool.submit(
                scan_source_directory, source_dir, lambda text: print(text, file=stderr)
            )
            while not result.done():
                self._confirm_if_due()
                self._channel.receive()  # only repeated handshake replies arrive here
            return result.result()

    def send_stream(
        self,
        chunks: Iterator[bytes],
        group_data_packets: int,
        window: int,
        total_groups: int,
        manifest_sha256: bytes,
    ) -> None:
        """Send every group. Return when target confirms the manifest digest."""
        groups = batched(chunks, group_data_packets)
        lowest = next_group = 1
        while True:
            while lowest < next_group and lowest not in self._packets:
                lowest += 1
            while next_group <= total_groups and next_group < lowest + window:
                packets = _encrypt_group(
                    next(groups),
                    next_group,
                    total_groups,
                    self._session_id,
                    self._keys.source_to_target,
                )
                self._packets[next_group] = packets
                self._send_packets(next_group, packets)
                if next_group == 1:
                    self._last_progress = time.monotonic()
                next_group += 1
            self._confirm_if_due()
            self._resend_due_groups()
            datagram = self._channel.receive()
            if datagram is not None and self._handle(datagram, manifest_sha256):
                return
            if time.monotonic() - self._last_progress >= self._idle_timeout:
                raise TransferError("error: idle timeout")

    def acknowledge_completion(self) -> None:
        for copy in range(COMPLETION_ACK_COPIES):
            if copy:
                time.sleep(COMPLETION_ACK_GAP_SECONDS)
            self._send_control(PacketType.COMPLETION_ACK)

    def _send_packets(self, group: int, packets: list[bytes]) -> None:
        for packet in packets:
            self._channel.send(packet)
        self._last_send[group] = time.monotonic()
        self._packets.move_to_end(group)

    def _resend_due_groups(self) -> None:
        cutoff = time.monotonic() - GROUP_RESEND_SECONDS
        while self._packets:
            group = next(iter(self._packets))
            if self._last_send[group] > cutoff:
                return
            self._send_packets(group, self._packets[group])

    def _handle(self, datagram: bytes, manifest_sha256: bytes) -> bool:
        """Process one datagram. Return True on a completion with the expected digest."""
        unpacked = unpack_packet(datagram)
        if unpacked is None or unpacked[0].session_id != self._session_id:
            return False
        header, payload = unpacked
        plaintext = open_control_packet(
            header, payload, self._keys.target_to_source, DIRECTION_TARGET_TO_SOURCE
        )
        if plaintext is None:
            return False
        self._confirming = False
        if header.packet_type == PacketType.ACK:
            self._handle_ack(plaintext, header.group_index)
        elif header.packet_type == PacketType.REPAIR:
            self._handle_repair(plaintext)
        elif header.packet_type == PacketType.COMPLETION:
            return unpack_completion(plaintext) == manifest_sha256
        return False

    def _handle_ack(self, plaintext: bytes, counter: int) -> None:
        group = unpack_ack(plaintext)
        if group is None:
            return
        is_new = counter > self._highest_ack_counter
        if self._packets.pop(group, None) is not None:
            del self._last_send[group]
            is_new = True
        if is_new:  # a replayed ACK is not progress
            self._highest_ack_counter = max(counter, self._highest_ack_counter)
            self._last_progress = time.monotonic()

    def _handle_repair(self, plaintext: bytes) -> None:
        repair = unpack_repair(plaintext)
        if repair is None:
            return
        group, indexes = repair
        packets = self._packets.get(group)
        if packets is None or max(indexes) > len(packets):
            return
        self._send_packets(group, [packets[index - 1] for index in indexes])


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
    if not source_dir.is_dir():
        print("error: SOURCE_DIR is not a directory", file=err)
        return 1

    try:
        with Channel(bind_addr, peer_addr, RECEIVE_TIMEOUT_SECONDS) as channel:
            session_id, keys = _handshake(channel, secret, idle_timeout, repeat_interval)
            transfer = _Transfer(channel, session_id, keys, idle_timeout, repeat_interval)
            manifest, manifest_bytes = transfer.scan(source_dir, err)

            chunk_size = max_message_size - HEADER_SIZE - TAG_SIZE
            stream_size = len(build_stream_prefix(manifest_bytes)) + sum(
                entry.size for entry in manifest.entries
            )
            total_packets = -(-stream_size // chunk_size)
            transfer.send_stream(
                _slice_chunks(_stream_blocks(source_dir, manifest, manifest_bytes), chunk_size),
                group_data_packets,
                window_groups(max_message_size, group_data_packets),
                total_groups=-(-total_packets // group_data_packets),
                manifest_sha256=hashlib.sha256(manifest_bytes).digest(),
            )
            transfer.acknowledge_completion()
    except (TransferError, ManifestError, PathError, ControlCounterError) as exc:
        print(str(exc), file=err)
        return 1
    return 0
