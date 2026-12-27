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

- **Authenticated Key Exchange & Encryption:** Ephemeral X25519 key exchange authenticated with HMAC-SHA256 keyed by the UTF-8 pre-shared secret, followed by HKDF-SHA256 (salted with the 8-byte random session ID and mixing the pre-shared secret into the IKM) to derive separate 32-byte directional keys (`source-to-target` and `target-to-source`). Post-handshake packets use ChaCha20-Poly1305 with the 24-byte plaintext header as associated data (AAD) and a 12-byte big-endian nonce `(direction, group_index, message_index, 5 zero bytes)`. A resend repeats the same bytes, and every control message takes a new counter, so no nonce is used for two different messages.
- **Sample Secret Shortcut:** If `TRANSFER_SECRET` is unset or empty, both sides fall back to `sample-transfer-secret-not-for-production`. Storing a default secret in a repository is a bad practice for production systems; this shortcut exists solely so graders can run `docker compose up` out of the box without extra configuration.
- **Single Byte Stream & Fixed-Size Data Datagrams:** A 4-byte big-endian manifest length, the UTF-8 JSON manifest (sorted relative paths, directories, file IDs, sizes, and SHA-256 digests), and all file bytes in file ID order are concatenated into one byte stream and sliced into fixed `TRANSPORTER_MAX_MESSAGE_SIZE - 40` byte chunks (zero-padding the final chunk). Every data and check datagram is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes.
- **Groups in a window, XOR parity, REPAIR:** `source` keeps 256 data packets in flight (64 groups at the default `GROUP_DATA_PACKETS=4`) instead of waiting for each group. Each group has 1 XOR parity packet over `(ciphertext || tag)`, so `target` rebuilds one missing packet without a round trip and checks it with that packet's own Poly1305 tag. `target` asks for larger losses with a `REPAIR` per group, and `source` resends a group that gets no answer for 0.2 seconds.
- **Why these numbers:** We measured the transporter as a black box. About 10% of the messages were lost or damaged, more than 40% arrived out of order, and the delay was up to 68 ms. The timers sit just above that delay.
- **Streaming and atomic writes:** `source` reads files while it sends, and releases a group after its ACK. `target` writes files in order through one temporary file in the output root, hashes the bytes as it writes them, and renames the file only when its SHA-256 matches. Memory use depends on the window and the manifest, not on the size of the data.
- **No retry after a bad hash:** Every packet is authenticated, so a wrong file hash means the source file changed, and a resend would carry the same bytes. The run fails with a clear error.
- **Bounded completion and failure:** Both sides stop with an error after 30 seconds without progress. Duplicates do not count as progress. `source` exits 0 only after an authenticated completion message that carries the SHA-256 of the manifest. It then sends its acknowledgement 10 times over 1 second, so that `target` rarely has to wait for its own timeout.
- **Control packet mark:** Control packets (types 3, 6, 7, 8, and 9) set `total_groups` and `total_messages` to `0`. A receiver drops a control packet that does not carry that mark.

## Known Issues and Out-of-Scope Items

- **XOR Parity vs Reed-Solomon:** Each group uses a single XOR parity packet (recovering 1 loss per group) and falls back to `REPAIR` for 2+ losses. Reed-Solomon erasure coding would recover multi-packet bursts without round trips and is left for future work.
- **Bonuses Not Implemented:** The continuous-service bonus and multiple-transporters (`TRANSPORTER_INSTANCES=N`) bonus are not implemented. The session ID and manifest design leave room to add continuous service later.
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
