from __future__ import annotations

import io
from pathlib import Path

from target.receiver import run_target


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
