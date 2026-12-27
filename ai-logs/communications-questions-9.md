# Communications design questions, round 9

Chief Architect. Nothing new here is decided.

## How I read round 8

| Question | Reading |
|---|---|
| Q53 manifest | A. UTF-8 JSON. Do not store the first global packet number. |
| Q54 order | A. File ID order, which is sorted path order. |
| Q55 indexes | B. Group index and message index both start at 1. |
| Q56 keys | B. HKDF-SHA256, and mix the pre-shared secret into the key derivation. |
| Q57 nonce | A. 1 byte direction, 4 bytes group index, 2 bytes message index, 5 zero bytes. |
| Q58 bad auth | A. Drop it and do not reply. |
| Q59 writing | B. Write each file as soon as that file's bytes and hash match. |
| Q60 hash mismatch | B. Treat the file's packets as missing and request them again. |
| Q61 sample secret | A. `sample-transfer-secret-not-for-production`. |
| Q62 bad group config | A. Exit non-zero with a clear error. |

## Q63. A hash mismatch that keeps happening

CONTEXT: You chose Q60 B. If the resent packets are the same authenticated bytes, the hash fails again. Q17 A says duplicates do not reset the idle timer.

OPTIONS:
A. `target` discards that file's bytes and requests its packets again. If the hash fails again after the packets are received again, `target` exits non-zero with a clear error.
B. `target` keeps requesting until the idle timeout ends the run.
C. Something else.

My recommendation: A. One retry covers a bad assembly. A second failure is not ordinary loss.

Your answer: A

## Q64. Temporary file names

CONTEXT: Q59 B writes a file when its hash matches. Until then, partial bytes need a place. A temporary name must not collide with a real file name.

OPTIONS:
A. Keep partial slices outside the output tree, in memory, and write the final file only when its hash matches. Empty folders are created when the manifest is accepted.
B. Write partial bytes to a temporary file in the output directory, with a prefix that cannot be a source name. Say the prefix.
C. Something else.

My recommendation: A, if "in memory" means only the slices not yet written as complete files. A large single file still has to be held until its hash matches. B avoids that, and needs a reserved prefix.

Your answer: A, you can suffix files with the .partial extensionexte

## Q65. The completion exit timer

CONTEXT: Q9 A says `target` repeats completion until it sees a completion acknowledgement or its own exit timer ends. The idle timeout is 30 seconds.

OPTIONS:
A. The exit timer is the same 30 second idle timeout. `target` exits 0 after it receives the acknowledgement, or after 30 seconds of repeating completion with no acknowledgement.
B. A separate exit timer. Say the duration.
C. Something else.

My recommendation: A. If the acknowledgement is lost, `source` may already have exited 0 after receiving completion. `target` exiting 0 after the timer still leaves the output complete.

Your ans A, but output a warningwer:

## Q66. Handshake contents

CONTEXT: The handshake is X25519, authenticated by HMAC-SHA256 with the pre-shared secret.

OPTIONS:
A. `source` sends its public key, a random 8-byte session ID, and the MAC over both. `target` replies with its public key, the same session ID, and the MAC over both. Then `source` sends a handshake confirmation, authenticated with the session key.
B. No separate confirmation. The first data packet confirms the handshake.
C. Something else.

My recommendation: A. The confirmation lets `target` stop repeating its reply before data starts.

Your ans Awer:

## Q67. Repair request contents

CONTEXT: A repair request lists missing packets, one batch at a time.

OPTIONS:
A. The request names the group index, and lists the missing message indexes in that group, including the check packet if it is missing.
B. The request lists global data numbers, and names a missing check packet separately.
C. Something else.

My recommendation: A. Repair happens per group, which matches the group burst.

Your ans Awer:

## Q68. Symbolic links and special files

CONTEXT: The assignment requires files and folders. It does not mention symbolic links, devices, or sockets.

OPTIONS:
A. If the source directory contains a symbolic link or a special file, `source` exits non-zero with a clear error.
B. Follow symbolic links and send the target content.
C. Skip them.
D. Something else.

My recommendation: A. Skipping or following changes the copy, and the assignment does not ask for links.

Your ans C, with warningwarniwer:
