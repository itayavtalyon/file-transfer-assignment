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
- `docker-compose.yml` defines `transporter` (`home-assignment/transporter:1.0`), `source`, and `target`, mounts `SOURCE_DIR` at `/source` and `OUTPUT_DIR` at `/output`, and passes `TRANSPORTER_MAX_MESSAGE_SIZE`, `HOST_UID`, `HOST_GID`, `TRANSFER_SECRET`, and `GROUP_DATA_PACKETS`.
- `justfile` provides recipes: `install`, `lint`, `typecheck`, `test` (unit tests with coverage printed), and `test-real` (real transfer through `home-assignment/transporter:1.0` verified with `verify.py`).
- `README.md` documents build/run/test, design decisions (including the sample secret note), and known issues (including XOR vs Reed-Solomon and skipped bonuses).

## Must-Pass Tests
1. `tests/test_end_to_end.py`: transfers nested directories, empty directories, empty files, multi-KB binary files, spaces and non-ASCII filenames over a simulated lossy/reordering/duplicating/corrupting UDP proxy without Docker.
2. `tests/test_real_transfer.py`: runs `docker compose up` with `home-assignment/transporter:1.0` on sample data and verifies exact match.
3. `just lint`, `just typecheck`, and `just test` pass with zero errors and print coverage.
