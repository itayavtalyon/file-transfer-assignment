from __future__ import annotations

import os
import sys


def _parse_non_negative_int(raw: str) -> int | None:
    stripped = raw.strip()
    if not stripped:
        return None
    try:
        val = int(stripped, 10)
    except ValueError:
        return None
    return val if val >= 0 else None


def main() -> int:
    raw_uid = os.environ.get("HOST_UID")
    raw_gid = os.environ.get("HOST_GID")
    if raw_uid is None or raw_gid is None or raw_uid == "" or raw_gid == "":
        print("error: HOST_UID or HOST_GID is missing", file=sys.stderr)
        return 1

    uid = _parse_non_negative_int(raw_uid)
    gid = _parse_non_negative_int(raw_gid)
    if uid is None or gid is None:
        print("error: HOST_UID or HOST_GID is invalid", file=sys.stderr)
        return 1

    if os.geteuid() == 0:
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)

    os.execvp(sys.argv[1], sys.argv[1:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
