# Implementation Plan 06: Docker, Compose, Tooling, Real Transfer Test, and README

## Scope
Package `source` and `target` into Docker images, write `docker-compose.yml`, configure `pyproject.toml`, `uv.lock`, `justfile`, end-to-end tests (with simulated faulty channel and real transporter), and update `README.md`.

## Owned Files
- `docker/source/Dockerfile`
- `docker/target/Dockerfile`
- `docker/entrypoint.py` (or shell wrapper validating `HOST_UID`/`HOST_GID` and dropping privileges)
- `docker-compose.yml`
- `pyproject.toml` and `uv.lock`
- `justfile`
- `tests/test_end_to_end.py`
- `tests/test_real_transfer.py`
- `README.md`

## Dependencies
- Plans 01 through 05.

## Decided Requirements
- Both Dockerfiles use `python:3.12-slim`, install locked dependencies with `uv`, validate `HOST_UID` and `HOST_GID` (exiting 1 with `error: HOST_UID or HOST_GID is missing` or `error: HOST_UID or HOST_GID is invalid`), drop privileges to `HOST_UID:HOST_GID`, and run `python -m source` / `python -m target`.
- `docker-compose.yml` defines `transporter` (`home-assignment/transporter:1.0`), `source`, and `target`, mounts `SOURCE_DIR` at `/source` and `OUTPUT_DIR` at `/output`, and passes `TRANSPORTER_MAX_MESSAGE_SIZE`, `HOST_UID`, `HOST_GID`, `TRANSFER_SECRET`, and `GROUP_DATA_PACKETS`. `transporter` uses `platform: linux/amd64`. All three services get `TRANSPORTER_MAX_MESSAGE_SIZE` from one variable with the default 1200. `source` and `target` have no restart policy.
- `justfile` provides recipes: `install`, `lint`, `typecheck`, `test` (unit tests with coverage printed), and `test-real` (real transfer through `home-assignment/transporter:1.0` verified with `verify.py`).
- `README.md` documents build/run/test, design decisions (including the sample secret note), and known issues (including XOR vs Reed-Solomon and skipped bonuses).

## Must-Pass Tests
1. `tests/test_end_to_end.py`: transfers nested directories, empty directories, empty files, multi-KB binary files, spaces and non-ASCII filenames over a simulated lossy/reordering/duplicating/corrupting UDP proxy without Docker.
2. `tests/test_real_transfer.py`: runs `docker compose up` with `home-assignment/transporter:1.0` on the output of `make-sample-data.py`, verifies the output with `verify.py`, and checks that `source` and `target` both exit 0 on their own. A second test stops the transporter during a transfer, and checks that both exit 1 with an `error:` line within 45 seconds.
3. `just lint`, `just typecheck`, and `just test` pass with zero errors and print coverage.

## Rework After the Review of 2026-12-27

The first version of this module was written before review decisions R1 through R4 (spec section 11). These parts had to change, and the code now does this:

- `tests/test_real_transfer.py` sends 32 KB. Use the 3 MB sample, and record the transfer time in the README.
- The test uses `--abort-on-container-exit`, which can stop `target` before it exits. Wait for both containers and check both exit codes.
- `docker/entrypoint.py` must call `os.setgroups([])` before `os.setgid`, so the process does not keep the groups of root.
- `README.md` describes the first version. Update these points when the code changes: the 1-second resend, the `.partial` sibling and its refusals, the file retry, and the known issue "In-Memory Packet Retention".
