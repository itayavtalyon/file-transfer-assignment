# Communications design questions, round 12

Chief Architect. Nothing new here is decided.

## How I read round 11

| Question | Reading |
|---|---|
| Q73 `.partial` collision | C. You wrote: "add another .partial extension. So it becomes X.partial.partial". The temporary file is the final name plus `.partial.partial`. |
| Q74 control nonce | A. Handshake is not encrypted. Later control messages use group index 0 and their own counter, starting at 1. |
| Q75 payloads | A. ACK is the group index. Completion is the SHA-256 of the manifest bytes. Completion acknowledgement is empty. REPAIR is the group index, a count, and the missing message indexes. |

## Q76. A source file named `X.partial.partial`

CONTEXT: The temporary name is now `X.partial.partial`. A source file can have that name.

OPTIONS:
A. If any source path ends in `.partial.partial`, `source` exits non-zero with a clear error before sending.
B. Allow it, and accept that the temporary file can collide with that source file.
C. Something else.

My recommendation: A.

Your answer: A
 
## Q77. Packet type numbers

CONTEXT: Q44 A puts a packet type in the header.

OPTIONS:
A. 1 handshake, 2 handshake reply, 3 handshake confirmation, 4 data, 5 check, 6 ACK, 7 REPAIR, 8 completion, 9 completion acknowledgement. Version is 1.
B. Other numbers. Say them.

My recommendation: A.

Your answer: A

## Q78. What the parity XORs

CONTEXT: Q41 A says XOR the encrypted payloads. ChaCha20-Poly1305 produces ciphertext plus a 16-byte tag.

OPTIONS:
A. XOR the ciphertext and the tag together. A rebuilt packet can then be authenticated.
B. XOR only the ciphertext, and send the tag separately. Say how.
C. Something else.

My recommendation: A.

Your answer: A

## Q79. Handshake byte layout

CONTEXT: Q66 A says `source` sends its public key, a random 8-byte session ID, and the MAC. `target` replies with its public key, the same session ID, and the MAC.

OPTIONS:
A. Handshake datagram: version 1 byte, type 1 byte, session ID 8 bytes, X25519 public key 32 bytes, HMAC-SHA256 32 bytes. The MAC covers version, type, session ID, and public key. The confirmation uses the normal encrypted header, type 3, empty payload.
B. Another layout. Say it.

My recommendation: A.

Your answer: A
