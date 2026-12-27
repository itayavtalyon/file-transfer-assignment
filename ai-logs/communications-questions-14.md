# Communications design questions, round 14

Chief Architect. Nothing new here is decided.

## How I read round 13

| Question | Reading |
|---|---|
| Q80 secret bytes | A. Encode the secret as UTF-8. |
| Q81 payload length | A. The field is the number of bytes after the header, including the 16-byte tag. |

I checked the answers against the completeness bar. These cases are still open.

## Q82. A whole group is lost

CONTEXT: `source` sends one group, then waits for ACK or REPAIR. `target` repeats ACK or REPAIR only after it has seen that group. If every packet of the group is lost, `target` has seen nothing, so it sends nothing. `source` then waits until the idle timeout and fails, even though a resend could succeed.

OPTIONS:
A. If `source` receives no ACK and no REPAIR for 1 second, `source` sends the same group again. It repeats until ACK or REPAIR arrives, or until the idle timeout.
B. `source` does not resend the group. A fully lost group fails the transfer.
C. Something else.

My recommendation: A. The 1 second interval is the repeat interval already chosen.

Your answer: A

## Q83. A datagram that is too short or has an unknown type

CONTEXT: A datagram can be shorter than the header, or carry a version or type that is not defined. Authentication may not be possible.

OPTIONS:
A. Drop it and do not reply. Treat it as lost.
B. Exit non-zero with a clear error.
C. Something else.

My recommendation: A. It matches the rule for a datagram that fails authentication.

Your answer: A

## Q84. Sorted path order

CONTEXT: File IDs are assigned in sorted path order. Sorting can mean Unicode code point order, or a locale order.

OPTIONS:
A. Sort the relative paths by Unicode code point, as Python `sorted` does on `str`.
B. Sort by the UTF-8 bytes.
C. Something else.

My recommendation: A. For valid Unicode paths, UTF-8 byte order and code point order agree.

Your answer: A

## Q85. A manifest that cannot be used

CONTEXT: The manifest can be invalid JSON, miss a required field, name an unsafe path, or disagree with the stream length.

OPTIONS:
A. `target` exits non-zero with a clear error. It does not request the manifest again.
B. `target` requests the manifest packets again, once. If the manifest is still unusable, `target` exits non-zero.
C. Something else.

My recommendation: A. The manifest packets are authenticated, so an unusable manifest is not ordinary loss.

Your answer: B

## Q86. Warning text

CONTEXT: Q65 A says `target` outputs a warning if it exits 0 without a completion acknowledgement. Q68 C says skip symbolic links and special files with a warning. The exact text is not chosen.

OPTIONS:
A. Completion warning: `warning: completion acknowledgement not received`. Skip warning: `warning: skipped <path>`, with the relative path.
B. Other text. Say it.
C. Something else.

My recommendation: A.

Your answer: A

## Q87. Error text

CONTEXT: Failures must print a clear error. The exact text is not chosen.

OPTIONS:
A. Use these lines:
- `error: TRANSPORTER_MAX_MESSAGE_SIZE is too small`
- `error: GROUP_DATA_PACKETS is invalid`
- `error: source path ends with .partial.partial: <path>`
- `error: unsafe path: <path>`
- `error: manifest is invalid`
- `error: file hash mismatch: <path>`
- `error: idle timeout`
B. Other text. Say it.
C. Something else.

My recommendation: A.

Your answer: A
