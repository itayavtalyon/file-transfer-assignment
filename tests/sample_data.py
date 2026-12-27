from __future__ import annotations

import random
from pathlib import Path


def write_sample_tree(root: Path, large_file_bytes: int) -> None:
    """A tree with the cases the assignment names, plus one large file."""
    rng = random.Random(20261227)
    (root / "empty_dir").mkdir(parents=True)
    (root / "nested" / "a" / "b" / "c").mkdir(parents=True)
    (root / "nested" / "a" / "b" / "c" / "leaf.txt").write_text("leaf\n", encoding="utf-8")
    (root / "empty.txt").write_bytes(b"")
    (root / "מסמכים").mkdir()
    (root / "מסמכים" / "שלום עולם 📊.txt").write_text("שלום\n", encoding="utf-8")
    (root / "name.partial").write_bytes(b"1")
    (root / "name").write_bytes(b"2")
    (root / ("x" * 255)).write_bytes(b"3")
    (root / "small").mkdir()
    for index in range(200):
        (root / "small" / f"{index:03d}.dat").write_bytes(rng.randbytes(rng.randint(100, 4096)))
    (root / "large.bin").write_bytes(rng.randbytes(large_file_bytes))
