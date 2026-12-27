# Communications Specification

This specification defines the protocol and program behavior for `source` and `target`.
It is derived from the answered design questions Q1 through Q127.
Every item in this specification is decided.

## 1. Scope and Goals

- `source` reads a directory and sends its contents through `transporter`.
- `target` receives datagrams from `transporter` and rebuilds the directory.
- The rebuilt directory must be an exact copy of the source directory:
  - Every file is byte-for-byte identical.
  - Every directory exists, including nested directories and empty directories.
  - Files may have any size, including 0 bytes.
  - File names and directory names may contain spaces and non-ASCII UTF-8 characters.
- `source` and `target` do not transfer permissions, owners, or timestamps.
- `source` and `target` protect data in transit against loss, reordering, duplication, corruption, eavesdropping, modification, and injection.
- `source` and `target` exchange data only through `transporter`.
- Continuous service and multiple transporters are out of scope for this version.
- The core protocol keeps a session ID and manifest structure so continuous service can be added in a later version.

## 2. Network Addresses and Ports

- `source` binds UDP port 9200 on all interfaces (`0.0.0.0`).
- `source` sends UDP datagrams to `transporter:7000`.
- `target` binds UDP port 9100 on all interfaces (`0.0.0.0`).
- `target` sends UDP datagrams to `transporter:8000`.
- Every message is one UDP datagram whose length is at most `TRANSPORTER_MAX_MESSAGE_SIZE` bytes.

## 3. Environment Variables and Configuration

### 3.1 `TRANSPORTER_MAX_MESSAGE_SIZE`

- Both `source` and `target` read `TRANSPORTER_MAX_MESSAGE_SIZE` from the environment.
- If `TRANSPORTER_MAX_MESSAGE_SIZE` is missing or is not an integer, the program prints `error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid` to stderr and exits with code 1.
- If `TRANSPORTER_MAX_MESSAGE_SIZE` cannot hold the 24-byte header, the 16-byte authentication tag, and 1 byte of payload (41 bytes), the program prints `error: TRANSPORTER_MAX_MESSAGE_SIZE is too small` to stderr and exits with code 1.

### 3.2 `GROUP_DATA_PACKETS`

- `source` reads `GROUP_DATA_PACKETS` from the environment.
- If `GROUP_DATA_PACKETS` is unset, `source` uses the default value 4.
- `GROUP_DATA_PACKETS` must be an integer greater than or equal to 1 and less than or equal to 65534 (so `total_messages = group_data_packets + 1` fits in 2 bytes).
- If `GROUP_DATA_PACKETS` is invalid, `source` prints `error: GROUP_DATA_PACKETS is invalid` to stderr and exits with code 1.

### 3.3 `TRANSFER_SECRET`

- Both `source` and `target` read `TRANSFER_SECRET` from the environment.
- If `TRANSFER_SECRET` is missing or is an empty string, both sides use the sample secret `sample-transfer-secret-not-for-production`.
- Both sides encode the pre-shared secret as UTF-8 bytes.

### 3.4 `SOURCE_DIR` and `OUTPUT_DIR`

- In Docker Compose, `SOURCE_DIR` on the host is mounted at `/source` in the `source` container, and `source` reads `/source`.
- In Docker Compose, `OUTPUT_DIR` on the host is mounted at `/output` in the `target` container, and `target` writes `/output`.
- If the source directory is missing or is not a directory, `source` prints `error: SOURCE_DIR is not a directory` to stderr and exits with code 1.
- If the output directory does not exist, `target` creates it and any missing parent directories.
- If `target` cannot create the output directory, `target` prints `error: OUTPUT_DIR cannot be created` to stderr and exits with code 1.
- If the output path exists and is not a directory, `target` prints `error: OUTPUT_DIR is not a directory` to stderr and exits with code 1.

### 3.5 `HOST_UID` and `HOST_GID`

