# Communications design questions, round 17

Chief Architect. Nothing new here is decided.

## How I read round 16

| Question | Reading |
|---|---|
| Q99 temporary name | B. Add `.partial` once. If the final name already ends in `.partial`, add `.partial` again. |
| Q100 collision | A. If the temporary name of any source file is the same as another source path, `source` exits non-zero before sending, with `error: temporary path collides with source path: <path>`. |
| Q101 coverage | Your words: "The coverage is only for the build. Not for the live service". `source` and `target` do not print a coverage line. The test run prints coverage. |
| Q102 invalid manifest | A. The cases listed in round 16. |
| Q103 directories | B. Create `OUTPUT_DIR` if it is missing. If `SOURCE_DIR` is missing, or is not a directory, `source` exits non-zero. |
| Q104 confirmation | A. `source` repeats the confirmation every 1 second until it receives an authenticated data packet, ACK, or REPAIR from `target`, or until the idle timeout. A repeat keeps the same counter. |
| Q105 completion hash | A. `source` drops a completion whose manifest hash does not match, and does not send the acknowledgement. |
| Q106 file and directory | A. That manifest is invalid. `target` follows Q85 B. |

Q103 B does not say what happens when `OUTPUT_DIR` exists and is not a directory, and it does not give the `SOURCE_DIR` error text.

## Q107. `OUTPUT_DIR` exists and is not a directory

CONTEXT: Q103 B creates `OUTPUT_DIR` if it is missing. The path can exist as a file.

OPTIONS:
A. If `OUTPUT_DIR` exists and is not a directory, `target` exits non-zero with `error: OUTPUT_DIR is not a directory`.
B. `target` removes that file and creates the directory.
C. Something else.

My recommendation: A. Removing a path the graders did not name as output data is not required.

Your answer: A

## Q108. The `SOURCE_DIR` error text

CONTEXT: Q103 B exits non-zero if `SOURCE_DIR` is missing, or is not a directory. The text is not chosen.

OPTIONS:
A. `error: SOURCE_DIR is not a directory`
B. Other text. Say it.
C. Something else.

My recommendation: A.

Your answer: A

## Q109. `OUTPUT_DIR` cannot be created

CONTEXT: Q103 B creates `OUTPUT_DIR` if it is missing. Creation can fail, for example when a parent path is a file, or when the parent is missing.

OPTIONS:
A. If `target` cannot create `OUTPUT_DIR`, `target` exits non-zero with `error: OUTPUT_DIR cannot be created`. `target` creates missing parent directories.
B. If `target` cannot create `OUTPUT_DIR`, `target` exits non-zero with `error: OUTPUT_DIR cannot be created`. `target` does not create missing parent directories.
C. Something else.

My recommendation: A. A missing parent should not fail a run that can create the directory.

Your answer: A

## Q110. An extra key in a manifest entry

CONTEXT: Q102 A says the top-level object has exactly the key `entries`. It does not say whether an entry may have a key other than `path`, `type`, `size`, `id`, and `sha256`.

OPTIONS:
A. An extra key in an entry makes the manifest invalid.
B. `target` ignores an extra key in an entry.
C. Something else.

My recommendation: A. An unknown key can mean the sender and the receiver do not share the same manifest rules.

Your answer: A

## Q111. The width of the REPAIR count

CONTEXT: Q75 A says the REPAIR payload is the group index, then a count, then the missing message indexes, each 2 bytes big-endian. The group index is 4 bytes. The width of the count is not chosen.

OPTIONS:
A. The count is 2 bytes, big-endian. It is the number of missing message indexes that follow.
B. The count is 4 bytes, big-endian.
C. Something else.

My recommendation: A. The message index is 2 bytes, and one group cannot have more missing indexes than fit in 2 bytes.

Your answer: A

## Q112. A REPAIR whose count does not match

CONTEXT: A REPAIR can name a count that does not match the number of indexes in the payload, or can name a message index that is not in that group.

OPTIONS:
A. Drop it and do not reply. Treat it as lost.
B. Exit non-zero with a clear error.
C. Something else.

My recommendation: A. It matches the rule for a datagram that fails authentication.

Your answer: A

## Q113. A duplicate key in the manifest JSON

CONTEXT: JSON allows the same object key twice. Python keeps the last value.

OPTIONS:
A. A duplicate key makes the manifest invalid.
B. Keep the last value, as Python does.
C. Something else.

My recommendation: A. Two values for one key are not one manifest.

Your answer: A

## Q114. The UDP bind addresses

CONTEXT: The transporter delivers source-to-target datagrams to `target:9100`, and target-to-source datagrams to `source:9200`. The bind address inside each container is not chosen.

OPTIONS:
A. `target` binds UDP port 9100 on all interfaces. `source` binds UDP port 9200 on all interfaces. `source` sends to `transporter:7000`. `target` sends to `transporter:8000`.
B. Another bind. Say it.
C. Something else.

My recommendation: A. The delivered addresses are the ones in the assignment.

Your answer: A

## Q115. `HOST_UID` or `HOST_GID` is missing

CONTEXT: The graders set `HOST_UID` and `HOST_GID`, and `source` and `target` run as that user. The variables can be missing when someone runs the containers another way.

OPTIONS:
A. If either variable is missing, the container starts as root.
B. If either variable is missing, the container exits non-zero with `error: HOST_UID or HOST_GID is missing`.
C. Something else.

My recommendation: A. The graders set both, and a local run without them can still write the output.

Your answer: B
