from __future__ import annotations

import os
import sys
from pathlib import Path

from lib.crypto import load_secret
from lib.protocol import ConfigError, parse_group_data_packets, parse_max_message_size
from source.sender import run_source


def main() -> int:
    try:
        max_message_size = parse_max_message_size(os.environ)
        group_data_packets = parse_group_data_packets(os.environ)
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    secret = load_secret(os.environ)
    source_dir = Path(os.environ.get("SOURCE_DIR_CONTAINER", "/source"))
    return run_source(
        source_dir=source_dir,
        max_message_size=max_message_size,
        group_data_packets=group_data_packets,
        secret=secret,
        bind_addr=("0.0.0.0", 9200),
        peer_addr=("transporter", 7000),
        stderr=sys.stderr,
    )


if __name__ == "__main__":
    raise SystemExit(main())
