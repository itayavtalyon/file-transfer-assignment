# Communications design questions, round 7

Chief Architect. Nothing new here is decided.

## How I read round 6

| Question | Reading |
|---|---|
| Q39 position | C. The position is a global packet number, from the group index and the message index. The manifest records the first global packet number of each file. |
| Q40 manifest mark | A. Manifest packets use file ID 0. |
| Q41 parity | A, with padding where needed. You added: "a message can carry data of a few files so they should all be the same length". |
| Q42 length | Not a letter. You wrote: "Every message should be the same size, except for the last message that should be padded." |
| Q43 nonce | A. Direction, group index, and message index. |
| Q44 control | A. One header, with a packet type. |
| Q45 paths | A. Reject absolute paths, `..`, and duplicates. |
| Q46 fields | A. The widths listed in round 6. |

In chat you wrote: "I think each message should be the same size - we can transfer data from a few file in one message".

That fits a single byte stream. The manifest bytes come first, then the file bytes, one file after another. Each message carries the next fixed-size slice of that stream, so one message can contain the end of one file and the start of the next. The global packet number gives the slice's offset. The manifest sizes say which file each byte belongs to.

## Q47. The fixed message size

CONTEXT: Every message should be the same size. The datagram limit is `TRANSPORTER_MAX_MESSAGE_SIZE`. A datagram larger than that is thrown away.

OPTIONS:
A. Every datagram is exactly `TRANSPORTER_MAX_MESSAGE_SIZE` bytes, including the header and the authentication tag. The last data message is padded to that size.
B. Every datagram is a smaller fixed size that you name.
C. Something else.

My recommendation: A. It uses the largest slice the transporter accepts.

Your answer: A

## Q48. Padding of the last message

CONTEXT: The last message is padded to the fixed size. The receiver must remove the padding before it checks file sizes and hashes.

OPTIONS:
A. Pad with zero bytes. The manifest gives the length of the manifest and the size of every file, so the receiver knows where the real stream ends and drops the rest.
B. Pad with a marker byte, and store the padding length at the end.
C. Something else.

My recommendation: A. The lengths are already in the manifest, so the padding needs no marker.

Your answer: A

## Q49. The global packet number and the check packet

CONTEXT: Q35 B says the total messages in a group counts data packets plus the check packet. Q39 C uses the group index and the message index as the global packet number. If the check packet has a message index, counting it would shift the byte offset of later data.

OPTIONS:
A. The check packet uses the last message index in its group. The global data number counts only data packets, and skips check packets.
B. The check packet has no message index. Data message indexes are dense.
C. Something else.

My recommendation: A. It keeps Q35 B, and the offset stays tied to data packets only.

Your answer: A

## Q50. File ID inside a packed message

CONTEXT: Q40 A marks manifest packets with file ID 0. If one message can carry bytes of several files, that message has no single file ID.

OPTIONS:
A. Do not put a file ID in the data message. The global packet number and the manifest decide which bytes belong to which file. File ID 0 is not needed.
B. Put the file ID of the first file that starts or continues in the message.
C. Something else.

My recommendation: A. A packed message can belong to several files, so one file ID would be misleading.

Your answer: A

## Q51. Where the manifest length is known

CONTEXT: The manifest is at the start of the stream, and its length is not known before it is read. The receiver must know where the manifest ends, including when the last manifest message is packed together with the first file bytes.

OPTIONS:
A. The stream starts with a 4-byte big-endian manifest length, then the manifest bytes, then the file bytes.
B. The manifest ends with a marker.
C. Something else.

My recommendation: A. The length is fixed width and easy to check.

Your answer: A

## Q52. Control messages and the fixed size

CONTEXT: You said every message should be the same size. ACK, REPAIR, handshake, and completion messages are usually shorter than a data message.

OPTIONS:
A. Control messages are also padded to `TRANSPORTER_MAX_MESSAGE_SIZE`.
B. Only data messages and check messages use the fixed size. Control messages may be shorter.
C. Something else.

My recommendation: B. Padding control messages wastes space, and a repair request can use the space for more missing counters if it is not forced to a fixed size. If you want every datagram identical in size, choose A.

Your answer: B
