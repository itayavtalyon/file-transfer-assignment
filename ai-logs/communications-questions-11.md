# Communications design questions, round 11

Chief Architect. Nothing new here is decided.

## How I read round 10

| Question | Reading |
|---|---|
| Q69 partial bytes | B. Write partial bytes next to the final path, with the suffix `.partial`. Replace it with the final file when the hash matches. |
| Q70 folders | A. `src/lib/`, `src/source/`, `src/target/`, `docker/source/Dockerfile`, `docker/target/Dockerfile`, and `docker-compose.yml` at the repo root. |
| Q71 HKDF | A. Salt is the session ID. Input is the X25519 secret followed by the pre-shared secret. Info is `source-to-target` or `target-to-source`. |
| Q72 manifest | A. JSON object with `entries`. |

## Q73. A source file whose name ends in `.partial`

CONTEXT: Q69 B writes `name.partial` beside the final file. The source directory may contain a real file named `name.partial`.

OPTIONS:
A. If any source path ends in `.partial`, `source` exits non-zero with a clear error before sending.
B. Allow it. If the temporary path already exists as a received file, use a different temporary name.
C. Something else.

My recommendation: A. It avoids overwriting a real file, and the assignment does not require names that collide with the temporary suffix.

Your answer: C, add another .partial extension. So it becomes X.partial.partialbecexteano

## Q74. Nonces for control messages

CONTEXT: The nonce is direction, group index, and message index. Control messages are not data packets in a group. Handshake messages are sent before the session key exists, and they are authenticated with the pre-shared secret, not with ChaCha20-Poly1305.

OPTIONS:
A. Handshake messages are not encrypted. Each later control message has its own counter, starting at 1, in the message index field, and group index 0. Group index 0 is unused by data, because data group indexes start at 1. The counter increases for every new control message in that direction, and a repeat of the same control message keeps its counter.
B. Control messages reuse group indexes of data.
C. Something else.

My recommendation: A. It keeps control nonces separate from data nonces.

Yo Aur answer:

## Q75. ACK and completion payloads

CONTEXT: `target` sends ACK or REPAIR. Completion includes the manifest hash.

OPTIONS:
A. ACK payload is the group index. Completion payload is the SHA-256 of the manifest bytes. Completion acknowledgement has an empty payload. REPAIR payload is the group index, then a count, then the missing message indexes, each 2 bytes big-endian.
B. Another layout. Say it.

My recommendation: A.

Yo Aur answer:
