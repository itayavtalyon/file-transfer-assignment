# File Transfer over an Unreliable Channel

Transfer a directory of files from `source` to `target` through the unreliable, insecure UDP `transporter`, ensuring exact byte-for-byte reconstruction and end-to-end authenticated encryption.

## Requirements

- Python 3.12+
- `uv`
- `just` (optional, for convenience recipes)
- Docker & Docker Compose with `home-assignment/transporter:1.0` loaded (`docker load -i transporter-1.0.tar`)

## Build, Run, and Test

### Run with Docker Compose

```bash
HOST_UID=$(id -u) \
HOST_GID=$(id -g) \
SOURCE_DIR=/path/to/source \
OUTPUT_DIR=/path/to/output \
TRANSPORTER_MAX_MESSAGE_SIZE=1200 \
docker compose up --build
```

Optional environment variables:
- `TRANSFER_SECRET`: pre-shared secret used to authenticate the handshake and mix into HKDF key derivation (defaults to the sample secret below if missing or empty).
- `GROUP_DATA_PACKETS`: number of data packets per parity group (default: `4`).
- `TRANSPORTER_SEED`: seed passed to the transporter container.

### Local Development, Lint, Type-Check, and Tests

```bash
just install      # uv sync
just lint         # uv run ruff check src tests
just typecheck    # uv run mypy (strict mode)
just test         # unit + simulated faulty-channel tests with coverage
just test-real    # real transfer through home-assignment/transporter:1.0
```

## Design Decisions

The full protocol specification is in `specs/communications.md`, and standalone module plans are in `implementation-plans/`.

- **Authenticated Key Exchange & Encryption:** Ephemeral X25519 key exchange authenticated with HMAC-SHA256 keyed by the UTF-8 pre-shared secret, followed by HKDF-SHA256 (salted with the 8-byte random session ID and mixing the pre-shared secret into the IKM) to derive separate 32-byte directional keys (`source-to-target` and `target-to-source`). Post-handshake packets use ChaCha20-Poly1305 with the 24-byte plaintext header as associated data (AAD) and a 12-byte big-endian nonce `(direction, group_index, message_index, 5 zero bytes)`.
- **Sample Secret Shortcut:** If `TRANSFER_SECRET` is unset or empty, both sides fall back to `sample-transfer-secret-not-for-production`. Storing a default secret in a repository is a bad practice for production systems; this shortcut exists solely so graders can run `docker compose up` out of the box without extra configuration.
- **Single Byte Stream & Fixed-Size Data Datagrams:** A 4-byte big-endian manifest length, the UTF-8 JSON manifest (sorted relative paths, directories, file IDs, sizes, and SHA-256 digests), and all file bytes in file ID order are concatenated into one byte stream and sliced into fixed `TRANSPORTER_MAX_MESSAGE_SIZE - 40` byte chunks (zero-padding the final chunk). Every data and check datagram is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes.
- **Grouped XOR Parity + Selective REPAIR:** Data packets are grouped into `GROUP_DATA_PACKETS` (default 4) data packets plus 1 XOR parity check packet over `(ciphertext || tag)`. Any single missing packet in a group is rebuilt locally and verified by its own Poly1305 tag without a round trip. Larger losses are recovered via selective single-batch `REPAIR` requests; whole-group loss is recovered by `source`'s 1-second resend timer.
- **Atomic File Writing & Cleanup:** `target` writes each file to a temporary `.partial` sibling (appending `.partial` once, so `X` becomes `X.partial` and `X.partial` becomes `X.partial.partial`), verifies SHA-256 before atomically replacing the final path, retries a failed file once via `REPAIR`, and removes temporary files on any failure. `source` rejects source paths ending in `.partial.partial` or colliding with any file's temporary path before sending.
- **Bounded Completion & Failure:** Both sides enforce a 30-second idle timeout reset only by new authenticated packets (duplicates do not reset it). `source` exits 0 only after receiving a valid `COMPLETION` carrying the manifest SHA-256 and sending `COMPLETION_ACK`. `target` exits 0 upon `COMPLETION_ACK`, or after 30 seconds of repeating `COMPLETION` (with a warning on stderr).
- **Control packet mark:** Control packets (types 3, 6, 7, 8, and 9) set `total_groups` and `total_messages` to `0`. A receiver drops a control packet that does not carry that mark.

## Known Issues and Out-of-Scope Items

- **The code is behind the spec.** The spec and plans were changed after a review (spec section 11, decisions R1-R4). The code still implements the first version. Until it catches up:
  - It sends one group at a time and waits for the ACK. Through the real transporter, the 3.4 MB sample was still incomplete after 100 seconds.
  - Both sides keep the whole transfer in memory.
  - It cannot send a transfer of more than about 65,000 groups (about 300 MB with 1200-byte messages), because the control counter overflows.
  - `source` refuses a directory that holds both `a` and `a.partial`, or a name that ends in `.partial.partial`. A file name near 255 bytes fails on `target`.
  - `source` skips an entry whose metadata it cannot read, with only a warning.
  - `source` sends the completion acknowledgement once. When it is lost, `target` exits 0 with a warning after 30 more seconds.
- **XOR Parity vs Reed-Solomon:** Each group uses a single XOR parity packet (recovering 1 loss per group) and falls back to `REPAIR` for 2+ losses. Reed-Solomon erasure coding would recover multi-packet bursts without round trips and is left for future work.
- **Bonuses Not Implemented:** The continuous-service bonus and multiple-transporters (`TRANSPORTER_INSTANCES=N`) bonus are not implemented. The session ID and manifest design leave room to add continuous service later.
- **In-Memory Packet Retention:** `source` keeps encrypted group packets in memory until exit so it can serve `REPAIR` requests for any earlier group. For multi-gigabyte directories, re-reading slices from disk on demand would reduce peak memory usage.
- **Fixed window and timers:** The window and the timers are constants chosen from measurements of the transporter's default profile. There is no congestion control and no round-trip measurement, so a channel with a much longer delay gets needless resends.
- **Long outages:** An outage longer than the 30-second idle timeout ends the transfer. There is no resume, so the next run starts from zero.
- **Output after a failure:** Files that were already verified stay in the output directory after a failed run.
- **Files that change during the transfer:** The run fails with an error. There is no snapshot of the source directory.
- **Files are read twice:** `source` reads every file once for its SHA-256 and once to send it, because the manifest goes first.
- **Manifest in memory:** Both sides hold the whole manifest in memory. That is a few hundred bytes for each file.
- **Visible metadata:** The packet header is authenticated but not encrypted. An observer can see the size and the timing of the transfer, but not names or contents.
- **Denial of service:** An attacker on the channel can always stop a transfer. For example, a handshake recorded from an earlier run with the same secret can occupy `target` until its timeout. The attacker cannot read data or change the output.
- **Skipped entries:** Symbolic links and special files are skipped with a warning.
- **Small messages:** The spec requires `TRANSPORTER_MAX_MESSAGE_SIZE` of at least 74 bytes, the size of a handshake.
