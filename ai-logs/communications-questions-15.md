# Communications design questions, round 15

Chief Architect. Nothing new here is decided.

## How I read round 14

| Question | Reading |
|---|---|
| Q82 whole group lost | A. If `source` receives no ACK and no REPAIR for 1 second, `source` sends the same group again, until ACK or REPAIR arrives, or until the idle timeout. |
| Q83 short or unknown datagram | A. Drop it and do not reply. Treat it as lost. |
| Q84 path order | A. Sort the relative paths by Unicode code point, as Python `sorted` does on `str`. |
| Q85 unusable manifest | B. `target` requests the manifest packets again, once. If the manifest is still unusable, `target` exits non-zero. |
| Q86 warnings | A. `warning: completion acknowledgement not received` and `warning: skipped <path>`. |
| Q87 errors | A. The error lines listed in round 14. |

You also wrote: "We are going to need implementation plans - standalone, that can run in parallel." I will keep that for the plans. I will not write the plans, or the spec, until the grill closes.

Q85 B leaves open how `target` asks for the manifest packets again. A file hash can also fail after `source` has left that file's group. These cases are still open.

## Q88. How `target` asks for the manifest again

CONTEXT: Q85 B says `target` requests the manifest packets again, once. The manifest is the 4-byte length plus the JSON. Those bytes can span more than one group. A REPAIR names one group and the missing message indexes in that group.

OPTIONS:
A. `target` discards the manifest bytes it has. For each group that holds any manifest byte, `target` sends REPAIR for the message indexes in that group that carry manifest bytes. It sends one such REPAIR at a time, and repeats it every 1 second until those packets arrive. If the manifest is still unusable after they arrive again, `target` exits non-zero with `error: manifest is invalid`.
B. `target` sends REPAIR for every packet of group 1 only, even if the manifest continues into later groups.
C. Something else.

My recommendation: A. The manifest can be longer than one group, and B would not fetch the rest.

Your answer: A

## Q89. A repair for a group that `source` has already left

CONTEXT: `source` sends the next group after ACK. A file hash can fail later, and Q63 A says `target` requests that file's packets again. Those packets can belong to a group that `source` already finished. The manifest retry in Q85 B can do the same.

OPTIONS:
A. `source` keeps every data packet and check packet it sent, until `source` exits. `source` accepts a REPAIR for an earlier group, resends the named packets, and then continues the group it is sending now.
B. `source` keeps only the current group. `source` ignores a REPAIR for an earlier group.
C. Something else.

My recommendation: A. Otherwise the one retry in Q63 A and the manifest retry in Q85 B cannot reach packets of a finished group.

Your answer: A

## Q90. When the next repair batch starts

CONTEXT: You wrote on Q25: "one request at a time, and once some repairs are sent, send the next batch". "Some" does not say how many.

OPTIONS:
A. `target` repeats the current REPAIR every 1 second until every message index named in that REPAIR has arrived or been rebuilt. Then, if that group still has missing packets, `target` sends the next batch, in message-index order.
B. `target` sends the next batch as soon as one packet named in the current REPAIR arrives.
C. Something else.

My recommendation: A. The next batch then lists only packets that are still missing.

Your answer: A

## Q91. The control counter passes 65535

CONTEXT: Q74 A puts the control counter in the 2-byte message index, starting at 1. A repeat keeps its counter. Each new control message in one direction uses the next counter. A large transfer can create more than 65535 new control messages. Reusing a counter would reuse a nonce.

OPTIONS:
A. If the next new control message would need counter 65536, that sender exits non-zero with `error: control counter overflow`.
B. The counter wraps back to 1.
C. Something else.

My recommendation: A. Wrapping would reuse a nonce with the same key.

Your answer: A

## Q92. A length or a version that does not match

CONTEXT: Q83 A drops a datagram that is too short or has an unknown type. A datagram can also have version other than 1, or a payload length that does not match the datagram size.

OPTIONS:
A. Drop it and do not reply. Treat it as lost.
B. Exit non-zero with a clear error.
C. Something else.

My recommendation: A. It matches Q83 A and Q58 A.

Your answer: A

## Q93. Other unsafe paths

CONTEXT: Q45 A rejects an absolute path, a path containing `..`, and a duplicate path. A path can also be empty, contain an empty segment such as `a//b` or a trailing `/`, or contain a `.` segment.

OPTIONS:
A. `target` also rejects an empty path, a path with an empty segment, and a path with a `.` segment. It exits non-zero with `error: unsafe path: <path>`.
B. `target` rejects only an absolute path, a path containing `..`, and a duplicate path.
C. Something else.

My recommendation: A. Those paths can name the output directory itself, or the same file under two spellings.

Your answer: A

## Q94. `TRANSPORTER_MAX_MESSAGE_SIZE` is missing or not an integer

CONTEXT: Q30 A exits if the maximum is too small for the header, the tag, and 1 byte of payload. The variable can also be missing, or not an integer.

OPTIONS:
A. If it is missing, or it is not an integer, both sides exit non-zero with `error: TRANSPORTER_MAX_MESSAGE_SIZE is invalid`.
B. If it is missing, both sides use a default. Say the default.
C. Something else.

My recommendation: A. The graders pass this variable, and a guessed size can exceed the real limit.

Your answer: A

## Q95. Where errors, warnings, and coverage are printed

CONTEXT: Failures print a clear error. Q86 A names two warnings. Q27 B measures coverage and prints it, with no minimum. The stream is not chosen.

OPTIONS:
A. Errors and warnings go to stderr. The coverage line goes to stdout, as `coverage: <percent>%`.
B. Errors, warnings, and coverage all go to stdout.
C. Something else. Say the coverage text if it differs.

My recommendation: A. A failure message stays separate from the coverage number.

Your answer: A

## Q96. When `target` creates directories

CONTEXT: The output must include nested folders and empty folders. Q59 B writes a file when that file's hash matches.

OPTIONS:
A. When `target` accepts the manifest, `target` creates every directory listed in the manifest, including empty directories.
B. `target` creates a directory only when it writes a file inside that directory.
C. Something else.

My recommendation: A. B does not create an empty directory.

Your answer: A

## Q97. Temporary files after a failure

CONTEXT: Partial bytes are written as `<final name>.partial.partial`. A failed run can stop before the rename.

OPTIONS:
A. On failure, `target` leaves its `.partial.partial` files. On success, no `.partial.partial` file remains.
B. On failure, `target` deletes its `.partial.partial` files before it exits.
C. Something else.

My recommendation: B. The output directory then does not keep incomplete files after a failure.

Your answer: B (but just to be clear, it only adds the .partial suffix once - for EACH file)c

## Q98. The Docker base image

CONTEXT: You asked for Docker for `source` and for `target`. The images must run as `HOST_UID` and `HOST_GID`. The base image is not chosen.

OPTIONS:
A. Both Dockerfiles use `python:3.12-slim`. Each installs the locked dependencies with `uv`. Each container runs as `HOST_UID:HOST_GID`.
B. Another base image. Say it.
C. Something else.

My recommendation: A. It matches Python 3.12 and the `uv` lockfile.

Your answer A:
