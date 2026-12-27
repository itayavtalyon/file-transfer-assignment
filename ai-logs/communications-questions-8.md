# Communications design questions, round 8

Chief Architect. Nothing new here is decided.

## How I read round 7

| Question | Reading |
|---|---|
| Q47 size | A. Every data datagram is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes, including header and tag. |
| Q48 padding | A. Pad the last message with zeros. The manifest lengths say where the real stream ends. |
| Q49 check index | A. The check packet uses the last message index in its group. The global data number skips check packets. |
| Q50 file ID | A. No file ID in the data message. The global packet number and the manifest decide the file. |
| Q51 manifest length | A. The stream starts with a 4-byte big-endian manifest length. |
| Q52 control size | B. Only data and check messages use the fixed size. Control messages may be shorter. |

These are the remaining choices I can see before the communications spec. If you answer them, I will check the spec against every earlier answer before writing it.

## Q53. Manifest encoding

CONTEXT: The manifest lists UTF-8 paths, type, size, file ID, and SHA-256. Q39 C also says the manifest records the first global packet number of each file. With fixed-size slices, that number can be computed from the sizes, so it may be redundant.

OPTIONS:
A. UTF-8 JSON. Each entry has path, type, size, and for a file its ID and SHA-256 hex. Do not store the first global packet number. Compute it from the sizes and the slice size.
B. UTF-8 JSON, and also store the first global packet number of each file.
C. A binary manifest. Say the layout.
D. Something else.

My recommendation: A. JSON is easy to inspect in the interview, and the packet number is determined by the sizes.

Your answer: A

## Q54. Order of file bytes

CONTEXT: File bytes follow the manifest, one file after another.

OPTIONS:
A. Files appear in file ID order, which is sorted path order.
B. Another order. Say it.

My recommendation: A.

Your answer: A

## Q55. Index numbering

CONTEXT: Group index and message index need a starting value.

OPTIONS:
A. Both start at 0.
B. Both start at 1.
C. Something else.

My recommendation: A.

Your answer: B

## Q56. Session key derivation

CONTEXT: X25519 gives a shared secret. The two directions need different ChaCha20-Poly1305 keys, so a nonce cannot repeat across directions.

OPTIONS:
A. HKDF-SHA256 from the X25519 shared secret, with the session ID as salt, produces two 32-byte keys: source-to-target and target-to-source. The pre-shared secret is used only for the handshake MAC.
B. HKDF-SHA256, and also mix the pre-shared secret into the key derivation.
C. Something else.

My recommendation: B. The handshake MAC authenticates the public keys, and mixing the pre-shared secret into the keys means a forged handshake still cannot derive the traffic keys.

Your answer: B

## Q57. Nonce layout

CONTEXT: ChaCha20-Poly1305 uses a 12-byte nonce. Q43 A derives it from the direction, the group index, and the message index.

OPTIONS:
A. 1 byte direction (0 source to target, 1 target to source), 4 bytes group index, 2 bytes message index, and 5 zero bytes. Big-endian.
B. Another layout. Say it.

My recommendation: A. It fits the field widths already chosen.

Your answer: A

## Q58. Authentication failure

CONTEXT: A corrupted or forged datagram fails authentication.

OPTIONS:
A. Drop it and do not reply. Treat it as lost. The idle timeout still bounds the run.
B. Drop it and count it. After a fixed number of failures, exit non-zero.
C. Something else.

My recommendation: A. A bad datagram is indistinguishable from a lost one for recovery, and retransmission already covers loss.

Your answer: A

## Q59. When target writes files

CONTEXT: The output must be exact. A file hash is checked after all of that file's bytes arrive.

OPTIONS:
A. `target` keeps received slices in memory or in temporary files under the output directory, and writes the final tree only after the manifest and every file hash match.
B. `target` writes each file as soon as that file's bytes and hash match, before the whole transfer is done.
C. Something else.

My recommendation: B. A large directory does not have to fit in memory. Temporary names must not collide with real names. If you prefer that a failed run leaves the output empty, choose A.

Your answer: B

## Q60. Hash mismatch

CONTEXT: A file can be complete and still fail its SHA-256, if the stream was assembled wrongly.

OPTIONS:
A. Exit non-zero with a clear error. Do not ask for the file again.
B. Treat the file's packets as missing and request them again.
C. Something else.

My recommendation: A. Each packet is already authenticated, so a hash mismatch is a protocol error, not ordinary loss.

Your answer: B

## Q61. Sample secret

CONTEXT: The repo holds a sample secret, used when `TRANSFER_SECRET` is missing. The README says it is a sample, not a real secret.

OPTIONS:
A. The sample secret is the ASCII string `sample-transfer-secret-not-for-production`.
B. Another value. Say it.

My recommendation: A.

Your answer: A

## Q62. Invalid group config

CONTEXT: `GROUP_DATA_PACKETS` defaults to 4.

OPTIONS:
A. If it is set and is not an integer of at least 1, both sides exit non-zero with a clear error.
B. If it is invalid, use 4.
C. Something else.

My recommendation: A.

Your answer: A
