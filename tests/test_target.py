from __future__ import annotations

import hashlib
import io
import os
import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from lib.crypto import (
    DIRECTION_SOURCE_TO_TARGET,
    DIRECTION_TARGET_TO_SOURCE,
    SessionKeys,
    build_nonce,
    compute_handshake_mac,
    derive_session_keys,
    encrypt_payload,
    generate_keypair,
)
from lib.manifest import build_stream_prefix, scan_source_directory
from lib.protocol import (
    PROTOCOL_VERSION,
    PacketHeader,
    PacketType,
    make_control_packet,
    open_control_packet,
    pack_handshake,
    pack_header,
    unpack_ack,
    unpack_handshake,
    unpack_packet,
    unpack_repair,
    xor_bytes,
)
from target.receiver import run_target
from target.stream import StreamWriter, TargetError

SECRET = b"sec"
SESSION_ID = b"session1"
MESSAGE_SIZE = 200
PAYLOAD_SIZE = MESSAGE_SIZE - 40
GROUP_SIZE = 4
Packet = tuple[int, int]


def test_target_exits_1_when_output_dir_is_file(tmp_path: Path) -> None:
    f = tmp_path / "out"
    f.write_text("not a dir")
    stderr = io.StringIO()
    code = run_target(
        output_dir=f,
        max_message_size=512,
        secret=b"sec",
        bind_addr=("127.0.0.1", 0),
        peer_addr=("127.0.0.1", 9),
        stderr=stderr,
        idle_timeout=0.2,
        repeat_interval=0.05,
    )
    assert code == 1
    assert stderr.getvalue().strip() == "error: OUTPUT_DIR is not a directory"


def test_target_creates_missing_output_dir_and_times_out(tmp_path: Path) -> None:
    out_dir = tmp_path / "nested" / "output"
    stderr = io.StringIO()
    code = run_target(
        output_dir=out_dir,
        max_message_size=512,
        secret=b"sec",
        bind_addr=("127.0.0.1", 0),
        peer_addr=("127.0.0.1", 9),
        stderr=stderr,
        idle_timeout=0.2,
        repeat_interval=0.05,
    )
    assert out_dir.is_dir()
    assert code == 1
    assert stderr.getvalue().strip() == "error: idle timeout"


def make_stream(files: dict[str, bytes], tmp_path: Path) -> tuple[bytes, bytes]:
    """Return the stream and the manifest digest for a directory with these files."""
    source = tmp_path / "source"
    source.mkdir()
    for name, content in files.items():
        (source / name).parent.mkdir(parents=True, exist_ok=True)
        (source / name).write_bytes(content)
    _, manifest = scan_source_directory(source, print)
    body = b"".join(files[name] for name in sorted(files))
    return build_stream_prefix(manifest) + body, hashlib.sha256(manifest).digest()


def seal_stream(
    stream: bytes, keys: SessionKeys, group_size: int = GROUP_SIZE
) -> dict[Packet, bytes]:
    """Return every datagram of the stream by (group index, message index)."""
    chunks = [
        stream[i : i + PAYLOAD_SIZE].ljust(PAYLOAD_SIZE, b"\0")
        for i in range(0, len(stream), PAYLOAD_SIZE)
    ]
    groups = [chunks[i : i + group_size] for i in range(0, len(chunks), group_size)]
    packets: dict[Packet, bytes] = {}
    for g, group in enumerate(groups, 1):
        sealed: list[bytes] = []
        for m, chunk in enumerate(group, 1):
            header = stream_header(PacketType.DATA, g, len(groups), m, len(group) + 1)
            nonce = build_nonce(DIRECTION_SOURCE_TO_TARGET, g, m)
            sealed.append(encrypt_payload(keys.source_to_target, nonce, chunk, header))
            packets[g, m] = header + sealed[-1]
        check = len(group) + 1
        packets[g, check] = stream_header(
            PacketType.CHECK, g, len(groups), check, check
        ) + xor_bytes(sealed)
    return packets


def stream_header(kind: PacketType, g: int, total: int, m: int, messages: int) -> bytes:
    return pack_header(
        PacketHeader(
            PROTOCOL_VERSION, kind, SESSION_ID, g, total, m, messages, MESSAGE_SIZE - 24
        )
    )


class FakeSource:
    """Runs `run_target` in a thread, with the test in the place of the source."""

    def __init__(self, output_dir: Path) -> None:
        self.output_dir = output_dir
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.settimeout(2.0)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            self.target_addr: tuple[str, int] = probe.getsockname()
        self.stderr = io.StringIO()
        self.exit_code: int | None = None
        self.counters: list[int] = []
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()
        self.keys = self._shake_hands()

    def _run(self) -> None:
        self.exit_code = run_target(
            output_dir=self.output_dir,
            max_message_size=MESSAGE_SIZE,
            secret=SECRET,
            bind_addr=self.target_addr,
            peer_addr=self.sock.getsockname(),
            stderr=self.stderr,
            idle_timeout=1.0,
            repeat_interval=0.05,
            completion_timeout=0.4,
        )

    def _shake_hands(self) -> SessionKeys:
        private_key, public_key = generate_keypair()
        signed = bytes([PROTOCOL_VERSION, PacketType.HANDSHAKE]) + SESSION_ID + public_key
        mac = compute_handshake_mac(SECRET, signed)
        self.sock.settimeout(0.05)
        for _ in range(40):
            self.send(pack_handshake(PacketType.HANDSHAKE, SESSION_ID, public_key, mac))
            try:
                reply = unpack_handshake(self.sock.recv(65535))
            except OSError:
                continue
            assert reply is not None
            self.sock.settimeout(2.0)
            return derive_session_keys(private_key, reply.public_key, SESSION_ID, SECRET)
        raise AssertionError("no handshake reply")

    def send(self, *datagrams: bytes) -> None:
        for datagram in datagrams:
            self.sock.sendto(datagram, self.target_addr)

    def receive(self) -> tuple[PacketType, bytes]:
        """Return the next control message after the handshake."""
        while True:
            unpacked = unpack_packet(self.sock.recv(65535))
            if unpacked is None:
                continue
            header, payload = unpacked
            plain = open_control_packet(
                header, payload, self.keys.target_to_source, DIRECTION_TARGET_TO_SOURCE
            )
            assert plain is not None
            self.counters.append(header.group_index)
            return header.packet_type, plain

    def receive_until_completion(self) -> list[tuple[PacketType, bytes]]:
        messages = [self.receive()]
        while messages[-1][0] != PacketType.COMPLETION:
            messages.append(self.receive())
        return messages

    def acknowledge_completion(self) -> None:
        key = self.keys.source_to_target
        self.send(
            make_control_packet(
                PacketType.COMPLETION_ACK, SESSION_ID, 1, b"", key, DIRECTION_SOURCE_TO_TARGET
            )
        )
        self.join()

    def join(self) -> None:
        self.thread.join(timeout=3.0)
        assert not self.thread.is_alive()


@pytest.fixture
def fake(tmp_path: Path) -> Iterator[FakeSource]:
    source = FakeSource(tmp_path / "out")
    yield source
    source.thread.join(timeout=3.0)
    source.sock.close()


def acked_groups(messages: list[tuple[PacketType, bytes]]) -> list[int | None]:
    return [unpack_ack(plain) for kind, plain in messages if kind == PacketType.ACK]


