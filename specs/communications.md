# Communications Specification

This specification defines the protocol and program behavior for `source` and `target`.
It is derived from the answered design questions Q1 through Q127, and from the review decisions R1 through R4 of 2026-12-27 (section 11).
Where a review decision and an earlier answer differ, the review decision holds.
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
- Each side resolves the name `transporter` at start. If the name does not resolve, that side tries again every 1 second until the idle timeout.
- An `OSError` from sending a datagram is treated as a lost datagram. The idle timeout bounds the run.
- Each side asks the kernel for a 4 MiB UDP receive buffer. A smaller buffer is not an error.

## 3. Environment Variables and Configuration

### 3.1 `TRANSPORTER_MAX_MESSAGE_SIZE`

- Both `source` and `target` read `TRANSPORTER_MAX_MESSAGE_SIZE` from the environment.
- If `TRANSPORTER_MAX_MESSAGE_SIZE` is missing or is not an integer, the program prints `error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid` to stderr and exits with code 1.
- If `TRANSPORTER_MAX_MESSAGE_SIZE` is less than 74, the program prints `error: TRANSPORTER_MAX_MESSAGE_SIZE is too small` to stderr and exits with code 1. A handshake datagram is 74 bytes, so no transfer can start below that size.
- `D` is the datagram size that both sides use: the smaller of `TRANSPORTER_MAX_MESSAGE_SIZE` and 65507. 65507 bytes is the largest UDP payload over IPv4.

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
- The repeat interval for the handshake, the handshake reply, the handshake confirmation, and completion is 1 second.
- The group resend interval and the REPAIR repeat interval are 0.2 seconds.
- The REPAIR delay is 0.1 seconds. It is longer than the reordering measured in the transporter (up to 68 ms).
- `source` starts its idle timeout when it sends the first handshake. It stops the timeout while it scans the source directory (section 9.1), and starts it again when it sends group 1.
- Only these events reset the idle timeout of `source`:
  - The first valid handshake reply.
  - An authenticated ACK for a group that was not yet acknowledged.
  - An authenticated ACK whose control counter is higher than that of every earlier ACK. It shows that `target` is alive.
- `target` starts its idle timeout when it starts.
- Only these events reset the idle timeout of `target`:
  - The first valid handshake.
  - An authenticated handshake confirmation whose control counter is higher than every earlier one.
  - An authenticated data packet that `target` did not already have.
  - Each directory or file that `target` creates while it writes complete groups.
- Duplicate packets, check packets, and REPAIR do not reset the idle timeout.
- When the idle timeout expires on either side, that side prints `error: idle timeout` to stderr and exits with code 1.
- After an idle timeout, a new session does not start in this version.
- Every failure exits with code 1 and prints one `error:` line. No failure ends in a Python traceback.
- Errors and warnings go to stderr.
- `source` and `target` do not print a coverage line.
- `source` exits with code 0 only after it receives a valid completion message and sends the completion acknowledgements.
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
- Each direction has one control counter for control messages (types 3, 6, 7, 8, and 9). The counter is 4 bytes and starts at 1.
- A control message carries its control counter in `group_index` and has `message_index = 0`. Data and check packets have `message_index >= 1`, so a control nonce never equals a data nonce.
- Every control datagram takes a new control counter, also when it repeats an earlier message. A nonce is therefore never used for two different plaintexts.
- If the next control counter would be 4294967296, the sender prints `error: control counter overflow` to stderr and exits with code 1.
- A data packet is encrypted once. A resend sends the same bytes again.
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
- The receiver uses the 24 header bytes as they arrived as the associated data.

### 6.4 Datagrams and Packet Sizes

- Every data datagram (type 4) is exactly `D` bytes: 24-byte header + `P`-byte ciphertext + 16-byte Poly1305 tag, where `P = D - 40`.
- Every check datagram (type 5) is also exactly `D` bytes: 24-byte header + `(P + 16)`-byte XOR (section 7.3).
- Control datagrams (types 1, 2, 3, 6, 7, 8, and 9) may be shorter than `D`.
- Any data or check datagram whose length is not `D` is dropped without reply.
- Any datagram that is too short, has an unknown `type`, has `version != 1`, or has a length that does not match `24 + payload_length` (for types 3..9) or 74 bytes (for types 1..2) is dropped without reply and treated as lost.
- Any datagram carrying a `session_id` different from the active session is dropped without reply.

### 6.5 Control Payloads (Plaintext Before Encryption)

- Handshake confirmation (type 3): 0 bytes (empty payload).
- ACK (type 6): 4 bytes, big-endian `group_index`.
- REPAIR (type 7): 4 bytes `group_index`, then 2 bytes `count`, then `count` entries of 2-byte big-endian missing `message_index` values.
  - A REPAIR datagram lists as many missing indexes as fit in one datagram of at most `D` bytes.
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
- `source` slices this byte stream into fixed-size chunks of `P = D - 40` bytes.
- `source` reads the stream from disk while it sends. It does not hold the whole stream in memory.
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
- `target` also drops any data or check packet whose `group_index` is 2048 or more above the lowest incomplete group. This bounds the memory that a forged check packet can use.

### 7.3 XOR Parity Check Packet (Type 5)

- For each group, `source` computes the byte-wise XOR of the `(ciphertext || tag)` bytes of all `k` data packets in that group.
- Each data packet's `(ciphertext || tag)` is `P + 16 = D - 24` bytes.
- When exactly 1 data packet is missing in a group and `target` has the other `k - 1` data packets plus the check packet, `target` XORs the check payload with the `(ciphertext || tag)` of the received data packets to recover the missing packet's `(ciphertext || tag)`.
- `target` then reconstructs the missing packet's 24-byte header and authenticates and decrypts the rebuilt packet with ChaCha20-Poly1305.
- The check packet carries the raw XOR. It has no authentication tag of its own, because a tag would not fit in `D` bytes.
- A check packet is not trusted. Only a rebuilt data packet that passes ChaCha20-Poly1305 authentication is accepted.
- If a rebuilt data packet fails authentication, `target` discards the check packet and treats the data packet as missing.
- If a second check packet arrives for an incomplete group, it replaces the first one.

## 8. Paths, Manifest, and Files

### 8.1 Source Directory Scan and Path Validation

- `source` walks the source directory and skips symbolic links and special files (such as FIFOs, sockets, and device nodes).
- For each skipped entry, `source` prints `warning: skipped <path>` to stderr, where `<path>` is the relative path using `/` separators.
- Relative paths use `/` as the separator and are sorted by Unicode code point (Python `sorted` on `str`).
- A path is unsafe if it is empty, starts with `/`, contains an empty segment (`//` or trailing `/`), contains a `.` segment, contains a `..` segment, or is duplicated.
- If a path is unsafe, the program prints `error: unsafe path: <path>` to stderr and exits with code 1.
- If `source` cannot list a directory, or cannot read a file or its metadata, `source` prints `error: cannot read source: <path>` to stderr and exits with code 1. It does not skip the entry.
- If a file has fewer bytes than its manifest size when `source` sends it, `source` prints `error: source file changed: <path>` to stderr and exits with code 1.

### 8.2 Temporary File Name

- `target` writes files one at a time, in file ID order. It needs one temporary file at a time.
- The temporary file is in the root of the output directory, on the same mount as the final files.
- Its name is `.partial`. While that name equals a path in the manifest, `target` appends `.partial` again.
- Every source file name is therefore allowed, also a name that ends in `.partial` and a name of 255 bytes.

### 8.3 Manifest JSON Format

- The JSON escapes every non-ASCII character (`json.dumps` with `ensure_ascii=True`). A Linux file name that is not valid UTF-8 is a `str` with surrogate escapes, and this encoding carries it without loss.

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
  - The stream length does not match. The needed length is `N = 4 + manifest_length + sum(file_sizes)`. `G` is `total_messages - 1` of group 1.
    - If `total_groups` is 1, `(G - 1) * P < N <= G * P` must hold.
    - If `total_groups` is more than 1, `(total_groups - 1) * G * P < N <= total_groups * G * P` must hold.
- If the manifest is invalid, `target` prints `error: manifest is invalid` to stderr and exits with code 1. It does not request the manifest again.

### 8.4 Writing Files on `target`

- `target` passes the data of complete groups to the stream reader in group order. It holds a complete group in memory only while an earlier group is incomplete.
- When `target` accepts the manifest, `target` creates every listed directory, including empty directories.
- `target` writes the bytes of the current file to the temporary file, and updates that file's SHA-256 digest with the same bytes.
- When all bytes of a file are written, `target` compares the digest with the manifest. A file of 0 bytes follows the same rule.
- If the digest matches, `target` atomically replaces the final path with the temporary file.
- If the digest does not match, `target` prints `error: file hash mismatch: <path>` to stderr and exits with code 1. It does not request the file again, because every packet was already authenticated and a resend carries the same bytes.
- If `target` cannot create a directory or write a file, `target` prints `error: cannot write output: <path>` to stderr and exits with code 1.
- On any failure, `target` deletes its temporary file before exiting, and leaves files and directories that were already written as final output.

## 9. Protocol State Machines

### 9.1 Handshake

1. `source` checks its configuration, then sends Handshake (type 1) with its random 8-byte `session_id`, X25519 public key, and HMAC-SHA256. It repeats the handshake every 1 second until it receives a valid Handshake reply (type 2), or until the idle timeout.
2. When `target` receives a valid Handshake (type 1) while no session is active, `target` adopts `session_id`, derives both session keys, and sends Handshake reply (type 2) every 1 second until it receives an authenticated Handshake confirmation (type 3) or an authenticated data packet (type 4) for that session, or until the idle timeout.
3. While a session is active, `target` drops any Handshake (type 1) carrying a different `session_id`.
4. When `source` receives a valid Handshake reply (type 2) for its `session_id`, `source` derives both session keys and sends Handshake confirmation (type 3).
5. `source` then scans the source directory, computes the file digests, and builds the manifest. This work runs in a thread, so that `source` keeps sending Handshake confirmation every 1 second. Each confirmation has a new control counter, so it keeps `target` from reaching its idle timeout during a long scan.
6. `source` stops sending Handshake confirmation when it receives the first authenticated ACK, REPAIR, or completion.

### 9.2 Group Transfer, ACK, and REPAIR

1. The window is `max(1, W // GROUP_DATA_PACKETS)` groups, where `W` is the smaller of 2048 and `2500000 // D` data packets. It is 512 groups with the default group size and 1200-byte messages. The byte limit keeps large messages from flooding the socket buffers.
2. `source` sends groups in order. It sends group `g` when `g` is less than the lowest unacknowledged group plus the window. A group is in flight from its first send until its ACK.
3. `source` keeps the packets of the groups in flight in memory. It releases the packets of a group when it receives the ACK for that group.
4. If `source` has sent no packet of a group in flight for 0.2 seconds, `source` sends the whole group again.
5. When `target` has all data packets of group `g`, directly or by an XOR rebuild, `target` sends ACK(g) once.
6. While `target` creates directories and files, it repeats its last ACK every 1 second. Many empty files can take longer than the idle timeout, and `target` reads no packets during that work.
7. When `target` receives any packet of a group that is already complete, `target` sends ACK(g) again. A lost ACK is repaired this way, because `source` resends the group.
8. When group `g` is incomplete, `target` has at least one packet of it, and no new packet of `g` arrived for 0.1 seconds, `target` sends REPAIR for group `g`. The REPAIR lists the missing message indexes in index order, as many as fit in one datagram.
9. While group `g` stays incomplete, `target` sends a REPAIR with the indexes that are missing at that moment every 0.2 seconds. Each group has its own REPAIR timer.
10. When `source` receives a valid REPAIR for a group in flight, `source` resends the requested packets of that group. `source` drops a REPAIR for any other group.
11. If every packet of a group is lost, `target` does not know about the group. Rule 4 covers that case.

### 9.3 Completion

1. When `target` has created all directories and verified and renamed all files, `target` sends Completion (type 8) carrying the 32-byte SHA-256 digest of the manifest bytes.
2. `target` repeats Completion every 1 second until it receives Completion acknowledgement (type 9) or 30 seconds elapse.
3. When `source` receives an authenticated Completion (type 8), `source` checks that the 32-byte digest matches the SHA-256 of the manifest bytes it sent.
4. If the digest does not match, `source` drops the Completion packet and does not send Completion acknowledgement.
5. If the digest matches, `source` sends Completion acknowledgement (type 9) 10 times, 0.1 seconds apart, and exits with code 0. After it exits, nothing answers a repeated Completion, so one acknowledgement would often be lost.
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
    - `transporter` uses `platform: linux/amd64`, because the image exists for that platform only.
    - All three services get `TRANSPORTER_MAX_MESSAGE_SIZE` from the same variable, with the default 1200.
    - `source` and `target` have no restart policy.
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
  - `error: cannot read source: <path>`
  - `error: source file changed: <path>`
  - `error: cannot write output: <path>`
  - `error: unsafe path: <path>`
  - `error: manifest is invalid`
  - `error: file hash mismatch: <path>`
  - `error: control counter overflow`
  - `error: idle timeout`
- Exact warning strings (all on stderr):
  - `warning: skipped <path>`
  - `warning: completion acknowledgement not received`

## 11. Review Decisions of 2026-12-27

The review measured the transporter as a black box: 9-11% of messages did not arrive intact, 42-49% of adjacent arrivals were out of order, the delay was up to 68 ms, and each run had one outage of 29 to 187 messages in a row. The owner accepted these decisions:

| Decision | What it says | Replaces |
|---|---|---|
| R1 | Many groups are in flight, with 0.2 second group timers. | Q16 C, Q20 A, Q25 A, Q26 A for groups, Q82 A, Q90 A |
| R2 | `source` releases a group after its ACK. A bad manifest or a bad file hash ends the run at once. | Q60 B, Q63 A, Q85 B, Q88 A, Q89 A, Q106 A for the retry |
| R3 | One temporary file in the output root, with a name that is not in the manifest. | Q69 B, Q73 C, Q76 A, Q99 B, Q100 A for the name and the refusals |
| R4 | The check packet is a raw XOR. The minimum message size is 74. The control counter is 4 bytes. Confirmations keep the session alive during the scan. The completion acknowledgement is sent 10 times. | Q30 A, Q74 A, Q91 A, Q104 A |

Two details follow from these decisions. Every control datagram takes a new counter, because a repeated REPAIR can list different indexes and must not reuse a nonce. The window counts data packets, so a large `GROUP_DATA_PACKETS` does not make a larger burst.

R1 was accepted with a window of 64 groups. Real transfers then showed that the window was the limit on speed, so it was raised to 2048 data packets: 40 MB took 33.5 seconds with 256 data packets and 8.4 seconds with 2048.

Known limitations are listed in `README.md`.
