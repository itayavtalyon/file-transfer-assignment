from __future__ import annotations

import io
import os
import random
import socket
import threading
import time
from pathlib import Path

from source.sender import run_source
from target.receiver import run_target


class FaultyUdpProxy:
    """In-process bidirectional unreliable UDP proxy for testing without Docker."""

    def __init__(
        self,
        *,
        max_size: int,
        drop_rate: float = 0.0,
        dup_rate: float = 0.0,
        corrupt_rate: float = 0.0,
        reorder_rate: float = 0.0,
        seed: int = 42,
    ) -> None:
        self.max_size = max_size
        self.drop_rate = drop_rate
        self.dup_rate = dup_rate
        self.corrupt_rate = corrupt_rate
        self.reorder_rate = reorder_rate
        self.rng = random.Random(seed)
        self.stop_event = threading.Event()

        self.from_source = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.from_source.bind(("127.0.0.1", 0))
        self.from_source.settimeout(0.02)

        self.from_target = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.from_target.bind(("127.0.0.1", 0))
        self.from_target.settimeout(0.02)

        self.source_listen_addr: tuple[str, int] | None = None
        self.target_listen_addr: tuple[str, int] | None = None
        self._threads: list[threading.Thread] = []

    @property
    def source_send_addr(self) -> tuple[str, int]:
        host, port = self.from_source.getsockname()
        return (str(host), int(port))

    @property
    def target_send_addr(self) -> tuple[str, int]:
        host, port = self.from_target.getsockname()
        return (str(host), int(port))

    def start(
        self,
        source_listen_addr: tuple[str, int],
        target_listen_addr: tuple[str, int],
    ) -> None:
        self.source_listen_addr = source_listen_addr
        self.target_listen_addr = target_listen_addr
        t1 = threading.Thread(
            target=self._pump,
            args=(self.from_source, target_listen_addr),
            daemon=True,
        )
        t2 = threading.Thread(
            target=self._pump,
            args=(self.from_target, source_listen_addr),
            daemon=True,
        )
        self._threads = [t1, t2]
        t1.start()
        t2.start()

    def _pump(self, sock: socket.socket, dest: tuple[str, int]) -> None:
        delayed: list[bytes] = []
        while not self.stop_event.is_set():
            try:
                data, _ = sock.recvfrom(65535)
            except TimeoutError:
                if delayed:
                    sock.sendto(delayed.pop(0), dest)
                continue
            except OSError:
                break

            if len(data) > self.max_size:
                continue
            if self.rng.random() < self.drop_rate:
                continue
            if self.rng.random() < self.corrupt_rate and len(data) > 0:
                idx = self.rng.randrange(len(data))
                mutated = bytearray(data)
                mutated[idx] ^= 0xFF
                data = bytes(mutated)
            if self.rng.random() < self.reorder_rate:
                delayed.append(data)
                if len(delayed) >= 2:
                    sock.sendto(delayed.pop(0), dest)
            else:
                sock.sendto(data, dest)
                if delayed:
                    sock.sendto(delayed.pop(0), dest)
            if self.rng.random() < self.dup_rate:
                sock.sendto(data, dest)

    def stop(self) -> None:
        self.stop_event.set()
        for t in self._threads:
            t.join(timeout=1.0)
        self.from_source.close()
        self.from_target.close()


def _pick_free_udp_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _assert_dirs_identical(src: Path, dst: Path) -> None:
    src_entries = sorted(p.relative_to(src) for p in src.rglob("*") if not p.is_symlink())
    dst_entries = sorted(p.relative_to(dst) for p in dst.rglob("*"))
    assert src_entries == dst_entries
    for rel in src_entries:
        sp = src / rel
        dp = dst / rel
        assert sp.is_dir() == dp.is_dir()
        if sp.is_file():
            assert sp.read_bytes() == dp.read_bytes()


def test_end_to_end_transfer_over_faulty_channel(tmp_path: Path) -> None:
    src_dir = tmp_path / "src"
    out_dir = tmp_path / "out"
    src_dir.mkdir()
    (src_dir / "empty_dir").mkdir()
    (src_dir / "nested" / "deep dir").mkdir(parents=True)
    (src_dir / "zero.bin").write_bytes(b"")
    (src_dir / "hello world.txt").write_text("Hello, world! שלום 🌍\n", encoding="utf-8")
    (src_dir / "nested" / "deep dir" / "blob.bin").write_bytes(os.urandom(12_345))
    (src_dir / "keep.partial").write_bytes(b"already has partial suffix")

    max_size = 300
    secret = b"test-secret-key"
    src_port = _pick_free_udp_port()
    dst_port = _pick_free_udp_port()

    proxy = FaultyUdpProxy(
        max_size=max_size,
        drop_rate=0.12,
        dup_rate=0.10,
        corrupt_rate=0.05,
        reorder_rate=0.15,
        seed=123,
    )
    proxy.start(("127.0.0.1", src_port), ("127.0.0.1", dst_port))

    src_err = io.StringIO()
    dst_err = io.StringIO()
    results: dict[str, int] = {}

    def _run_target() -> None:
        results["target"] = run_target(
            output_dir=out_dir,
            max_message_size=max_size,
            secret=secret,
            bind_addr=("127.0.0.1", dst_port),
            peer_addr=proxy.target_send_addr,
            stderr=dst_err,
            idle_timeout=15.0,
            repeat_interval=0.1,
            completion_timeout=3.0,
        )

    def _run_source() -> None:
        results["source"] = run_source(
            source_dir=src_dir,
            max_message_size=max_size,
            group_data_packets=4,
            secret=secret,
            bind_addr=("127.0.0.1", src_port),
            peer_addr=proxy.source_send_addr,
            stderr=src_err,
            idle_timeout=15.0,
            repeat_interval=0.1,
        )

    t_target = threading.Thread(target=_run_target)
    t_source = threading.Thread(target=_run_source)
    t_target.start()
    time.sleep(0.05)
    t_source.start()
    t_source.join(timeout=20.0)
    t_target.join(timeout=20.0)
    proxy.stop()

    assert results.get("source") == 0, f"source failed: {src_err.getvalue()}"
    assert results.get("target") == 0, f"target failed: {dst_err.getvalue()}"
    _assert_dirs_identical(src_dir, out_dir)