def output_files(output_dir: Path) -> dict[str, bytes]:
    return {
        path.relative_to(output_dir).as_posix(): path.read_bytes()
        for path in output_dir.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("group_size", [1, GROUP_SIZE])
def test_lost_data_packets_are_rebuilt_without_repair(
    fake: FakeSource, tmp_path: Path, group_size: int
) -> None:
    files = {"a": bytes(range(256)) * 10}
    stream, digest = make_stream(files, tmp_path)
    packets = seal_stream(stream, fake.keys, group_size)
    fake.send(*(datagram for (_, m), datagram in packets.items() if m != 1))
    messages = fake.receive_until_completion()
    assert PacketType.REPAIR not in [kind for kind, _ in messages]
    assert messages[-1][1] == digest
    fake.acknowledge_completion()
    assert (fake.exit_code, fake.stderr.getvalue()) == (0, "")
    assert output_files(fake.output_dir) == files


def test_repair_lists_missing_indexes_and_later_groups_wait(
    fake: FakeSource, tmp_path: Path
) -> None:
    files = {"a": bytes(range(256)) * 10, "b/c": b"x" * 500}
    stream, _ = make_stream(files, tmp_path)
    packets = seal_stream(stream, fake.keys)
    lost = [packets.pop((1, 2)), packets.pop((1, 4))]
    fake.send(*reversed(packets.values()))

    repairs: list[tuple[int, list[int]] | None] = []
    while len(repairs) < 2:
        kind, plain = fake.receive()
        if kind == PacketType.REPAIR:
            repairs.append(unpack_repair(plain))
    assert repairs == [(1, [2, 4])] * 2
    assert output_files(fake.output_dir) == {}

    fake.send(*lost)
    fake.receive_until_completion()
    fake.acknowledge_completion()
    assert fake.exit_code == 0
    assert output_files(fake.output_dir) == files
    assert len(set(fake.counters)) == len(fake.counters)


def test_packet_of_complete_group_is_acknowledged_again(fake: FakeSource, tmp_path: Path) -> None:
    stream, _ = make_stream({"a": b"x" * 1000}, tmp_path)
    packets = seal_stream(stream, fake.keys)
    fake.send(*(packets[1, m] for m in range(1, GROUP_SIZE + 1)))
    assert acked_groups([fake.receive()]) == [1]
    fake.send(packets[1, 3])
    assert acked_groups([fake.receive()]) == [1]

    fake.send(*(datagram for (g, _), datagram in packets.items() if g > 1))
    fake.receive_until_completion()
    fake.send(packets[1, 1])
    messages = [fake.receive() for _ in range(4)]
    assert 1 in acked_groups(messages)
    fake.acknowledge_completion()


def test_forged_check_packets_do_no_harm(fake: FakeSource, tmp_path: Path) -> None:
    files = {"a": bytes(range(256)) * 10}
    stream, _ = make_stream(files, tmp_path)
    packets = seal_stream(stream, fake.keys)
    junk = b"j" * (MESSAGE_SIZE - 24)
    fake.send(
        stream_header(PacketType.CHECK, 1, 9999, 60000, 60000) + junk,
        stream_header(PacketType.CHECK, 200, 9999, 2, 2) + junk,
        stream_header(PacketType.CHECK, 2, 2**32 - 1, 2, 2) + junk,
    )
    fake.send(packets.pop((1, 1)), packets.pop((1, 2)), packets.pop((1, 3)))
    total = max(g for g, _ in packets)
    fake.send(stream_header(PacketType.CHECK, 1, total, 5, 5) + junk)
    fake.send(*packets.values())
    fake.receive_until_completion()
    fake.acknowledge_completion()
    assert fake.exit_code == 0
    assert output_files(fake.output_dir) == files


def test_check_packets_do_not_extend_the_idle_timeout(fake: FakeSource) -> None:
    check = stream_header(PacketType.CHECK, 1, 9, 5, 5) + b"j" * (MESSAGE_SIZE - 24)
    start = time.monotonic()
    while fake.thread.is_alive() and time.monotonic() - start < 2.0:
        fake.send(check)
        time.sleep(0.02)
    fake.join()
    assert (fake.exit_code, fake.stderr.getvalue()) == (1, "error: idle timeout\n")


def test_missing_completion_acknowledgement_is_a_warning(
    fake: FakeSource, tmp_path: Path
) -> None:
    stream, _ = make_stream({"empty": b""}, tmp_path)
    fake.send(*seal_stream(stream, fake.keys).values())
    fake.join()
    assert fake.exit_code == 0
    assert fake.stderr.getvalue() == "warning: completion acknowledgement not received\n"
    assert output_files(fake.output_dir) == {"empty": b""}


def test_hash_mismatch_ends_the_run(fake: FakeSource, tmp_path: Path) -> None:
    stream, _ = make_stream({"a": b"good", "b": b"x" * 900}, tmp_path)
    fake.send(*seal_stream(stream[:-1] + b"y", fake.keys).values())
    fake.join()
    assert (fake.exit_code, fake.stderr.getvalue()) == (1, "error: file hash mismatch: b\n")
    assert output_files(fake.output_dir) == {"a": b"good"}


def write_stream(output_dir: Path, stream: bytes, chunk_size: int) -> None:
    writer = StreamWriter(output_dir, len(stream), 1)
    try:
        for start in range(0, len(stream), chunk_size):
            writer.feed(stream[start : start + chunk_size])
        writer.finish()
    finally:
        writer.close()


@pytest.mark.parametrize("chunk_size", [1, 7, 10_000])
def test_stream_writer_keeps_difficult_names(tmp_path: Path, chunk_size: int) -> None:
    names = ["a", "a.partial", ".partial", ".partial.partial", "n" * 255, "d/e f", "zero"]
    files = {name: name.encode() * 3 for name in names} | {"zero": b""}
    stream, _ = make_stream(files, tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    write_stream(out, stream, chunk_size)
    assert output_files(out) == files


@pytest.mark.parametrize(
    "stream",
    [
        b"\xff\xff\xff\xff",
        build_stream_prefix(b"not json"),
        build_stream_prefix(b'{"entries":[{"path":"../x","type":"dir","size":0}]}'),
        build_stream_prefix(b'{"entries":[]}') + b"extra",
        build_stream_prefix(b'{"entries":[]}')[:-1],
    ],
)
def test_stream_writer_rejects_invalid_manifest(tmp_path: Path, stream: bytes) -> None:
    with pytest.raises(TargetError, match=r"^error: manifest is invalid$"):
        write_stream(tmp_path, stream, 3)
    assert list(tmp_path.iterdir()) == []


def test_stream_writer_reports_unwritable_file_and_removes_temp_file(tmp_path: Path) -> None:
    stream, _ = make_stream({"a": b"content"}, tmp_path)
    out = tmp_path / "out"
    (out / "a").mkdir(parents=True)
    with pytest.raises(TargetError, match=r"^error: cannot write output: a$"):
        write_stream(out, stream, 5)
    assert [path.name for path in out.iterdir()] == ["a"]


def test_stream_that_ends_inside_a_file_leaves_no_temp_file(tmp_path: Path) -> None:
    stream, _ = make_stream({"a": b"content"}, tmp_path)
    writer = StreamWriter(tmp_path, len(stream), 1)
    writer.feed(stream[:-2])
    with pytest.raises(TargetError, match=r"^error: manifest is invalid$"):
        writer.finish()
    writer.close()
    assert [path.name for path in tmp_path.iterdir()] == ["source"]


def test_handshake_with_a_wrong_secret_gets_no_reply(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(FakeSource, "_shake_hands", lambda _: SessionKeys(b"", b""))
    source = FakeSource(tmp_path / "out")
    _, public_key = generate_keypair()
    signed = bytes([PROTOCOL_VERSION, PacketType.HANDSHAKE]) + SESSION_ID + public_key
    mac = compute_handshake_mac(b"wrong", signed)
    source.sock.settimeout(0.1)
    for _ in range(5):
        source.send(pack_handshake(PacketType.HANDSHAKE, SESSION_ID, public_key, mac))
        with pytest.raises(TimeoutError):
            source.sock.recv(65535)
    source.join()
    source.sock.close()
    assert source.stderr.getvalue().strip() == "error: idle timeout"


def test_forged_completion_ack_is_dropped(fake: FakeSource, tmp_path: Path) -> None:
    stream, _ = make_stream({"a": b"x"}, tmp_path)
    fake.send(*seal_stream(stream, fake.keys).values())
    fake.receive_until_completion()
    forged = make_control_packet(
        PacketType.COMPLETION_ACK, SESSION_ID, 1, b"", b"K" * 32, DIRECTION_SOURCE_TO_TARGET
    )
    fake.send(forged)
    fake.join()
    assert "completion acknowledgement not received" in fake.stderr.getvalue()


def test_replayed_confirmation_does_not_reset_the_idle_timeout(fake: FakeSource) -> None:
    confirmation = make_control_packet(
        PacketType.HANDSHAKE_CONFIRM,
        SESSION_ID,
        1,
        b"",
        fake.keys.source_to_target,
        DIRECTION_SOURCE_TO_TARGET,
    )
    for _ in range(15):
        fake.send(confirmation)
        time.sleep(0.1)
    assert not fake.thread.is_alive()
    assert fake.stderr.getvalue().strip() == "error: idle timeout"


def test_many_empty_files_on_a_slow_disk_keep_both_sides_alive(
    fake: FakeSource, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_replace = os.replace

    def slow_replace(source: Path, target: Path) -> None:
        time.sleep(0.03)
        real_replace(source, target)

    monkeypatch.setattr("target.stream.os.replace", slow_replace)
    files = {f"{index:02d}": b"" for index in range(50)} | {"z": b"x" * 2000}  # 1.5 s of work
    packets = seal_stream(make_stream(files, tmp_path)[0], fake.keys)
    last_group = max(group for group, _ in packets)
    fake.send(*(packet for (group, _), packet in packets.items() if group < last_group))
    acks = [fake.receive() for _ in range(last_group - 1 + 20)]
    assert {kind for kind, _ in acks} == {PacketType.ACK}
    time.sleep(0.3)
    fake.send(*(packet for (group, _), packet in packets.items() if group == last_group))
    fake.receive_until_completion()
    fake.acknowledge_completion()
    assert output_files(fake.output_dir) == files
