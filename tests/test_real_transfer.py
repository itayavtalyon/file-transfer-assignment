from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest


def _docker_and_transporter_available() -> bool:
    if shutil.which("docker") is None:
        return False
    info = subprocess.run(["docker", "info"], capture_output=True, check=False)
    if info.returncode != 0:
        return False
    img = subprocess.run(
        ["docker", "image", "inspect", "home-assignment/transporter:1.0"],
        capture_output=True,
        check=False,
    )
    return img.returncode == 0


@pytest.mark.real_transfer
@pytest.mark.skipif(
    not _docker_and_transporter_available(),
    reason="Docker daemon or home-assignment/transporter:1.0 image is not available",
)
def test_real_transfer_through_transporter(tmp_path: Path) -> None:
    repo_root = Path(__file__).resolve().parent.parent
    src_dir = tmp_path / "source"
    out_dir = tmp_path / "output"
    src_dir.mkdir()
    out_dir.mkdir()

    (src_dir / "empty_dir").mkdir()
    (src_dir / "nested" / "sub dir").mkdir(parents=True)
    (src_dir / "empty.txt").write_bytes(b"")
    (src_dir / "greeting.txt").write_text("Hello transporter! שלום\n", encoding="utf-8")
    (src_dir / "nested" / "sub dir" / "payload.bin").write_bytes(os.urandom(32_768))

    env = os.environ.copy()
    env.update(
        {
            "SOURCE_DIR": str(src_dir),
            "OUTPUT_DIR": str(out_dir),
            "HOST_UID": str(os.getuid()),
            "HOST_GID": str(os.getgid()),
            "TRANSPORTER_MAX_MESSAGE_SIZE": "1200",
            "TRANSPORTER_SEED": "42",
        }
    )

    project = f"fttest{os.getpid()}"
    try:
        up = subprocess.run(
            [
                "docker",
                "compose",
                "-p",
                project,
                "up",
                "--build",
                "--abort-on-container-exit",
                "--exit-code-from",
                "source",
                "transporter",
                "target",
                "source",
            ],
            cwd=repo_root,
            env=env,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert up.returncode == 0, f"compose failed:\nSTDOUT:\n{up.stdout}\nSTDERR:\n{up.stderr}"

        src_entries = sorted(p.relative_to(src_dir) for p in src_dir.rglob("*"))
        out_entries = sorted(p.relative_to(out_dir) for p in out_dir.rglob("*"))
        assert src_entries == out_entries
        for rel in src_entries:
            sp = src_dir / rel
            dp = out_dir / rel
            assert sp.is_dir() == dp.is_dir()
            if sp.is_file():
                assert sp.read_bytes() == dp.read_bytes()
    finally:
        subprocess.run(
            ["docker", "compose", "-p", project, "down", "-v", "--remove-orphans"],
            cwd=repo_root,
            env=env,
            capture_output=True,
            check=False,
        )
