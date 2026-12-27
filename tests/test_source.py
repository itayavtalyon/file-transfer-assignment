from __future__ import annotations

import hashlib
import io
import os
import socket
import threading
import time
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest

from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    TAG_SIZE,
    build_nonce,
    compute_handshake_mac,
    decrypt_payload,
    derive_session_keys,
    generate_keypair,
)
from lib.manifest import Manifest, build_stream_prefix, scan_source_directory
from lib.protocol import (
    HEADER_SIZE,
    PacketHeader,
    PacketType,
    make_control_packet,
    pack_ack,
    pack_handshake,
    pack_header,
    pack_repair,
    unpack_handshake,
    unpack_packet,
    xor_bytes,
)
from source.sender import run_source


def test_source_exits_1_when_source_dir_missing(tmp_path: Path) -> None:
    stderr = io.StringIO()
    code = run_source(
        source_dir=tmp_path / "does-not-exist",
        max_message_size=512,
        group_data_packets=4,
        secret=b"sec",
        bind_addr=("127.0.0.1", 0),
        peer_addr=("127.0.0.1", 9),
        stderr=stderr,
        idle_timeout=0.5,
        repeat_interval=0.1,
    )
    assert code == 1
    assert stderr.getvalue().strip() == "error: SOURCE_DIR is not a directory"


def test_source_exits_1_when_source_dir_is_file(tmp_path: Path) -> None:
    f = tmp_path / "file.txt"
    f.write_text("hi")
    stderr = io.StringIO()
    code = run_source(
        source_dir=f,
        max_message_size=512,
        group_data_packets=4,
        secret=b"sec",
        bind_addr=("127.0.0.1", 0),
        peer_addr=("127.0.0.1", 9),
        stderr=stderr,
        idle_timeout=0.5,
        repeat_interval=0.1,
    )
    assert code == 1
    assert stderr.getvalue().strip() == "error: SOURCE_DIR is not a directory"