- Both containers read `HOST_UID` and `HOST_GID`.
- If either `HOST_UID` or `HOST_GID` is missing, the container prints `error: HOST_UID or HOST_GID is missing` to stderr and exits with code 1.
- If either `HOST_UID` or `HOST_GID` is not an integer, the container prints `error: HOST_UID or HOST_GID is invalid` to stderr and exits with code 1.
- Both containers run the application process as `HOST_UID:HOST_GID`.

## 4. Timers and Exit Codes

- The idle timeout is 30 seconds.
- The repeat interval for handshake, handshake reply, handshake confirmation, whole-group resend, ACK, REPAIR, and completion is 1 second.
- Only new authenticated data or a new authenticated control message resets the idle timeout.
- Duplicate packets do not reset the idle timeout.
- When the idle timeout expires on either side, that side prints `error: idle timeout` to stderr and exits with code 1.
- After an idle timeout, a new session does not start in this version.
- Every failure exits with code 1.
- Errors and warnings go to stderr.
- `source` and `target` do not print a coverage line.
- `source` exits with code 0 only after it receives a valid completion message and sends the completion acknowledgement.
- `target` exits with code 0 after it receives the completion acknowledgement, or after repeating completion for 30 seconds without receiving the acknowledgement.
- When `target` exits with code 0 after 30 seconds without receiving the completion acknowledgement, `target` prints `warning: completion acknowledgement not received` to stderr.

## 5. Cryptography

### 5.1 Key Exchange and Handshake Authentication

- Both sides generate a fresh ephemeral X25519 key pair for the session.
- `source` generates a random 8-byte session ID.
- Handshake messages (type 1 and type 2) are not encrypted.
- Handshake messages are authenticated with HMAC-SHA256 keyed by the UTF-8 pre-shared secret bytes.
- The HMAC input is the concatenation of `version` (1 byte), `type` (1 byte), `session_id` (8 bytes), and the sender's X25519 raw public key (32 bytes).
- If a handshake datagram has an invalid MAC, the receiver drops it and does not reply.
- If a handshake datagram carries 32 bytes that are not a usable X25519 public key, the receiver drops it and does not reply.

### 5.2 Key Derivation

- Both sides compute the 32-byte X25519 shared secret.
- Both sides derive two 32-byte symmetric keys using HKDF-SHA256:
  - Salt: the 8-byte `session_id`.
  - Input key material: the 32-byte X25519 shared secret followed by the UTF-8 pre-shared secret bytes.
  - Info for the `source`-to-`target` key: ASCII bytes `source-to-target`.
  - Info for the `target`-to-`source` key: ASCII bytes `target-to-source`.

### 5.3 Authenticated Encryption and Nonces

- All post-handshake encrypted packets use ChaCha20-Poly1305 with a 16-byte authentication tag.
- The plaintext 24-byte packet header is passed as associated data (AAD).
- Each ChaCha20-Poly1305 nonce is 12 bytes, big-endian:
  - Byte 0: direction (`0` for `source` to `target`, `1` for `target` to `source`).
  - Bytes 1..4: `group_index` (4 bytes, unsigned big-endian).
  - Bytes 5..6: `message_index` (2 bytes, unsigned big-endian).
  - Bytes 7..11: 5 zero bytes (`0x00 0x00 0x00 0x00 0x00`).
- Control messages (types 3, 6, 7, 8, and 9) use `group_index = 0` and a per-direction control counter starting at 1 in `message_index`.
- The control counter increases by 1 for each new control message in that direction.
- A repeat of the same control message keeps the same control counter.
- If the control counter reaches 65536, the sender prints `error: control counter overflow` to stderr and exits with code 1.
- If an encrypted packet fails ChaCha20-Poly1305 authentication, the receiver drops it and does not reply.

## 6. Wire Format

All multi-byte integers are unsigned big-endian.
Protocol version is `1`.

### 6.1 Packet Types

