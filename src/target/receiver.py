from __future__ import annotations

import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from lib.channel import Channel
from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    TAG_SIZE,
    CryptoError,
    SessionKeys,
    compute_handshake_mac,
    derive_session_keys,
    generate_keypair,
    verify_handshake_mac,
)
from lib.protocol import (
    HEADER_SIZE,
    IDLE_TIMEOUT_SECONDS,
    PROTOCOL_VERSION,
    REPEAT_INTERVAL_SECONDS,
    ControlCounterError,
    PacketHeader,
    PacketType,
    make_control_packet,
    max_repair_indexes,
    open_control_packet,
    pack_ack,
    pack_completion,
    pack_handshake,
    pack_repair,
    unpack_handshake,
    unpack_packet,
)
from target.groups import GroupAssembler
from target.stream import StreamWriter, TargetError

RECEIVE_TIMEOUT_SECONDS = 0.005
REPAIR_SCAN_SECONDS = 0.01
IDLE_TIMEOUT_ERROR = "error: idle timeout"


@dataclass(frozen=True)
class _Session:
    session_id: bytes
    keys: SessionKeys
    reply: bytes


@dataclass(frozen=True)
class _Timing:
    idle_timeout: float
    repeat_interval: float
    completion_timeout: float


def _open_session(datagram: bytes, secret: bytes) -> _Session | None:
    handshake = unpack_handshake(datagram)
    if handshake is None or handshake.packet_type != PacketType.HANDSHAKE:
        return None
    if not verify_handshake_mac(secret, handshake.signed_bytes, handshake.mac):
        return None
    session_id = handshake.session_id
    private_key, public_key = generate_keypair()
    try:
        keys = derive_session_keys(private_key, handshake.public_key, session_id, secret)
    except CryptoError:
        return None
    signed = bytes([PROTOCOL_VERSION, PacketType.HANDSHAKE_REPLY]) + session_id + public_key
    mac = compute_handshake_mac(secret, signed)
    reply = pack_handshake(PacketType.HANDSHAKE_REPLY, session_id, public_key, mac)
    return _Session(session_id, keys, reply)


def _wait_for_session(channel: Channel, secret: bytes, idle_timeout: float) -> _Session:
    deadline = time.monotonic() + idle_timeout
    while time.monotonic() < deadline:
        datagram = channel.receive()
        session = None if datagram is None else _open_session(datagram, secret)
        if session is not None:
            return session
    raise TargetError(IDLE_TIMEOUT_ERROR)


