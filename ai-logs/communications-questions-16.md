# Communications design questions, round 16

Chief Architect. Nothing new here is decided.

## How I read round 15

| Question | Reading |
|---|---|
| Q88 manifest retry | A. `target` discards the manifest bytes, and sends REPAIR for the manifest packets, one REPAIR at a time. If the manifest is still unusable, `target` exits non-zero with `error: manifest is invalid`. |
| Q89 earlier group | A. `source` keeps every data packet and check packet until it exits, and resends packets of an earlier group when REPAIR names that group. |
| Q90 next batch | A. `target` repeats the current REPAIR until every named packet has arrived or been rebuilt. Then it sends the next batch if packets are still missing. |
| Q91 control counter | A. Counter 65536 exits non-zero with `error: control counter overflow`. |
| Q92 length or version | A. Drop it and do not reply. |
| Q93 other unsafe paths | A. Also reject an empty path, an empty segment, and a `.` segment, with `error: unsafe path: <path>`. |
| Q94 max message size | A. Missing, or not an integer: `error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid`. |
| Q95 output streams | A. Errors and warnings go to stderr. The coverage line goes to stdout, as `coverage: <percent>%`. |
| Q96 directories | A. When `target` accepts the manifest, it creates every listed directory, including empty directories. |
| Q97 temporary files | B. On failure, `target` deletes its temporary files before it exits. Your note is quoted below. |
| Q98 Docker image | A. Both Dockerfiles use `python:3.12-slim`, install with `uv`, and run as `HOST_UID:HOST_GID`. |

## The `.partial` clarification

On Q73 you wrote: "C, add another .partial extension. So it becomes X.partial.partial".

I read that as: every temporary file is the final name plus `.partial.partial`.

On Q76 you chose A: if any source path ends in `.partial.partial`, `source` exits non-zero.

On Q97 you wrote: "B (but just to be clear, it only adds the .partial suffix once - for EACH file)".

In chat you wrote: "Once clarification - partial files are added the `.partial` suffix once. For each. IF the original file has a .partial suffix already, another one is added".

These do not say the same thing. The earlier reading adds `.partial.partial` to every file. The new note adds `.partial` once, and adds another `.partial` only when the original name already ends in `.partial`.

## Q99. The temporary file name

CONTEXT: The two readings above disagree. Under the new note, a file `X` uses `X.partial`. A file `X.partial` uses `X.partial.partial`. If the source contains both `X` and `X.partial`, the temporary file of `X` is the real path `X.partial`.

OPTIONS:
A. Keep the earlier reading. Every temporary file is the final name plus `.partial.partial`. Q76 A still rejects a source path that ends in `.partial.partial`.
B. Use the new note. Add `.partial` once. If the final name already ends in `.partial`, add `.partial` again, so the temporary name ends in `.partial.partial`.
C. Something else.

My recommendation: B, only if Q100 also says what happens when `X` and `X.partial` both exist. A avoids that collision, because `X.partial.partial` is rejected as a source path by Q76 A.

Your answer: B

## Q100. Both `X` and `X.partial` are in the source

CONTEXT: This matters if Q99 is B. The temporary file of `X` is then `X.partial`, and `X.partial` can be a real source file.

OPTIONS:
A. If the temporary name of any source file is the same as another source path, `source` exits non-zero before sending, with `error: temporary path collides with source path: <path>`.
B. Allow it. The temporary file can replace the real file `X.partial`.
C. This case does not arise, because Q99 keeps `.partial.partial` for every temporary file.
D. Something else.

My recommendation: A, if Q99 is B. C, if Q99 is A.

Your answer: A

## Q101. The coverage line

CONTEXT: Q27 B is about test coverage: measure coverage and print it, with no minimum. Q95 A says the coverage line goes to stdout, as `coverage: <percent>%`. A test coverage tool already prints its own report. Q95 A can be read as that test report, or as a line printed by `source` or `target`.

OPTIONS:
A. Q95 A is about the test coverage report. The test run prints the tool's own report to stdout. `source` and `target` do not print a coverage line.
B. `source` and `target` print `coverage: <percent>%` to stdout. Say what the percent counts.
C. Something else.

My recommendation: A. Q27 B was about test coverage, and the transfer has no coverage number in the answers.

Your answer: The coverage is only for the build. Not for the live serviceservbuil

## Q102. When the manifest is invalid

CONTEXT: Q85 B and Q87 A use `error: manifest is invalid`. The answers do not list every case that makes the manifest invalid.

OPTIONS:
A. The manifest is invalid in any of these cases:
- the 4-byte length is larger than the rest of the stream
- the manifest bytes are not UTF-8
- the manifest bytes are not valid JSON
- the JSON value is not an object with exactly the key `entries`
- `entries` is not a list
- an entry is not an object
- an entry is missing `path`, `type`, or `size`
- `type` is not `file` and not `dir`
- `path` is not a string
- `size` is not an integer, or is less than 0
- a directory has `size` other than 0, or has `id` or `sha256`
- a file is missing `id` or `sha256`
- a file `id` is not an integer
- the file IDs are not 1, 2, 3, and so on, in sorted path order
- `sha256` is not 64 lowercase hexadecimal characters
- the stream length does not equal 4, plus the manifest length, plus the sum of the file sizes
- a path is unsafe, as in Q45 A and Q93 A
B. A shorter list. Say which cases to drop.
C. Something else.

My recommendation: A. Each case would otherwise be an implementer choice.

Your A answer:

## Q103. `SOURCE_DIR` or `OUTPUT_DIR` cannot be used

CONTEXT: `source` reads `SOURCE_DIR`. `target` writes into `OUTPUT_DIR`. Either variable can be missing, or can name a path that is not a directory.

OPTIONS:
A. If `SOURCE_DIR` is missing, or is not a directory, `source` exits non-zero with `error: SOURCE_DIR is not a directory`. If `OUTPUT_DIR` is missing, or is not a directory, `target` exits non-zero with `error: OUTPUT_DIR is not a directory`.
B. Create `OUTPUT_DIR` if it is missing. If `SOURCE_DIR` is missing or is not a directory, exit non-zero.
C. Something else.

My recommendation: A. The graders set both variables, and the output directory is empty when `target` starts.

Your B answer:

## Q104. The handshake confirmation is lost

CONTEXT: Q66 A sends a confirmation from `source`, authenticated with the session key. Q22 A says `target` repeats its handshake reply until it receives the confirmation, or the first authenticated data packet. If the confirmation is lost, and the first data packet is also lost, `target` keeps repeating its reply.

OPTIONS:
A. `source` repeats the confirmation every 1 second until it receives an authenticated data packet, ACK, or REPAIR from `target`, or until the idle timeout. A repeat keeps the same counter.
B. `source` sends the confirmation once. The first data group is the only later confirmation.
C. Something else.

My recommendation: A. A lost confirmation then does not depend on the first data packet arriving.

Your A answer:

## Q105. The completion manifest hash does not match

CONTEXT: Completion carries the SHA-256 of the manifest bytes. `source` knows the manifest it sent. The hash in completion can differ.

OPTIONS:
A. `source` drops that completion and does not send the completion acknowledgement. The idle timeout then ends the run if no matching completion arrives.
B. `source` exits non-zero immediately with `error: manifest is invalid`.
C. Something else.

My recommendation: A. A completion with the wrong hash is not proof that `target` has the manifest, and dropping it matches a bad authentication.

Your A answer:

## Q106. A file path is also a directory path

CONTEXT: The manifest can list a file `a`, and also a path `a/b`. The output cannot be both a file and a directory.

OPTIONS:
A. `target` treats that manifest as invalid. It follows Q85 B: request the manifest packets again once, then exit non-zero with `error: manifest is invalid`.
B. `target` writes the file and fails later when it creates the directory.
C. Something else.

My recommendation: A. The conflict is known when the manifest is read.

Your A answer:
