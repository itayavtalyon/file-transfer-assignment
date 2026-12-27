from __future__ import annotations

import filecmp
import json
import os
import shutil
import subprocess
import time
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest

from sample_data import write_sample_tree

REPO = Path(__file__).resolve().parent.parent
IMAGE = "home-assignment/transporter:1.0"


def _image_is_available() -> bool:
    if shutil.which("docker") is None:
        return False
    inspect = ["docker", "image", "inspect", IMAGE]
    return subprocess.run(inspect, capture_output=True, check=False).returncode == 0


pytestmark = [
    pytest.mark.real_transfer,
    pytest.mark.skipif(not _image_is_available(), reason=f"{IMAGE} is not available"),
]


class Compose:
    def __init__(self, source: Path, output: Path) -> None:
        self._project = f"fttest{uuid.uuid4().hex[:8]}"
        self._env = os.environ | {
            "SOURCE_DIR": str(source),
            "OUTPUT_DIR": str(output),
            "HOST_UID": str(os.getuid()),
            "HOST_GID": str(os.getgid()),
            "TRANSPORTER_MAX_MESSAGE_SIZE": "1200",
            "TRANSPORTER_SEED": "42",
        }

    def run(self, *arguments: str) -> str:
        done = subprocess.run(
            ["docker", "compose", "-p", self._project, *arguments],
            cwd=REPO,
            env=self._env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode == 0, done.stderr
        return done.stdout

    def exit_codes(self, timeout: float) -> dict[str, int]:
        """Wait until source and target exit on their own."""
        deadline = time.monotonic() + timeout
        while True:
            rows = [
                json.loads(line)
                for line in self.run("ps", "-a", "--format", "json").split("\n")
                if line
            ]
            codes = {
                row["Service"]: int(row["ExitCode"])
                for row in rows
                if row["Service"] != "transporter" and row["State"] == "exited"
            }
            if len(codes) == 2:
                return codes
            assert time.monotonic() < deadline, (
                f"still running after {timeout} s: {self.run('logs')}"
            )
            time.sleep(0.5)


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    source, output = tmp_path / "source", tmp_path / "output"
    source.mkdir()
    output.mkdir()
    return source, output


@pytest.fixture
def compose(dirs: tuple[Path, Path]) -> Iterator[Compose]:
    project = Compose(*dirs)
    try:
        yield project
    finally:
        project.run("down", "-v", "--rmi", "local")


def _assert_identical(source: Path, output: Path) -> None:
    entries = sorted(path.relative_to(source) for path in source.rglob("*"))
    assert entries == sorted(path.relative_to(output) for path in output.rglob("*"))
    for entry in entries:
        assert (source / entry).is_dir() == (output / entry).is_dir()
        if (source / entry).is_file():
            assert filecmp.cmp(source / entry, output / entry, shallow=False), entry


def test_transfer_is_exact_and_both_sides_exit_0(dirs: tuple[Path, Path], compose: Compose) -> None:
    write_sample_tree(dirs[0], large_file_bytes=3 * 1024 * 1024)
    compose.run("up", "-d", "--build")
    assert compose.exit_codes(timeout=60) == {"source": 0, "target": 0}, compose.run("logs")
    _assert_identical(*dirs)


def test_both_sides_exit_1_when_the_transporter_stops(
    dirs: tuple[Path, Path], compose: Compose
) -> None:
    write_sample_tree(dirs[0], large_file_bytes=200 * 1024 * 1024)
    compose.run("up", "-d", "--build")
    deadline = time.monotonic() + 20
    while not any(dirs[1].iterdir()):
        assert time.monotonic() < deadline, compose.run("logs")
        time.sleep(0.2)
    compose.run("kill", "transporter")
    assert compose.exit_codes(timeout=45) == {"source": 1, "target": 1}
    for service in ("source", "target"):
        assert "error: idle timeout" in compose.run("logs", service)