| Value | Name | Direction |
|---:|---|---|
| 1 | Handshake | `source` -> `target` |
| 2 | Handshake reply | `target` -> `source` |
| 3 | Handshake confirmation | `source` -> `target` |
| 4 | Data | `source` -> `target` |
| 5 | Check | `source` -> `target` |
| 6 | ACK | `target` -> `source` |
| 7 | REPAIR | `target` -> `source` |
| 8 | Completion | `target` -> `source` |
| 9 | Completion acknowledgement | `source` -> `target` |

### 6.2 Handshake Datagram Layout (Types 1 and 2, 74 bytes)

| Offset | Length | Field |
|---:|---:|---|
| 0 | 1 | `version` (= 1) |
| 1 | 1 | `type` (1 or 2) |
| 2 | 8 | `session_id` |
| 10 | 32 | `public_key` (raw X25519 public key) |
| 42 | 32 | `mac` (HMAC-SHA256 over bytes 0..41) |

### 6.3 Normal Packet Header Layout (Types 3 through 9, 24 bytes)

| Offset | Length | Field |
|---:|---:|---|
| 0 | 1 | `version` (= 1) |
| 1 | 1 | `type` (3..9) |
| 2 | 8 | `session_id` |
| 10 | 4 | `group_index` |
| 14 | 4 | `total_groups` |
| 18 | 2 | `message_index` |
| 20 | 2 | `total_messages` |
| 22 | 2 | `payload_length` |

- `payload_length` is the number of bytes after the 24-byte header, including the 16-byte authentication tag.
- Control packets (types 3, 6, 7, 8, and 9) set `total_groups = 0` and `total_messages = 0`. These zeros are the mark of a control packet.
- A packet of type 3, 6, 7, 8, or 9 whose `total_groups` is not 0, or whose `total_messages` is not 0, is dropped without reply.

### 6.4 Datagrams and Packet Sizes

- Every data datagram (type 4) is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes: 24-byte header + `P`-byte ciphertext + 16-byte Poly1305 tag, where `P = TRANSPORTER_MAX_MESSAGE_SIZE - 40`.
- Every check datagram (type 5) is also exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes.
- Control datagrams (types 1, 2, 3, 6, 7, 8, and 9) may be shorter than `TRANSPORTER_MAX_MESSAGE_SIZE`.
- Any datagram that is too short, has an unknown `type`, has `version != 1`, or has a length that does not match `24 + payload_length` (for types 3..9) or 74 bytes (for types 1..2) is dropped without reply and treated as lost.
- Any datagram carrying a `session_id` different from the active session is dropped without reply.

### 6.5 Control Payloads (Plaintext Before Encryption)

- Handshake confirmation (type 3): 0 bytes (empty payload).
- ACK (type 6): 4 bytes, big-endian `group_index`.
- REPAIR (type 7): 4 bytes `group_index`, then 2 bytes `count`, then `count` entries of 2-byte big-endian missing `message_index` values.
  - A REPAIR datagram lists as many missing indexes as fit in one datagram of at most `TRANSPORTER_MAX_MESSAGE_SIZE` bytes.
  - If a REPAIR payload is malformed (wrong length, `count == 0`, or invalid indexes), `source` drops it and does not reply.
- Completion (type 8): 32 bytes, raw SHA-256 digest of the manifest bytes.
- Completion acknowledgement (type 9): 0 bytes (empty payload).
- If any control payload has the wrong length, the receiver drops it and does not reply.

## 7. Byte Stream, Groups, and Parity

### 7.1 Single Byte Stream

- `source` constructs one contiguous byte stream:
  1. A 4-byte big-endian unsigned integer giving the byte length of the UTF-8 manifest JSON.
  2. The UTF-8 manifest JSON bytes.
  3. The raw bytes of each regular file, in file ID order (sorted relative path order).