class _Receiver:
    """The protocol state of one active session."""

    def __init__(
        self,
        channel: Channel,
        session: _Session,
        output_dir: Path,
        max_message_size: int,
        timing: _Timing,
        stderr: TextIO,
    ) -> None:
        self._channel = channel
        self._session = session
        self._output_dir = output_dir
        self._max_message_size = max_message_size
        self._timing = timing
        self._stderr = stderr
        self._groups = GroupAssembler(session.keys.source_to_target)
        self._writer: StreamWriter | None = None
        self._control_counter = 0
        self._highest_confirmation = 0
        self._confirmed = False
        self._last_progress = time.monotonic()
        self._next_reply = 0.0
        self._last_ack = 0
        self._next_keepalive = 0.0
        self._next_repair_scan = 0.0
        self._manifest_sha256: bytes | None = None  # set when everything is written
        self._completion_deadline = 0.0
        self._next_completion = 0.0

    def run(self) -> None:
        try:
            while not self._completion_expired():
                self._run_timers(time.monotonic())
                datagram = self._channel.receive()
                if datagram is not None and self._handle(datagram, time.monotonic()):
                    return
        finally:
            if self._writer is not None:
                self._writer.close()
        print("warning: completion acknowledgement not received", file=self._stderr)

    def _completion_expired(self) -> bool:
        return self._manifest_sha256 is not None and time.monotonic() >= self._completion_deadline

    def _run_timers(self, now: float) -> None:
        if self._manifest_sha256 is not None:
            if now >= self._next_completion:
                self._next_completion = now + self._timing.repeat_interval
                self._send(PacketType.COMPLETION, pack_completion(self._manifest_sha256))
            return
        if now - self._last_progress >= self._timing.idle_timeout:
            raise TargetError(IDLE_TIMEOUT_ERROR)
        if not self._confirmed and now >= self._next_reply:
            self._next_reply = now + self._timing.repeat_interval
            self._channel.send(self._session.reply)
        if now >= self._next_repair_scan:
            self._next_repair_scan = now + REPAIR_SCAN_SECONDS
            limit = max_repair_indexes(self._max_message_size)
            for group_index, missing in self._groups.due_repairs(now, limit):
                self._send(PacketType.REPAIR, pack_repair(group_index, missing))

    def _send(self, packet_type: PacketType, plaintext: bytes) -> None:
        self._control_counter += 1
        self._channel.send(
            make_control_packet(
                packet_type,
                self._session.session_id,
                self._control_counter,
                plaintext,
                self._session.keys.target_to_source,
                DIRECTION_TARGET_TO_SOURCE,
            )
        )

    def _handle(self, datagram: bytes, now: float) -> bool:
        """Process one datagram. Return True on a valid completion acknowledgement."""
        unpacked = unpack_packet(datagram)
        if unpacked is None:
            return False
        header, payload = unpacked
        if header.session_id != self._session.session_id:
            return False
        if header.packet_type in (PacketType.DATA, PacketType.CHECK):
            if len(datagram) == self._max_message_size:
                self._handle_stream_packet(header, payload, now)
        elif header.packet_type == PacketType.HANDSHAKE_CONFIRM:
            if self._opens_empty(header, payload):
                self._handle_confirmation(header.group_index, now)
        elif header.packet_type == PacketType.COMPLETION_ACK:
            return self._manifest_sha256 is not None and self._opens_empty(header, payload)
        return False

    def _opens_empty(self, header: PacketHeader, payload: bytes) -> bool:
        key = self._session.keys.source_to_target
        return open_control_packet(header, payload, key, DIRECTION_SOURCE_TO_TARGET) == b""

    def _handle_confirmation(self, counter: int, now: float) -> None:
        self._confirmed = True
        if counter > self._highest_confirmation:
            self._highest_confirmation = counter
            self._last_progress = now

    def _handle_stream_packet(self, header: PacketHeader, payload: bytes, now: float) -> None:
        if not self._groups.accepts(header):
            return
        if not self._groups.is_complete(header.group_index):
            if not self._groups.add(header, payload, now):
                return
            self._confirmed = True
            self._last_progress = now
            if not self._groups.is_complete(header.group_index):
                return
        self._last_ack = header.group_index
        self._send(PacketType.ACK, pack_ack(header.group_index))
        self._write_ready_groups()

    def _keep_alive(self) -> None:
        """Repeat the last ACK while files are created, so that source does not time out."""
        now = time.monotonic()
        self._last_progress = now
        if now >= self._next_keepalive:
            self._next_keepalive = now + self._timing.repeat_interval
            self._send(PacketType.ACK, pack_ack(self._last_ack))

    def _write_ready_groups(self) -> None:
        for data in self._groups.take_ready():
            if self._writer is None:
                self._writer = self._make_writer()
            self._writer.feed(data)
        if self._writer is None or self._manifest_sha256 is not None:
            return
        if self._groups.all_taken():
            self._manifest_sha256 = self._writer.finish()
            self._completion_deadline = time.monotonic() + self._timing.completion_timeout

    def _make_writer(self) -> StreamWriter:
        total_groups = self._groups.total_groups
        payload_size = self._max_message_size - HEADER_SIZE - TAG_SIZE
        group_bytes = self._groups.first_group_size * payload_size
        # Only a single group shows the exact stream length. Otherwise the last group may be short.
        slack = payload_size if total_groups == 1 else group_bytes
        return StreamWriter(self._output_dir, total_groups * group_bytes, slack, self._keep_alive)


def _prepare_output_dir(output_dir: Path) -> None:
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
    except FileExistsError as exc:
        raise TargetError("error: OUTPUT_DIR is not a directory") from exc
    except OSError as exc:
        raise TargetError("error: OUTPUT_DIR cannot be created") from exc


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
    timing = _Timing(idle_timeout, repeat_interval, completion_timeout)
    try:
        _prepare_output_dir(output_dir)
        with Channel(bind_addr, peer_addr, RECEIVE_TIMEOUT_SECONDS) as channel:
            session = _wait_for_session(channel, secret, idle_timeout)
            _Receiver(channel, session, output_dir, max_message_size, timing, err).run()
    except (TargetError, ControlCounterError) as exc:
        print(exc, file=err)
        return 1
    return 0
