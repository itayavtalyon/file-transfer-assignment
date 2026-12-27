from __future__ import annotations

import os
import sys
from pathlib import Path

from lib.crypto import load_secret
from lib.protocol import ConfigError, parse_max_message_size
from target.receiver import run_target


def main() -> int:
    try:
        max_message_size = parse_max_message_size(os.environ)
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    secret = load_secret(os.environ)
    output_dir = Path(os.environ.get("OUTPUT_DIR_CONTAINER", "/output"))
    return run_target(
        output_dir=output_dir,
        max_message_size=max_message_size,
        secret=secret,
        bind_addr=("0.0.0.0", 9100),
        peer_addr=("transporter", 8000),
        stderr=sys.stderr,
    )


if __name__ == "__main__":
    raise SystemExit(main())