def test_source_idle_timeout_exits_1(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_bytes(b"hello")
    stderr = io.StringIO()
    code = run_source(
        source_dir=tmp_path,
        max_message_size=512,
        group_data_packets=4,
        secret=b"sec",
        bind_addr=("127.0.0.1", 0),
        peer_addr=("127.0.0.1", 9),
        stderr=stderr,
        idle_timeout=0.25,
        repeat_interval=0.05,
    )
    assert code == 1
    assert stderr.getvalue().strip() == "error: idle timeout"


SECRET = b"sec"
SIZE = 512
CHUNK = SIZE - HEADER_SIZE - TAG_SIZE
Packet = tuple[PacketHeader, bytes]


class FakeTarget:
    """Runs source in a thread and speaks the target side of the protocol by hand."""

    def __init__(
        self, source_dir: Path, group_data_packets: int = 4, secret: bytes = SECRET
    ) -> None:
        self.secret = secret
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(3)
        self.stderr = io.StringIO()
        self.counter = 0
        self.code: int | None = None
        host, port = self.sock.getsockname()

        def run() -> None:
            self.code = run_source(
                source_dir=source_dir,
                max_message_size=SIZE,
                group_data_packets=group_data_packets,
                secret=SECRET,
                bind_addr=("127.0.0.1", 0),
                peer_addr=(host, port),
                stderr=self.stderr,
                idle_timeout=1.0,
                repeat_interval=0.05,
            )

        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()
        self._handshake()

    def _handshake(self) -> None:
        first = self.sock.recv(65535)
        second, self.peer = self.sock.recvfrom(65535)
        assert first == second  # source repeats the handshake until it gets a reply
        hello = unpack_handshake(second)
        assert hello is not None
        self.session_id = hello.session_id
        private_key, public_key = generate_keypair()
        self.keys = derive_session_keys(private_key, hello.public_key, self.session_id, self.secret)
        signed = bytes([1, PacketType.HANDSHAKE_REPLY]) + self.session_id + public_key
        mac = compute_handshake_mac(self.secret, signed)
        self.sock.sendto(
            pack_handshake(PacketType.HANDSHAKE_REPLY, self.session_id, public_key, mac), self.peer
        )

    def send(self, packet_type: PacketType, plaintext: bytes) -> None:
        self.counter += 1
        key = self.keys.target_to_source
        self.sock.sendto(
            make_control_packet(
                packet_type,
                self.session_id,
                self.counter,
                plaintext,
                key,
                DIRECTION_TARGET_TO_SOURCE,
            ),
            self.peer,
        )

    def receive(self, *types: PacketType) -> Packet:
        while True:
            packet = unpack_packet(self.sock.recv(65535))
            if packet is not None and packet[0].packet_type in types:
                return packet

    def receive_for(self, seconds: float, *types: PacketType) -> list[Packet]:
        deadline = time.monotonic() + seconds
        packets: list[Packet] = []
        while (left := deadline - time.monotonic()) > 0:
            self.sock.settimeout(left)
            try:
                packet = unpack_packet(self.sock.recv(65535))
            except TimeoutError:
                break
            if packet is not None and packet[0].packet_type in types:
                packets.append(packet)
        self.sock.settimeout(3)
        return packets

    def receive_stream(self) -> bytes:
        """Acknowledge every group and return the decrypted stream with its padding."""
        chunks: dict[tuple[int, int], bytes] = {}
        done: set[int] = set()
        total_groups = 1
        while len(done) < total_groups:
            header, payload = self.receive(PacketType.DATA)
            total_groups = header.total_groups
            group, index = header.group_index, header.message_index
            nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, group, index)
            chunks[group, index] = decrypt_payload(
                self.keys.source_to_target, nonce, payload, pack_header(header)
            )
            if all((group, i) in chunks for i in range(1, header.total_messages)):
                done.add(group)
                self.send(PacketType.ACK, pack_ack(group))
        return b"".join(chunks[key] for key in sorted(chunks))

    def finish(self) -> int | None:
        self.thread.join(5)
        assert not self.thread.is_alive()
        self.sock.close()
        return self.code


GROUP_TYPES = (PacketType.DATA, PacketType.CHECK)


def packets_per_group(packets: list[Packet]) -> Counter[int]:
    return Counter(header.group_index for header, _ in packets)


