from __future__ import annotations

import io
from pathlib import Path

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