- `source` slices this byte stream into fixed-size chunks of `P = TRANSPORTER_MAX_MESSAGE_SIZE - 40` bytes.
- If the final slice is shorter than `P` bytes, `source` pads it with `0x00` bytes to length `P`.
- `target` uses the 4-byte manifest length and the file sizes in the manifest to determine where the real stream ends and discards trailing padding bytes.

### 7.2 Grouping and Indexing

- Group indexes start at 1 and run to `total_groups`.
- Message indexes within each group start at 1 and run to `total_messages`.
- Each group contains `k` data packets (`1 <= k <= GROUP_DATA_PACKETS`) with `message_index` `1..k`, plus 1 check packet with `message_index = k + 1`.
- `total_messages` in each group equals `k + 1`.
- All groups before the last group have `k = GROUP_DATA_PACKETS`.
- The last group has `1 <= k <= GROUP_DATA_PACKETS`.
- The global data packet number counts only data packets and skips check packets.
- For group `g` (1-based) and data message index `m` (1-based, `1 <= m <= k`), the 0-based global data packet index is `(g - 1) * GROUP_DATA_PACKETS + (m - 1)`, and its byte offset in the stream is that index multiplied by `P`.
- Any data or check packet with `group_index == 0`, `group_index > total_groups`, `message_index == 0`, or `message_index > total_messages` is dropped without reply.

### 7.3 XOR Parity Check Packet (Type 5)

- For each group, `source` computes the byte-wise XOR of the `(ciphertext || tag)` bytes of all `k` data packets in that group.
- Each data packet's `(ciphertext || tag)` is `P + 16 = TRANSPORTER_MAX_MESSAGE_SIZE - 24` bytes.
- When exactly 1 data packet is missing in a group and `target` has the other `k - 1` data packets plus the check packet, `target` XORs the check payload with the `(ciphertext || tag)` of the received data packets to recover the missing packet's `(ciphertext || tag)`.
- `target` then reconstructs the missing packet's 24-byte header and authenticates and decrypts the rebuilt packet with ChaCha20-Poly1305.
- Check packets carry the raw `(P + 16)`-byte XOR of `(ciphertext || tag)` with no extra ChaCha20-Poly1305 tag, so every check datagram is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes. Any rebuilt data packet is authenticated with its own ChaCha20-Poly1305 tag against its reconstructed 24-byte header.

## 8. Paths, Manifest, and Files

### 8.1 Source Directory Scan and Path Validation

- `source` walks the source directory and skips symbolic links and special files (such as FIFOs, sockets, and device nodes).
- For each skipped entry, `source` prints `warning: skipped <path>` to stderr, where `<path>` is the relative path using `/` separators.
- Relative paths use `/` as the separator and are sorted by Unicode code point (Python `sorted` on `str`).
- A path is unsafe if it is empty, starts with `/`, contains an empty segment (`//` or trailing `/`), contains a `.` segment, contains a `..` segment, or is duplicated.
- If a path is unsafe, the program prints `error: unsafe path: <path>` to stderr and exits with code 1.
- If any source path ends with `.partial.partial`, `source` prints `error: source path ends with .partial.partial: <path>` to stderr and exits with code 1 before sending.

### 8.2 Temporary File Naming and Collision Check

- When `target` writes a file whose final relative path is `X`, its temporary file path is:
  - `X.partial` if `X` does not end with `.partial`.
  - `X.partial` + `.partial` (that is, `X` plus one `.partial` suffix, resulting in `...partial.partial`) if `X` already ends with `.partial`.
  - In both cases, `.partial` is appended once to the final name, so a file named `foo` uses `foo.partial` and a file named `foo.partial` uses `foo.partial.partial`.
- Before sending, `source` computes the temporary path for every source file.
- If the temporary path of any source file equals another source path (file or directory), `source` prints `error: temporary path collides with source path: <path>` to stderr and exits with code 1 before sending.

### 8.3 Manifest JSON Format

- The manifest is UTF-8 encoded JSON representing an object with exactly one key, `entries`, whose value is a list.
- Each entry is a JSON object:
  - Directory entry: `{"path": "<rel>", "type": "dir", "size": 0}` (no `id`, no `sha256`, no extra keys).
  - File entry: `{"path": "<rel>", "type": "file", "size": <int >= 0>, "id": <int >= 1>, "sha256": "<64 lowercase hex>"}` (no extra keys).
- File `id` values start at 1 and increase by 1 in sorted path order.
- A manifest is invalid in any of these cases:
  - The 4-byte manifest length is larger than the rest of the stream.
  - The manifest bytes are not valid UTF-8.
  - The manifest bytes are not valid JSON.
  - The JSON contains duplicate keys.
  - The top-level JSON value is not an object with exactly the key `entries`.
  - `entries` is not a list.
  - Any entry is not an object, has an extra key, or is missing `path`, `type`, or `size`.
  - `type` is neither `file` nor `dir`.
  - `path` is not a string, or is unsafe, or appears as both a file and a directory (or conflicts as a file ancestor of another path).
  - `size` is not an integer, is a boolean, or is less than 0.
  - A directory entry has `size != 0`, or contains `id` or `sha256`.
  - A file entry is missing `id` or `sha256`, has a non-integer or boolean `id`, or has file IDs that are not `1, 2, 3, ...` in sorted path order.
  - `sha256` is not 64 lowercase hexadecimal characters.
  - The stream length does not match `4 + manifest_length + sum(file_sizes)` (up to the trailing zero padding in the final data packet).

### 8.4 Writing Files on `target`

- When `target` accepts the manifest, `target` creates every listed directory, including empty directories.
- `target` writes received file bytes to the file's temporary file next to the final path.
- As soon as all bytes of a file are received, `target` computes its SHA-256 digest.
- If the SHA-256 digest matches the manifest, `target` atomically replaces the final path with the temporary file.
- If the SHA-256 digest does not match:
  - `target` discards the file's bytes, treats all data packets carrying that file as missing, and requests them again with REPAIR (one retry per file).
  - If the file's SHA-256 digest fails a second time, `target` deletes its temporary files, prints `error: file hash mismatch: <path>` to stderr, and exits with code 1.
- On any failure, `target` deletes its temporary files before exiting, and leaves files and directories that were already written as final output.

## 9. Protocol State Machines

### 9.1 Handshake

1. `source` sends Handshake (type 1) with its random 8-byte `session_id`, X25519 public key, and HMAC-SHA256, repeating every 1 second until it receives a valid Handshake reply (type 2) or hits the 30-second idle timeout.
2. When `target` receives a valid Handshake (type 1) while no session is active, `target` adopts `session_id`, derives both session keys, and sends Handshake reply (type 2) every 1 second until it receives an authenticated Handshake confirmation (type 3) or an authenticated data packet (type 4) for that session, or hits the 30-second idle timeout.
3. While a session is active, `target` drops any Handshake (type 1) carrying a different `session_id`.
4. When `source` receives a valid Handshake reply (type 2) for its `session_id`, `source` derives both session keys, sends Handshake confirmation (type 3), and begins sending group 1.
5. `source` repeats Handshake confirmation (type 3) with the same control counter every 1 second until it receives an authenticated ACK, REPAIR, or completion from `target`, or hits the 30-second idle timeout.

### 9.2 Group Transfer, ACK, and REPAIR

1. `source` sends all data packets and the check packet for the current group `g`.
2. `source` keeps every data packet and check packet in memory until `source` exits, so it can answer REPAIR requests for any earlier group.
3. If `source` receives no ACK and no REPAIR for 1 second after sending group `g`, `source` resends group `g` every 1 second until an ACK or REPAIR arrives, or until the 30-second idle timeout.
4. When `target` receives all data packets of group `g` (directly or via XOR parity rebuild), `target` sends ACK(g) every 1 second until `source` sends packets of group `g + 1` (or until `target` enters the completion phase after the final group).
5. When `target` is missing packets in group `g` and cannot rebuild them with parity, `target` sends one REPAIR request at a time naming group `g` and as many missing message indexes as fit in one datagram.
6. `target` repeats that REPAIR request every 1 second (keeping the same control counter) until every named packet has arrived or been rebuilt, and then sends the next REPAIR batch if packets are still missing.
7. When `source` receives a valid REPAIR for any group `g`, `source` resends the requested packets of group `g`.
8. When `source` receives ACK(g) for the current group `g < total_groups`, `source` advances to group `g + 1`.

### 9.3 Unusable Manifest Retry

- When `target` has received all data packets covering the 4-byte manifest length and manifest bytes, `target` parses and validates the manifest.
- If the manifest is invalid, `target` discards the manifest bytes and sends REPAIR requests (one REPAIR at a time) for the data packets covering the manifest, once.
- If the manifest is still invalid after that retry, `target` deletes its temporary files, prints `error: manifest is invalid` to stderr, and exits with code 1.

### 9.4 Completion

1. When `target` has created all directories and verified and renamed all files, `target` sends Completion (type 8) carrying the 32-byte SHA-256 digest of the manifest bytes.
2. `target` repeats Completion every 1 second (keeping the same control counter) until it receives Completion acknowledgement (type 9) or 30 seconds elapse.
3. When `source` receives an authenticated Completion (type 8), `source` checks that the 32-byte digest matches the SHA-256 of the manifest bytes it sent.
4. If the digest does not match, `source` drops the Completion packet and does not send Completion acknowledgement.
5. If the digest matches, `source` sends Completion acknowledgement (type 9) and exits with code 0.
6. When `target` receives an authenticated Completion acknowledgement (type 9), `target` exits with code 0.
7. If 30 seconds elapse without Completion acknowledgement, `target` prints `warning: completion acknowledgement not received` to stderr and exits with code 0.

## 10. Project Layout, Docker, and Tooling

- Repository layout:
  - `src/lib/`: shared protocol, cryptography, manifest, and path code.
  - `src/source/`: `source` program (`python -m source`).
  - `src/target/`: `target` program (`python -m target`).
  - `docker/source/Dockerfile`: `python:3.12-slim`, locked dependencies installed with `uv`, runs `python -m source` as `HOST_UID:HOST_GID`.
  - `docker/target/Dockerfile`: `python:3.12-slim`, locked dependencies installed with `uv`, runs `python -m target` as `HOST_UID:HOST_GID`.
  - `docker-compose.yml`: defines `transporter` (`home-assignment/transporter:1.0`), `source`, and `target`, mounting `SOURCE_DIR` at `/source` and `OUTPUT_DIR` at `/output`.
- Tooling:
  - Python 3.12 or newer, strict `mypy`, `ruff`, `pytest` with coverage printed during test runs (no minimum threshold), `uv` with lockfile, and a `justfile` with recipes for install, lint, type-check, unit tests, and the real transfer test.
- Exact error strings (all on stderr, exit code 1):
  - `error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid`
  - `error: TRANSPORTER_MAX_MESSAGE_SIZE is too small`
  - `error: GROUP_DATA_PACKETS is invalid`
  - `error: SOURCE_DIR is not a directory`
  - `error: OUTPUT_DIR is not a directory`
  - `error: OUTPUT_DIR cannot be created`
  - `error: HOST_UID or HOST_GID is missing`
  - `error: HOST_UID or HOST_GID is invalid`
  - `error: source path ends with .partial.partial: <path>`
  - `error: temporary path collides with source path: <path>`
  - `error: unsafe path: <path>`
  - `error: manifest is invalid`
  - `error: file hash mismatch: <path>`
  - `error: control counter overflow`
  - `error: idle timeout`
- Exact warning strings (all on stderr):
  - `warning: skipped <path>`
  - `warning: completion acknowledgement not received`