def test_stream_completion_and_ten_acks(tmp_path: Path) -> None:
    (tmp_path / "empty").write_bytes(b"")
    (tmp_path / "z.bin").write_bytes(os.urandom(300_000))
    _, manifest_bytes = scan_source_directory(tmp_path, print)
    expected = build_stream_prefix(manifest_bytes) + (tmp_path / "z.bin").read_bytes()
    padded_size = -(-len(expected) // CHUNK) * CHUNK

    target = FakeTarget(tmp_path)
    assert target.receive_stream() == expected.ljust(padded_size, b"\x00")

    target.send(PacketType.COMPLETION, b"\x00" * 32)
    assert target.receive_for(0.2, PacketType.COMPLETION_ACK) == []

    target.send(PacketType.COMPLETION, hashlib.sha256(manifest_bytes).digest())
    acks = target.receive_for(1.5, PacketType.COMPLETION_ACK)
    counters = [header.group_index for header, _ in acks]
    assert counters == list(range(counters[0], counters[0] + 10))
    assert target.finish() == 0
    assert target.stderr.getvalue() == ""


def test_window_resend_and_repair(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("lib.protocol.MAX_WINDOW_DATA_PACKETS", 256)
    (tmp_path / "a.bin").write_bytes(b"x" * (CHUNK * 128 * 4))
    target = FakeTarget(tmp_path, group_data_packets=128)  # window of 2 groups

    first = target.receive_for(0.15, *GROUP_TYPES)
    assert packets_per_group(first) == {1: 129, 2: 129}
    group_1 = [payload for header, payload in first if header.group_index == 1]
    assert xor_bytes(group_1[:-1]) == group_1[-1]

    resent = [target.receive(*GROUP_TYPES) for _ in first]
    assert resent == first

    target.send(PacketType.ACK, pack_ack(2))  # group 1 still holds the window
    target.send(PacketType.REPAIR, pack_repair(2, [1]))  # released group
    target.send(PacketType.REPAIR, pack_repair(1, [130]))  # no such message
    target.send(PacketType.REPAIR, pack_repair(1, [3, 129]))
    repaired = target.receive_for(0.1, *GROUP_TYPES)
    assert [(h.group_index, h.message_index) for h, _ in repaired] == [(1, 3), (1, 129)]

    target.send(PacketType.ACK, pack_ack(1))
    assert packets_per_group(target.receive_for(0.1, *GROUP_TYPES)) == {3: 129, 4: 129}

    for _ in range(12):  # a new ACK for a released group shows that target is alive
        target.send(PacketType.ACK, pack_ack(1))
        time.sleep(0.1)
    assert target.thread.is_alive()
    for _ in range(12):  # a replayed one does not
        target.counter -= 1
        target.send(PacketType.ACK, pack_ack(1))
        time.sleep(0.1)
    assert target.finish() == 1
    assert target.stderr.getvalue().strip() == "error: idle timeout"


def test_confirmations_continue_during_slow_scan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(b"hello")

    def slow_scan(source_dir: Path, warn: Callable[[str], None]) -> tuple[Manifest, bytes]:
        result = scan_source_directory(source_dir, warn)
        time.sleep(1.3)  # longer than the idle timeout
        path.write_bytes(b"hello, appended later")
        return result

    monkeypatch.setattr("source.sender.scan_source_directory", slow_scan)
    target = FakeTarget(tmp_path)
    counters: list[int] = []
    while True:
        header, _ = target.receive(PacketType.HANDSHAKE_CONFIRM, PacketType.DATA)
        if header.packet_type == PacketType.DATA:
            break
        counters.append(header.group_index)
    assert len(counters) >= 10
    assert counters == list(range(1, len(counters) + 1))

    assert target.receive_stream().rstrip(b"\x00").endswith(b"}]}hello")
    target.receive_for(0.05)
    assert target.receive_for(0.2, PacketType.HANDSHAKE_CONFIRM) == []
    assert target.finish() == 1


def test_file_that_became_shorter_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "a.txt"
    path.write_bytes(b"hello")

    def scan_then_truncate(source_dir: Path, warn: Callable[[str], None]) -> tuple[Manifest, bytes]:
        result = scan_source_directory(source_dir, warn)
        path.write_bytes(b"he")
        return result

    monkeypatch.setattr("source.sender.scan_source_directory", scan_then_truncate)
    target = FakeTarget(tmp_path)
    assert target.finish() == 1
    assert target.stderr.getvalue().strip() == "error: source file changed: a.txt"


def test_unresolvable_peer_ends_in_idle_timeout(tmp_path: Path) -> None:
    stderr = io.StringIO()
    code = run_source(
        source_dir=tmp_path,
        max_message_size=SIZE,
        group_data_packets=4,
        secret=SECRET,
        bind_addr=("127.0.0.1", 0),
        peer_addr=("no-such-host.invalid", 9),
        stderr=stderr,
        idle_timeout=0.2,
        repeat_interval=0.05,
    )
    assert code == 1
    assert stderr.getvalue().strip() == "error: idle timeout"


def test_reply_with_a_wrong_secret_is_dropped(tmp_path: Path) -> None:
    target = FakeTarget(tmp_path, secret=b"wrong")
    assert target.receive_for(0.3, PacketType.HANDSHAKE_CONFIRM, PacketType.DATA) == []
    assert target.finish() == 1
    assert target.stderr.getvalue().strip() == "error: idle timeout"
