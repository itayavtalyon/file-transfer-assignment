# Communications design questions, round 18

Chief Architect. Nothing new here is decided.

## How I read round 17

| Question | Reading |
|---|---|
| Q107 output path is a file | A. `target` exits non-zero with `error: OUTPUT_DIR is not a directory`. |
| Q108 source error text | A. `error: SOURCE_DIR is not a directory`. |
| Q109 cannot create output | A. `target` creates missing parent directories. If it cannot create `OUTPUT_DIR`, it exits non-zero with `error: OUTPUT_DIR cannot be created`. |
| Q110 extra entry key | A. An extra key in an entry makes the manifest invalid. |
| Q111 REPAIR count | A. The count is 2 bytes, big-endian. |
| Q112 bad REPAIR | A. Drop it and do not reply. |
| Q113 duplicate JSON key | A. A duplicate key makes the manifest invalid. |
| Q114 bind addresses | A. `target` binds UDP 9100, `source` binds UDP 9200, both on all interfaces. |
| Q115 host user | B. If `HOST_UID` or `HOST_GID` is missing, the container exits non-zero with `error: HOST_UID or HOST_GID is missing`. |

## Q116. The idle timeout and a new session

CONTEXT: Q10 A says that after the idle timeout with no progress, each side exits non-zero. Q36 B says `target` rejects another session while one is in progress, and that after the idle timeout ends the old session, a new session may start. If the idle timeout exits the process, no new session can start.

OPTIONS:
A. For this transfer, the idle timeout exits non-zero. A new session does not start. Q36 B's new session is left for continuous service, which is not in this version.
B. The idle timeout ends the old session, and the process stays up and may accept a new session.
C. Something else.

My recommendation: A. The assignment says both containers stop within a bounded time when the transfer cannot complete.

Your answer: A

## Q117. The non-zero exit code

CONTEXT: A failure exits non-zero. The exact code is not chosen.

OPTIONS:
A. Every failure exits with code 1.
B. Different failures use different codes. Say them.
C. Something else.

My recommendation: A. The assignment requires a non-zero code and a clear error, not a distinct code per failure.

Your answer: A

## Q118. A JSON boolean where a number is required

CONTEXT: In Python, `true` and `false` are integers. A manifest can put `true` in `size` or `id`.

OPTIONS:
A. A boolean in `size` or `id` makes the manifest invalid.
B. Treat `true` as 1 and `false` as 0.
C. Something else.

My recommendation: A. A boolean is not a size or an ID.

Your answer: A

## Q119. The ACK payload

CONTEXT: Q75 A says the ACK payload is the group index. The group index in the header is 4 bytes, big-endian. The ACK payload width is not written.

OPTIONS:
A. The ACK payload is the 4-byte big-endian group index.
B. Another width. Say it.
C. Something else.

My recommendation: A. It matches the header field.

Your answer: A

## Q120. A control payload with the wrong length

CONTEXT: ACK is 4 bytes, completion is 32 bytes, and the completion acknowledgement is empty, before the tag. A control payload can have another length.

OPTIONS:
A. Drop it and do not reply. Treat it as lost.
B. Exit non-zero with a clear error.
C. Something else.

My recommendation: A. It matches the rule for a bad REPAIR.

Your answer: A

## Q121. A header index that cannot belong to the transfer

CONTEXT: Data group indexes start at 1. Message indexes start at 1. A data or check packet can carry group index 0, message index 0, a group index greater than total groups, or a message index greater than total messages in the group.

OPTIONS:
A. Drop it and do not reply. Treat it as lost.
B. Exit non-zero with a clear error.
C. Something else.

My recommendation: A. It matches the rule for a datagram that is not usable.

Your answer: A

## Q122. An X25519 public key that cannot be used

CONTEXT: A handshake can carry 32 bytes that are not a usable X25519 public key. The MAC can still match.

OPTIONS:
A. Drop that handshake datagram and do not reply. Treat it as lost.
B. Exit non-zero with `error: handshake public key is invalid`.
C. Something else.

My recommendation: A. A bad handshake datagram is not proof that the peer failed, and the idle timeout still bounds the run.

Your answer: A

## Q123. `HOST_UID` or `HOST_GID` is not an integer

CONTEXT: Q115 B exits if either variable is missing. A value can be present and not an integer.

OPTIONS:
A. If either value is not an integer, the container exits non-zero with `error: HOST_UID or HOST_GID is missing`.
B. If either value is not an integer, the container exits non-zero with `error: HOST_UID or HOST_GID is invalid`.
C. Something else.

My recommendation: B. Missing and invalid are different cases.

Your answer: B

## Q124. Files left in the output after a failure

CONTEXT: Q97 B deletes temporary files on failure. A file whose hash already matched can already be at its final path.

OPTIONS:
A. On failure, `target` deletes its temporary files, and leaves files and directories that were already written as final output.
B. On failure, `target` deletes every file and directory it created under `OUTPUT_DIR`.
C. Something else.

My recommendation: A. The answers only require deleting the temporary files.

Your answer: A

## Q125. An empty `TRANSFER_SECRET`

CONTEXT: If `TRANSFER_SECRET` is missing, both sides use the sample secret. The variable can be set to an empty string.

OPTIONS:
A. An empty `TRANSFER_SECRET` is treated as missing, and both sides use the sample secret.
B. An empty `TRANSFER_SECRET` makes both sides exit non-zero with `error: TRANSFER_SECRET is empty`.
C. Something else.

My recommendation: A. An empty value does not supply a secret.

Your answer: A

## Q126. The container command

CONTEXT: Each Dockerfile must start one program. The module names are not chosen.

OPTIONS:
A. The source image runs `python -m source`. The target image runs `python -m target`. The shared code is imported from `lib`.
B. Another command. Say it.
C. Something else.

My recommendation: A. It matches `src/source/`, `src/target/`, and `src/lib/`.

Your answer: A

## Q127. The compose mounts

CONTEXT: The graders set `SOURCE_DIR` and `OUTPUT_DIR` to folders on the host. The containers must see those folders.

OPTIONS:
A. Compose mounts `SOURCE_DIR` at `/source` in the source container, and mounts `OUTPUT_DIR` at `/output` in the target container. `source` reads `/source`. `target` writes `/output`.
B. Compose passes the host paths through, and mounts them at the same paths.
C. Something else.

My recommendation: A. The container paths stay fixed when the host paths change.

Your answer: A
